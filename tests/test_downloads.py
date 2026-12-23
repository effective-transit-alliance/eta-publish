"""A build downloads again only what changed: a picture in the document, a file behind a link,
a file in Drive, and the count of open comments.

Through `publish`, as `eta-publish` reaches it, with fakes of the Docs API and of each host.
"""

import copy
import hashlib
import json
from pathlib import Path

import pytest
import requests
from docs_json import CARD_FILE, drafted, field, image, para
from paths import HOSTS
from test_same_image import URL, png, svg

from eta_publish import fetch
from eta_publish.docs_json import JsonObject
from eta_publish.naming import UNPUBLISHED_DIR
from eta_publish.publish import Suggestions, publish
from eta_publish.site import Publication, Site

LINKED = "https://charts.invalid/share.svg"
DATED = "https://old.invalid/plan.png"


class Hosts:
    """The document as Docs has it now, and what is at every address,
    counting the files each build is sent."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        linked = field("SVG: share.svg")
        linked["paragraph"]["elements"][-1]["textRun"]["textStyle"] = {"link": {"url": LINKED}}
        sourced = field("Source: plan.png")
        sourced["paragraph"]["elements"][-1]["textRun"]["textStyle"] = {"link": {"url": DATED}}
        self.document = drafted(
            [
                para("Pasted", "HEADING_2"),
                image("io.pasted"),
                para("Plan", "HEADING_2"),
                image("io.plan"),
                sourced,
                para("Share", "HEADING_2"),
                image("io.svg"),
                linked,
            ],
            objects={name: f"Alt text for {name}" for name in ("io.pasted", "io.plan", "io.svg")},
        )
        self.document.update({"documentId": "abc", "tabId": "t.1", "format": fetch.RESPONSE_FORMAT})
        self.edited = "2026-12-01T00:00:00Z"
        self.pasted = {
            object_id: png((10 * at, 90, 160))
            for at, object_id in enumerate(self.document["inlineObjects"])
        }
        self.plan = self.pasted["io.plan"]
        self.svg = svg("#c81e1e")
        self.fetches = 0
        self.sent: list[str] = []

        def modified(doc_id: str) -> str:
            return self.edited

        def whole(doc_id: str, suggestions: str = "rejected") -> JsonObject:
            return {"tabs": []}

        def uncounted(doc_id: str, tab: str | None = None) -> None:
            return None

        monkeypatch.setattr("eta_publish.fetch._ambient_credentials", lambda: None)
        monkeypatch.setattr("eta_publish.fetch.modified_time", modified)
        monkeypatch.setattr("eta_publish.fetch.fetch_document", whole)
        monkeypatch.setattr("eta_publish.fetch.select_tab", self.tab)
        monkeypatch.setattr("eta_publish.fetch.open_suggestions", uncounted)
        monkeypatch.setattr("requests.Session.get", self.get)

    def tab(self, whole: JsonObject, wanted: str | None) -> JsonObject:
        """Each fetch gives every picture another address, as Docs does before long."""
        self.fetches += 1
        document = copy.deepcopy(self.document)
        for object_id, inline in document["inlineObjects"].items():
            properties = inline["inlineObjectProperties"]["embeddedObject"]["imageProperties"]
            properties["contentUri"] = f"https://docs.invalid/{self.fetches}/{object_id}"
        return document

    def get(self, url: str, **kwargs: object) -> requests.Response:
        asked = kwargs.get("headers")
        asking = asked if isinstance(asked, dict) else {}
        answer = requests.Response()
        answer.status_code = 200
        answer.url = url
        if url == LINKED:
            data = self.svg
            etag = f'"{hashlib.md5(data).hexdigest()}"'
            answer.headers.update({"etag": etag, "content-type": "image/svg+xml"})
            if asking.get("If-None-Match") == etag:
                answer.status_code = 304
        elif url == DATED:
            data = self.plan
            changed = "Fri, 04 Oct 2013 00:47:48 GMT"
            if data != self.pasted["io.plan"]:
                changed = "Fri, 04 Oct 2024 00:47:48 GMT"
            answer.headers.update({"last-modified": changed, "content-type": "image/png"})
            if asking.get("If-Modified-Since") == changed:
                answer.status_code = 304
        else:
            data = self.pasted["io.card" if url == CARD_FILE else url.rpartition("/")[2]]
            answer.headers.update({"etag": '"card"', "content-type": "image/png"})
            if asking.get("If-None-Match") == '"card"':
                answer.status_code = 304
        answer._content = b"" if answer.status_code == 304 else data
        if answer.status_code == 200:
            self.sent.append(url)
        return answer


def build(root: Path, *, comments: bool = False) -> Site:
    return publish(
        [Publication(url=URL)],
        root,
        Suggestions.REJECTED,
        split=False,
        images=True,
        comments=comments,
        archive=False,
        whole=True,
        hosts=HOSTS,
    )


def written(root: Path) -> dict[str, bytes]:
    dest = root / UNPUBLISHED_DIR / "reports" / "a-draft"
    names = ["doc.json", "images.json", "report.html", "report.md"]
    pictures = sorted(path for path in (dest / "images").iterdir() if path.is_file())
    return {path.name: path.read_bytes() for path in [*(dest / n for n in names), *pictures]}


@pytest.mark.usefixtures("empty_build_cache")
def test_a_build_with_nothing_changed_downloads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hosts = Hosts(monkeypatch)
    assert build(tmp_path / "site").failed == []
    first = written(tmp_path / "site")
    assert {LINKED, DATED} <= set(hosts.sent)
    assert hosts.fetches == 1
    hosts.sent.clear()

    assert build(tmp_path / "site").failed == []

    assert hosts.sent == []
    assert hosts.fetches == 1
    assert written(tmp_path / "site") == first


@pytest.mark.usefixtures("empty_build_cache")
def test_what_changed_is_downloaded_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hosts = Hosts(monkeypatch)
    root = tmp_path / "site"
    assert build(root).failed == []
    first = written(root)

    # The files behind the links, with the document as it was.
    hosts.sent.clear()
    hosts.svg = svg("#1e1ec8")
    hosts.plan = png((200, 30, 30))
    assert build(root).failed == []
    assert sorted(hosts.sent) == [LINKED, DATED]
    second = written(root)
    assert hosts.svg in second.values()
    assert hosts.svg not in first.values()

    # A picture replaced in the document, which keeps its object id.
    hosts.pasted["io.pasted"] = png((30, 160, 30))
    hosts.edited = "2026-12-02T00:00:00Z"
    assert build(root).failed == []
    third = written(root)
    pasted = [name for name in second if name.startswith("img-") and name.endswith(".png")]
    assert pasted
    assert all(second[name] != third.get(name) for name in pasted)


def test_a_document_edited_while_it_is_fetched_is_fetched_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hosts = Hosts(monkeypatch)
    before = hosts.edited

    def edited_after(whole: JsonObject, wanted: str | None) -> JsonObject:
        read = hosts.tab(whole, wanted)
        hosts.edited = "2026-12-02T00:00:00Z"
        return read

    monkeypatch.setattr("eta_publish.fetch.select_tab", edited_after)
    document = fetch.fetch(URL)
    assert document["modifiedTime"] == before
    assert not fetch.is_current(document, hosts.edited, "rejected")


def test_comments_are_counted_unless_told_not_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """And the last count stands where they are not."""
    Hosts(monkeypatch)
    asked: list[str] = []

    def seven(ref: str) -> int:
        asked.append(ref)
        return 7

    monkeypatch.setattr("eta_publish.build.open_comments", seven)
    root = tmp_path / "site"
    assert build(root, comments=True).failed == []
    assert json.loads(written(root)["doc.json"])["openComments"] == 7
    assert build(root).failed == []
    assert json.loads(written(root)["doc.json"])["openComments"] == 7
    assert asked == [URL]


@pytest.mark.parametrize("named", ["sha256Checksum", "md5Checksum"])
def test_a_drive_file_is_downloaded_again_only_once_it_hashes_to_something_else(
    monkeypatch: pytest.MonkeyPatch, named: str
) -> None:
    file = [b"one"]
    sent: list[bytes] = []

    class Files:
        def get(self, *, fileId: str, fields: str) -> str:
            return "sums"

        def get_media(self, *, fileId: str) -> str:
            return "file"

    def answer(request: str) -> object:
        if request == "sums":
            digest = hashlib.sha256 if named == "sha256Checksum" else hashlib.md5
            return {named: digest(file[0]).hexdigest()}
        sent.append(file[0])
        return file[0]

    monkeypatch.setattr("eta_publish.fetch._files", Files)
    monkeypatch.setattr("eta_publish.fetch._answer", answer)
    assert [fetch.download_drive_file("id") for _ in range(2)] == [b"one", b"one"]
    file[0] = b"two"
    assert [fetch.download_drive_file("id") for _ in range(2)] == [b"two", b"two"]
    assert sent == [b"one", b"two"]


def test_comments_are_counted_again_only_once_someone_edits_or_comments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    edited = ["2026-12-01T00:00:00Z"]
    commented = [False]
    counts = iter([4, 5, 6])

    def drive_file(file_id: str, fields: str) -> dict[str, object]:
        return {"modifiedTime": edited[0]}

    def commented_since(doc_id: str, since: str) -> bool:
        return commented[0]

    def counted(doc_id: str, tab: str | None) -> int:
        return next(counts)

    monkeypatch.setattr("eta_publish.fetch._ambient_credentials", lambda: None)
    monkeypatch.setattr("eta_publish.fetch._drive_file", drive_file)
    monkeypatch.setattr("eta_publish.fetch._commented_since", commented_since)
    monkeypatch.setattr("eta_publish.fetch.open_comments_on_tab", counted)
    assert [fetch.open_comments(URL) for _ in range(2)] == [4, 4]
    commented[0] = True
    assert fetch.open_comments(URL) == 5
    commented[0] = False
    assert fetch.open_comments(URL) == 5
    edited[0] = "2026-12-02T00:00:00Z"
    assert [fetch.open_comments(URL) for _ in range(2)] == [6, 6]
