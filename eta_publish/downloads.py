"""Downloading a file again only where it may not be the one already downloaded.

Every build that can download the pictures asks after every one of them,
since nothing in a document says that a picture, or the file behind a link, has changed.
Where there is something else to ask, only that is asked, and the file is read from the cache:

- a picture in a document by whether the document was edited (`keep_pictures_of`),
- a file behind a link by the `ETag` its host gave it, or when it last changed (`linked_file`),
- a Drive file by its hash, which Drive knows (`fetch.download_drive_file`), and
- a spreadsheet's export by its version, which Drive knows, and its charts (`fetch._read_export`).

Each file is kept once in `build_cache_dir`, by its own hash.
"""

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

lazy import requests

from .build_cache import CacheKind, cache_bytes, cached_path, is_cached, read_cached
from .json_values import json_object, json_str

DOWNLOAD_KIND: CacheKind = "downloads"
"""The folder in `build_cache_dir` each file is kept in, and what its host said of it."""


def _file_path(sha256: str) -> Path:
    return cached_path(DOWNLOAD_KIND, f"sha256 {sha256}", "")


def kept_file(sha256: str) -> bytes | None:
    """The file that hashes to `sha256`, if some build has downloaded it."""
    return read_cached(_file_path(sha256))


def keep_file(data: bytes, md5: str = "") -> str:
    """Keep `data` for `kept_file`, returning its hash.

    `md5` is its MD5 where that may be all its host says of it later, for `sha256_of_md5`."""
    digest = hashlib.sha256(data).hexdigest()
    cache_bytes(_file_path(digest), data)
    if md5:
        remember(f"md5:{md5}", sha256=digest)
    return digest


def sha256_of_md5(md5: str) -> str:
    """The SHA-256 of the file a build kept that hashes to `md5`, or nothing."""
    return recall(f"md5:{md5}").get("sha256", "")


def recall(name: str) -> dict[str, str]:
    """What `remember` last wrote down of `name`, or nothing."""
    kept = read_cached(cached_path(DOWNLOAD_KIND, f"said of {name}", ".json"))
    if kept is None:
        return {}
    try:
        return {key: json_str(value) for key, value in json_object(json.loads(kept)).items()}
    except ValueError:
        return {}


def remember(name: str, **said: str) -> None:
    """Write down what was `said` of `name`, the address of a file or something else asked about."""
    data = json.dumps(said, indent=2, sort_keys=True) + "\n"
    cache_bytes(cached_path(DOWNLOAD_KIND, f"said of {name}", ".json"), data.encode())


KEPT = "kept:"
"""What the address of a picture in a document starts with once a build has kept it:
then its content type, and the hash of its file."""


def document_picture(uri: str, http: requests.Session) -> tuple[str, bytes]:
    """The content type and bytes of a picture in a document,
    by its `contentUri` or the address `kept_pictures_of` gives instead."""
    if uri.startswith(KEPT):
        content_type, _, digest = uri.removeprefix(KEPT).partition(":")
        kept = kept_file(digest)
        if kept is None:
            raise ValueError(f"the picture kept as `{digest}` is gone from the cache")
        return content_type, kept
    response = http.get(uri, timeout=60)
    content = _content(response, uri)
    # The content type is read here rather than guessed from the document,
    # which says nothing about what kind of file it is.
    content_type = response.headers.get("content-type", "").split(";")[0].strip()
    remember(uri, kept=f"{KEPT}{content_type}:{keep_file(content)}")
    return content_type, content


def keep_pictures_of(edition: str, uris: Mapping[str, str]) -> None:
    """Keep where the cache has each picture in one `edition` of a document,
    given the `contentUri` of each by its object id.

    An edition is the document as it was from one edit to the next, so its pictures never change.
    That is what tells one that can be read from the cache: the object id names a place
    in the document, not the picture in it, the `ETag` is `"v0"` for every picture,
    and one that has not changed is given another address before long.

    One this build could not download is left out.
    """
    kept = {
        object_id: uri if uri.startswith(KEPT) else recall(uri).get("kept", "")
        for object_id, uri in uris.items()
    }
    remember(f"pictures:{edition}", **{object_id: uri for object_id, uri in kept.items() if uri})


def kept_pictures_of(edition: str) -> dict[str, str]:
    """An address for each picture in `edition` the cache still has, by its object id."""
    return {
        object_id: uri
        for object_id, uri in recall(f"pictures:{edition}").items()
        if is_cached(_file_path(uri.rpartition(":")[2]))
    }


UNTAGGED_HOSTS = (".googleusercontent.com", ".google.com")
"""Whose `ETag`s don't tell one file from another: `"v0"` and the like, for every picture."""

SETTLED = timedelta(days=1)
"""How long before its download a file was last changed for that date to say which file it is.

A `Last-Modified` counts in seconds, so a file changed twice around the download could have one."""


def linked_file(uri: str, http: requests.Session) -> bytes:
    """The file at `uri`, which is not sent again where its host says it is the one already had.

    By a strong `ETag`, which a host gives another of when a single byte changes,
    or where it gives none, by when the file was last changed.
    Only where the link still leads to the same address,
    since neither says anything of a file at another.
    """
    said = recall(uri)
    asking = {name: said[name] for name in ("If-None-Match", "If-Modified-Since") if name in said}
    kept = kept_file(said["sha256"]) if asking else None
    if kept is None:
        response = http.get(uri, timeout=60)
    else:
        response = http.get(uri, timeout=60, headers=asking)
        if response.status_code == requests.codes.not_modified:
            if response.url == said["url"]:
                return kept
            response = http.get(uri, timeout=60)
    content = _content(response, uri)
    asking = _conditions(response, uri)
    if asking:
        remember(uri, sha256=keep_file(content), url=response.url, **asking)
    return content


def _conditions(response: requests.Response, uri: str) -> dict[str, str]:
    """The headers that ask for the file `response` holds only if it has changed, if any can."""
    host = f".{urlsplit(response.url or uri).hostname}"
    etag = response.headers.get("etag", "")
    # Not only a quoted one: Wikimedia gives the file's MD5 bare, and takes only that back.
    if etag and not etag.startswith("W/") and not host.endswith(UNTAGGED_HOSTS):
        return {"If-None-Match": etag}
    changed = response.headers.get("last-modified", "")
    try:
        settled = datetime.now(UTC) - parsedate_to_datetime(changed) > SETTLED
    except TypeError, ValueError:
        return {}
    return {"If-Modified-Since": changed} if settled else {}


def _content(response: requests.Response, uri: str) -> bytes:
    response.raise_for_status()
    content = response.content
    # `None` only for a response whose body was streamed away, which these are not.
    if not isinstance(content, bytes):
        raise ValueError(f"{uri} gave no body")
    return content
