"""Files and metadata for a publication's audio, videos, and posts.

A page shows a card for each: who posted it, what it says, and a thumbnail.
The platform's own player is loaded only when the reader asks for it,
so reading the publication asks nothing of YouTube, X, or Bluesky.

The card is looked up once and recorded in `embeds.json`, which is committed:
an offline build writes the same card, and a post deleted since keeps the one
it had. The thumbnail and a Drive video are files, rebuilt like the images.
"""

import hashlib
import json
import re
import subprocess
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path
from secrets import token_hex
from typing import Any, override
from urllib.parse import quote

lazy import requests
lazy from yt_dlp import YoutubeDL

from . import clips, console
from .build_cache import cache_bytes, cached_path, link_cached
from .check_names import Check
from .docs_json import JsonObject
from .json_values import json_str
from .naming import CAPTIONS_LANGUAGE, IMAGE_DIR, VIDEO_DIR, avatar_name, media_stem, replace_bytes
from .nodes import (
    AUDIO_TYPES,
    VIDEO_TYPES,
    Captions,
    Card,
    Cue,
    Document,
    DriveClip,
    Embed,
    Location,
    Mark,
    Platform,
    Replace,
    Shown,
    SpokenComment,
)
lazy from .fetch import download_drive_file, drive_file_type

EMBEDS_JSON = "embeds.json"

TIMEOUT = 30

THUMBNAIL_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}

GONE = frozenset({403, 404, 410})
"""What a platform answers about a post that is not there to be shown:
deleted, never was, or made private."""

PAGES_FILE_LIMIT = 100_000_000
"""The largest file GitHub Pages will publish."""

_RECORDED = frozenset(
    {"file", "sha256", "frame", "clip", "clip_end", "captions", "captions_automatic"}
)
"""What `embeds.json` records about an embed beside its card."""


def read_embed_index(dest: Path, doc: Document) -> None:
    """Tell `doc` what every embed's platform said about it, as last recorded."""
    index = dest / EMBEDS_JSON
    if not index.exists():
        return
    for url, entry in json.loads(index.read_text()).items():
        card = {k: v for k, v in entry.items() if k not in _RECORDED}
        doc.cards.setdefault(url, Card(**card))
        if entry.get("file"):
            doc.media_files.setdefault(url, entry["file"])
        if entry.get("sha256"):
            doc.media_hashes.setdefault(url, entry["sha256"])
        if entry.get("frame"):
            doc.media_frames.add(url)
        if entry.get("clip"):
            doc.media_clips.setdefault(url, DriveClip(entry["clip"], entry["clip_end"]))
        if entry.get("captions"):
            captions = Captions(entry["captions"], bool(entry.get("captions_automatic")))
            doc.media_captions.setdefault(url, captions)


def write_embed_index(dest: Path, doc: Document) -> None:
    """Record the cards of the embeds the document has, and no others.

    An embed taken out of the document leaves the record with it, the way it
    leaves the page; nothing would ever read its card again.
    """
    index = dest / EMBEDS_JSON
    entries = {}
    for embed in doc.embeds:
        card = doc.cards.get(embed.url)
        if card is None:
            continue
        entry = {k: v for k, v in card.__dict__.items() if v}
        if embed.url in doc.media_files:
            entry["file"] = doc.media_files[embed.url]
        if sha256 := doc.media_hashes.get(embed.url, ""):
            entry["sha256"] = sha256
        if embed.url in doc.media_frames:
            entry["frame"] = True
        if clip := doc.media_clips.get(embed.url):
            entry["clip"] = clip.file_id
            entry["clip_end"] = clip.end
        if captions := doc.media_captions.get(embed.url):
            entry["captions"] = captions.file
            if captions.automatic:
                entry["captions_automatic"] = True
        entries[embed.url] = entry
    if not entries:
        index.unlink(missing_ok=True)
        return
    index.write_text(json.dumps(entries, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def look_up(doc: Document, http: requests.Session | None = None) -> None:
    """Ask each platform about the embeds nothing has recorded a card for.

    A failure is recorded rather than raised, as the archive's are:
    X in particular answers when it feels like it, and a publication is not held
    back over a thumbnail. The card falls back to the link it was.
    """
    http = http or requests.Session()
    for embed in doc.embeds:
        if embed.url in doc.cards:
            continue
        try:
            card = _describe(embed, http)
        except requests.RequestException as e:
            # Only an answer about the post is recorded. A timeout, a 429, or
            # a 5xx is about the moment, and recorded it would make the post
            # a plain link for good over one bad minute; unrecorded, the next
            # build asks again.
            status = e.response.status_code if e.response is not None else None
            if status not in GONE:
                continue
            card = Card(error=str(e))
        # Broad, because Drive's errors are its client library's own
        # and a malformed answer is a `KeyError` as often as anything.
        except Exception as e:
            card = Card(error=str(e) or type(e).__name__)
        doc.cards[embed.url] = card
    _look_up_avatars(doc, http)


AVATAR_SIZE = 160
"""How wide a channel's picture is asked for, in pixels:
it is drawn 40 CSS pixels wide, so this is sharp on a phone."""


def _look_up_avatars(doc: Document, http: requests.Session) -> None:
    """Find each YouTube channel's picture that no card records, which its oEmbed does not say."""
    found: dict[str, str] = {}
    for embed in doc.embeds:
        card = doc.cards.get(embed.url)
        if (
            embed.platform is not Platform.YOUTUBE
            or embed.copy
            or card is None
            or bool(card.error)
            or bool(card.avatar)
        ):
            continue
        try:
            channel = json_str(_youtube_oembed(embed.key, http)["author_url"])
            if channel not in found:
                found[channel] = _avatar(channel, http)
        except (requests.RequestException, KeyError, ValueError) as e:
            doc.warn(
                Check.EMBED_AVATAR_NOT_FOUND,
                "could not find the picture of the channel {} is on ({}), so it shows without it",
                Shown(embed.url),
                str(e),
                marks=[embed.location],
            )
            continue
        doc.cards[embed.url] = replace(card, avatar=found[channel])


class _Picture(HTMLParser):
    """The picture a page names as its own, in its `og:image`."""

    url = ""

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if tag == "meta" and given.get("property") == "og:image":
            self.url = given.get("content") or ""


def _avatar(channel: str, http: requests.Session) -> str:
    """Where the picture of the channel at `channel` is served, at `AVATAR_SIZE`."""
    response = http.get(channel, timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    page = _Picture()
    page.feed(response.text)
    # What follows the `=` is the size and crop asked for.
    picture = page.url.rpartition("=")[0]
    if not picture:
        raise ValueError("its page names none")
    return f"{picture}=s{AVATAR_SIZE}-c-k-c0x00ffffff-no-rj"


def _download_avatars(doc: Document, outdir: Path, http: requests.Session) -> None:
    """Write each channel's picture once, kept in the build cache by its URL,
    which YouTube changes when the picture does."""
    for avatar in sorted(
        {c.avatar for e in doc.embeds if (c := doc.cards.get(e.url)) and c.avatar}
    ):
        name = avatar_name(avatar)
        kept = cached_path("images/avatars", avatar, ".jpg")
        if link_cached(kept, outdir / name):
            continue
        try:
            response = http.get(avatar, timeout=TIMEOUT)
            response.raise_for_status()
            kind = response.headers.get("content-type", "").partition(";")[0].strip()
            if kind != "image/jpeg":
                raise ValueError(f"it came back as {kind or 'nothing'}")
        except (requests.RequestException, ValueError) as e:
            doc.missing_avatars.add(avatar)
            doc.warn(
                Check.EMBED_AVATAR_FAILED,
                "could not download the channel's picture {} ({}), so its videos show without it",
                Shown(avatar),
                str(e),
            )
            continue
        cache_bytes(kept, response.content)
        outdir.mkdir(parents=True, exist_ok=True)
        link_cached(kept, outdir / name)


def check_embeds(doc: Document) -> None:
    """Say which embeds publish as a plain link, on every build rather than the first.

    The page carries its warnings, so one said only by the build that asked
    would vanish from it on the next.
    """
    for embed in doc.embeds:
        card = doc.cards.get(embed.url)
        if card is None:
            doc.warn(
                Check.EMBED_NOT_LOOKED_UP,
                "nothing has looked up the embed {}; it shows as a link",
                Shown(embed.url),
            )
        elif card.error:
            doc.warn(
                Check.EMBED_LOOKUP_FAILED,
                "could not look up the embed {} ({}); it shows as a link",
                Shown(embed.url),
                card.error,
            )
        elif embed.audio:
            # Audio has no poster or video caption track.
            continue
        elif embed.platform is Platform.DRIVE and not is_video(card):
            doc.warn(
                Check.EMBED_NOT_A_VIDEO,
                "{} is a Drive file of type {}, not a video this can play; it shows as a link",
                Shown(embed.url),
                Shown(card.mime or "unknown"),
                marks=[embed.location],
                about=embed.url,
            )
        elif not bool(doc.served_video(embed)):
            # A platform's own player shows the platform's captions, and only those.
            if bool(embed.captions):
                doc.warn(
                    Check.VIDEO_CAPTIONS_NOT_SHOWN,
                    "the video {} plays in its platform's player, which shows none of "
                    "the {} under it; add {} to its line for the site to serve it with them",
                    Shown(embed.url),
                    Shown("Captions:"),
                    Shown("Copy"),
                    marks=[_made_copy(embed)],
                    about=embed.url,
                )
        elif embed.url not in doc.media_captions and not embed.uncaptioned:
            doc.warn(
                Check.VIDEO_WITHOUT_CAPTIONS,
                "the video {} has no captions; write them after a {} line under it, "
                "each on a line of its own indented like {}, "
                "or leave {} empty if nothing said in it matters",
                Shown(embed.url),
                Shown("Captions:"),
                Shown("0:04\u20130:04.7 Jesus"),
                Shown("Captions:"),
                marks=[embed.location],
                about=embed.url,
            )


def _made_copy(embed: Embed) -> Mark | Location | None:
    """Its `Video:` line made a `Video (Copy):` line, which the site serves itself.

    Only where the label has no modifiers yet: where it has, `Copy` goes among them,
    and those are already warned about as ones it does not take."""
    if embed.label is None or embed.modifiers:
        return embed.location
    point = Location(embed.label.tab_id, embed.label.segment_id, embed.label.end, embed.label.end)
    return Mark(embed.label, fix=(Replace(point, " (Copy)"),))


def _describe(embed: Embed, http: requests.Session) -> Card:
    match embed.platform:
        case Platform.YOUTUBE:
            # oEmbed rather than the Data API, which wants a key.
            found = _youtube_oembed(embed.key, http)
            return Card(
                author=found["author_name"], text=found["title"], thumbnail=found["thumbnail_url"]
            )
        case Platform.X:
            # What X's own embed reads, and the one way left to read a post
            # without an account: its oEmbed answers with an empty body.
            # The token is checked for being present and nothing else.
            found = _json(
                http, f"https://cdn.syndication.twimg.com/tweet-result?id={embed.key}&token=0"
            )
            media = found.get("mediaDetails") or [{}]
            start, end = found.get("display_text_range") or (0, len(found["text"]))
            text = found["text"][start:end].strip()
            # A long post comes back cut short, with its full text somewhere
            # this cannot read, so the card says it stops rather than ending
            # mid-sentence as if that were all.
            if "note_tweet" in found:
                text += "\u2026"
            return Card(
                author=f"{found['user']['name']} (@{found['user']['screen_name']})",
                text=text,
                thumbnail=media[0].get("media_url_https", ""),
            )
        case Platform.BLUESKY:
            handle, rkey = embed.key.split("/", 1)
            did = handle
            if not did.startswith("did:"):
                did = _json(
                    http,
                    "https://public.api.bsky.app/xrpc/com.atproto.identity.resolveHandle?handle="
                    + quote(handle),
                )["did"]
            uri = f"at://{did}/app.bsky.feed.post/{rkey}"
            posts = _json(
                http,
                "https://public.api.bsky.app/xrpc/app.bsky.feed.getPosts?uris="
                + quote(uri, safe=""),
            )["posts"]
            if not posts:
                raise ValueError("no such post")
            post = posts[0]
            author = post["author"]
            return Card(
                author=f"{author.get('displayName') or author['handle']} (@{author['handle']})",
                text=post["record"].get("text", ""),
                thumbnail=_bluesky_thumbnail(post.get("embed") or {}),
                did=did,
            )
        case Platform.DRIVE:
            return Card(mime=drive_file_type(embed.key))
        case Platform.AUDIO:
            # The download itself supplies the media type, including after redirects.
            return Card()


def _bluesky_thumbnail(embed: JsonObject) -> str:
    """The picture a Bluesky post shows first, wherever in the embed it is kept."""
    if embed.get("thumbnail"):
        return json_str(embed["thumbnail"])
    for image in embed.get("images") or []:
        return json_str(image.get("thumb", ""))
    if "media" in embed:
        return _bluesky_thumbnail(embed["media"])
    external = embed.get("external") or {}
    return json_str(external.get("thumb", ""))


def _youtube_oembed(key: str, http: requests.Session) -> JsonObject:
    return _json(
        http,
        "https://www.youtube.com/oembed?format=json&url="
        + quote(f"https://www.youtube.com/watch?v={key}", safe=""),
    )


def _json(http: requests.Session, url: str) -> JsonObject:
    response = http.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def is_video(card: Card | None) -> bool:
    """Whether a Drive link's card says it is a video this can play."""
    return card is not None and card.mime in VIDEO_TYPES


def download(
    doc: Document, dest: Path, http: requests.Session | None = None, hosted: str = ""
) -> None:
    """Write thumbnails, audio, and each Drive or copied video beside the images.

    Fetched every build, as the images are, because nothing is committed to
    tell a changed file from an unchanged one. A failure warns and the card
    goes without its picture, unless a copy of the file `embeds.json` records
    is still to be had, the same file by its recorded hash:
    the last build's on disk, or else the one the site serves at `hosted`,
    which is where `dest` is published.
    a platform that will not serve a file today has not taken it back,
    so that copy is used, with a note, and the page is what it was.
    """
    http = http or requests.Session()
    _download_avatars(doc, dest / IMAGE_DIR, http)
    given = {c.embed.url: c for c in doc.comments if c.embed is not None}
    previews = _comment_preview_names(doc)
    stems = _stems(doc.embeds, previews)
    old_stems = _stems(doc.embeds) if previews else {}
    for embed in doc.embeds:
        card = doc.cards.get(embed.url)
        if card is None or card.error:
            continue
        stem = stems[embed.url]
        folder = (
            VIDEO_DIR
            if embed.audio or embed.copy or embed.platform is Platform.DRIVE
            else IMAGE_DIR
        )
        try:
            if embed.audio:
                file = _audio(embed, card, stem, dest / folder, http)
            elif embed.copy and embed.platform is not Platform.DRIVE:
                file = _copied(embed, stem, dest / folder, doc)
            elif embed.platform is Platform.DRIVE and is_video(card):
                file = _video(embed, card, stem, dest / folder, doc)
            elif embed.url in given and embed.platform is Platform.YOUTUBE:
                file = _frame(doc, given[embed.url], embed, stem, dest / folder)
                doc.media_frames.add(embed.url)
            elif embed.platform is not Platform.DRIVE and card.thumbnail:
                file = _thumbnail(embed, card, stem, dest / folder, http)
            else:
                continue
        except Exception as e:
            kept = doc.media_files.get(embed.url)
            sha256 = doc.media_hashes.get(embed.url)
            served = f"{hosted}/{folder}/{kept}" if hosted else ""
            if bool(kept) and (
                _is_recorded(dest / folder / kept, sha256)
                or _fetch_served(dest / folder / kept, served, sha256, http)
                or (
                    hosted
                    and embed.url in previews
                    and kept == f"{stem}{Path(kept).suffix}"
                    and old_stems[embed.url] != stem
                    and _fetch_served(
                        dest / folder / kept,
                        f"{hosted}/{folder}/{old_stems[embed.url]}{Path(kept).suffix}",
                        sha256,
                        http,
                    )
                )
            ):
                console.write(
                    console.note(
                        "could not download what {} shows ({}); using the copy already made",
                        Shown(embed.url),
                        str(e),
                    )
                )
                continue
            if embed.audio:
                doc.media_files.pop(embed.url, None)
                doc.media_hashes.pop(embed.url, None)
            doc.media_frames.discard(embed.url)
            if embed.url in given and card.thumbnail:
                try:
                    file = _thumbnail(embed, card, stem, dest / folder, http)
                except Exception:  # Warned about below, as the frame is.
                    pass
                else:
                    doc.media_files[embed.url] = file
                    doc.media_hashes[embed.url] = sha256_file(dest / folder / file)
                    doc.warn(
                        Check.EMBED_FRAME_FAILED,
                        "could not take a picture of who is speaking from {} ({}), "
                        "so it shows the whole video's",
                        Shown(embed.url),
                        str(e),
                        marks=[embed.location],
                    )
                    continue
            doc.warn(
                Check.EMBED_DOWNLOAD_FAILED,
                "could not download what {} shows ({})",
                Shown(embed.url),
                str(e),
            )
            continue
        doc.media_files[embed.url] = file
        doc.media_hashes[embed.url] = sha256_file(dest / folder / file)


def _is_recorded(path: Path, sha256: str | None) -> bool:
    """Whether `path` is the file `embeds.json` records, by its hash.

    One with no hash recorded is not taken on trust:
    nothing says it is the one the page was built with.
    """
    return sha256 is not None and path.exists() and sha256_file(path) == sha256


def _fetch_served(path: Path, url: str, sha256: str | None, http: requests.Session) -> bool:
    """Whether the copy the site serves at `url` is the recorded one, written to `path` if so.

    The site's is the last one pushed, so a fresh checkout, CI's included, has it too.
    """
    if not url or sha256 is None:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    try:
        with http.get(url, timeout=TIMEOUT, stream=True) as response:
            response.raise_for_status()
            with partial.open("wb") as f:
                for chunk in response.iter_content(1 << 20):
                    f.write(chunk)
    except requests.RequestException:
        partial.unlink(missing_ok=True)
        return False
    if sha256_file(partial) != sha256:
        partial.unlink()
        return False
    partial.replace(path)
    return True


def sha256_file(path: Path) -> str:
    """The SHA-256 of a file, read a piece at a time, since a video can be large."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_captions(doc: Document, dest: Path) -> None:
    """Write the captions each served video has under its `Video:` line, as WebVTT beside it.

    Every build, offline too, since the doc is where they come from.
    They stand in for any the platform has: somebody wrote these for this publication.
    A `Captions:` line with nothing after it takes the platform's away as well.
    """
    stems = _stems(doc.embeds)
    for embed in doc.embeds:
        if embed.captions is None or not bool(doc.served_video(embed)):
            continue
        name = f"{stems[embed.url]}.vtt"
        if not embed.captions:
            doc.media_captions.pop(embed.url, None)
            (dest / VIDEO_DIR / name).unlink(missing_ok=True)
            continue
        replace_bytes(dest / VIDEO_DIR / name, to_vtt(embed.captions).encode())
        doc.media_captions[embed.url] = Captions(name)


def to_vtt(cues: list[Cue]) -> str:
    """Written captions as a WebVTT file."""
    blocks = [f"{_timestamp(c.start)} --> {_timestamp(c.end)}\n{_vtt_text(c.text)}" for c in cues]
    return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n"


def _timestamp(milliseconds: int) -> str:
    seconds, milliseconds = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{milliseconds:03}"


def _vtt_text(text: str) -> str:
    """`text` as a cue shows it: WebVTT reads `<` as a tag and `&` as an entity."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _stems(embeds: list[Embed], previews: Mapping[str, str] | None = None) -> dict[str, str]:
    """A file stem from the speaker, the `Video:` link's text, or a hash of the URL.

    Two embeds whose links read alike both carry the hash too,
    decided knowing all of them, so which comes first renames neither.
    """
    names = {
        embed.url: media_stem(
            embed.name if previews is None else previews.get(embed.url, embed.name)
        )
        for embed in embeds
    }
    claimants: dict[str, set[str]] = defaultdict(set)
    for url, name in names.items():
        if name:
            claimants[name].add(url)
    stems: dict[str, str] = {}
    for embed in embeds:
        name = names[embed.url]
        short = hashlib.sha256(embed.url.encode()).hexdigest()[:8]
        if not name:
            stems[embed.url] = f"embed-{short}"
        elif len(claimants[name]) > 1:
            stems[embed.url] = f"{name}-{short}"
        else:
            stems[embed.url] = name
    return stems


def _comment_preview_names(doc: Document) -> dict[str, str]:
    return {
        embed.url: f"{comment.speaker} - MTA Board Public Comment"
        for comment in doc.comments
        if comment.speaker
        and (embed := comment.embed) is not None
        and embed.platform is Platform.YOUTUBE
        and not (embed.audio or embed.copy)
    }


def name_saved_comment_previews(doc: Document, dest: Path) -> None:
    """Give verified local previews their new names without fetching them again."""
    previews = _comment_preview_names(doc)
    if not previews:
        return
    stems = _stems(doc.embeds, previews)
    for url in previews.keys() & doc.media_files.keys():
        old = dest / IMAGE_DIR / doc.media_files[url]
        name = f"{stems[url]}{old.suffix}"
        if (
            old.name != name
            and _is_recorded(old, doc.media_hashes.get(url))
            and link_cached(old, old.with_name(name))
        ):
            doc.media_files[url] = name


FRAME_AFTER = 2
"""How many seconds into a public comment its picture is from.

The MTA's camera is often still on the board's table when a comment starts.
Where it is for longer than this, the picture is from this long after it cuts to the speaker."""

CUT_WITHIN = 20
"""How many seconds into a comment a cut can be and still be the one to the speaker.

A later one is more likely from the speaker to the board."""

CUT = 0.2
"""How different two frames are where the camera cuts, as FFmpeg scores it from 0 to 1."""


def _speaker_at(video: Path) -> float:
    """How many seconds into a comment's clip to take the picture of its speaker."""
    cuts = f"select='gt(scene,{CUT})',metadata=print:file=-"
    command = ["ffmpeg", "-loglevel", "error", "-t", str(CUT_WITHIN), "-i", str(video)]
    found = subprocess.run(
        [*command, "-vf", cuts, "-an", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    # Each cut has a line such as `frame:0    pts:359     pts_time:11.9667`.
    times = [
        float(line.rpartition("pts_time:")[2])
        for line in found.stdout.splitlines()
        if "pts_time:" in line
    ]
    # The last, since the first may be from the speaker before to the board.
    settled = times[-1] if times else 0
    return FRAME_AFTER + (settled if settled > FRAME_AFTER else 0)


def _frame(doc: Document, comment: SpokenComment, embed: Embed, stem: str, outdir: Path) -> str:
    """A frame of who is speaking, from just after `embed` starts or the camera cuts to them.

    YouTube's own picture is one for the whole meeting, so every comment's would be the same.
    """
    name = f"{stem}.jpg"
    kept = cached_path("images/frames", f"{embed.key} {embed.start or 0} cut", ".jpg")
    # Its clip is still wanted where nothing has saved it for the builds that can't get one.
    if not clips.wants_upload(doc, embed) and link_cached(kept, outdir / name):
        return name
    video = clips.clip(doc, comment, embed)
    kept.parent.mkdir(parents=True, exist_ok=True)
    partial = kept.with_name(f"{token_hex(8)}.part.jpg")
    at = str(_speaker_at(video))
    command = ["ffmpeg", "-y", "-loglevel", "error", "-ss", at, "-i", str(video)]
    try:
        taken = subprocess.run(
            [*command, "-frames:v", "1", "-q:v", "3", str(partial)],
            capture_output=True,
            text=True,
            check=False,
        )
        # Past the end of the video it says nothing is wrong, and writes nothing.
        if taken.returncode != 0 or not partial.exists():
            raise ValueError(taken.stderr.strip() or "the video ends before its frame")
        partial.replace(kept)
    finally:
        partial.unlink(missing_ok=True)
    link_cached(kept, outdir / name)
    return name


def _thumbnail(embed: Embed, card: Card, stem: str, outdir: Path, http: requests.Session) -> str:
    """The card's picture; for YouTube the sharper `maxresdefault.jpg` where there is one.

    oEmbed names `hqdefault.jpg`, 480 by 360, which is blurry shown wide.
    The same thumbnail at 1280 by 720 is at a URL made from the video's key,
    and a video without one answers 404, which leaves oEmbed's.
    Chosen here and not recorded, so a card made before this still gets it.
    """
    response = None
    if embed.platform is Platform.YOUTUBE:
        response = http.get(
            f"https://i.ytimg.com/vi/{embed.key}/maxresdefault.jpg", timeout=TIMEOUT
        )
        if response.status_code == 404:
            response = None
    if response is None:
        response = http.get(card.thumbnail, timeout=TIMEOUT)
    response.raise_for_status()
    kind = response.headers.get("content-type", "").split(";")[0].strip()
    extension = THUMBNAIL_TYPES.get(kind)
    if extension is None:
        raise ValueError(f"the thumbnail came back as {kind or 'nothing'}")
    outdir.mkdir(parents=True, exist_ok=True)
    replace_bytes(outdir / f"{stem}{extension}", response.content)
    return f"{stem}{extension}"


def _audio(embed: Embed, card: Card, stem: str, outdir: Path, http: requests.Session) -> str:
    """Keep a complete recording until its replacement has downloaded successfully."""
    outdir.mkdir(parents=True, exist_ok=True)
    partial = outdir / f"{stem}.audio.part"
    try:
        if embed.platform is Platform.DRIVE:
            extension = _audio_extension(card.mime)
            partial.write_bytes(download_drive_file(embed.key))
        else:
            with http.get(embed.url, timeout=TIMEOUT, stream=True) as response:
                response.raise_for_status()
                extension = _audio_extension(response.headers.get("Content-Type", ""))
                with partial.open("wb") as recording:
                    for chunk in response.iter_content(1 << 20):
                        recording.write(chunk)
                        if recording.tell() > PAGES_FILE_LIMIT:
                            raise ValueError("audio exceeds the GitHub Pages file limit")
        if not 0 < partial.stat().st_size <= PAGES_FILE_LIMIT:
            raise ValueError("audio is empty or exceeds the GitHub Pages file limit")
        name = f"{stem}{extension}"
        partial.replace(outdir / name)
        return name
    finally:
        partial.unlink(missing_ok=True)


def _audio_extension(mime: str) -> str:
    kind = mime.partition(";")[0].strip().lower()
    if kind not in AUDIO_TYPES:
        raise ValueError(f"unsupported audio type {kind or 'unknown'}")
    return AUDIO_TYPES[kind]


def _video(embed: Embed, card: Card, stem: str, outdir: Path, doc: Document) -> str:
    data = download_drive_file(embed.key)
    _check_size(embed, len(data), doc)
    name = f"{stem}{VIDEO_TYPES[card.mime]}"
    outdir.mkdir(parents=True, exist_ok=True)
    replace_bytes(outdir / name, data)
    return name


def _copied(embed: Embed, stem: str, outdir: Path, doc: Document) -> str:
    """Download the video a `Video (Copy):` post or link plays, with `yt-dlp`.

    MP4 where the platform has it, since that is what every browser plays,
    and H.264 in it before anything newer: YouTube's best MP4 is often AV1,
    which an older iPhone does not play. Joining a separate video and audio
    stream into one takes `ffmpeg`.

    Its captions come with it where the platform has any, for the page to offer:
    `yt-dlp` finds them the same way on every site it reads.
    """
    outdir.mkdir(parents=True, exist_ok=True)
    options = {
        "format": (
            "bv*[ext=mp4][vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4][vcodec^=avc1]"
            "/bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"
        ),
        "merge_output_format": "mp4",
        "outtmpl": str(outdir / f"{stem}.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "noprogress": True,
        "overwrites": True,
    }
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(embed.url, download=True)
        path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
        if not path.exists():
            raise ValueError(f"{path.name} was not written")
        _check_size(embed, path.stat().st_size, doc)
        if embed.captions is not None:
            # Written in the doc, or said to be none: `write_captions` has them.
            return path.name
        doc.media_captions.pop(embed.url, None)
        (outdir / f"{stem}.vtt").unlink(missing_ok=True)
        try:
            captions = _captions(ydl, info, outdir, stem)
        except Exception as e:
            doc.warn(
                Check.VIDEO_CAPTIONS_DOWNLOAD_FAILED,
                "could not download the captions of {} ({})",
                Shown(embed.url),
                str(e),
            )
        else:
            if captions is not None:
                doc.media_captions[embed.url] = captions
    return path.name


def _captions(ydl: YoutubeDL, info: Mapping[str, Any], outdir: Path, stem: str) -> Captions | None:
    """Write the video's captions as `<stem>.vtt`, if the platform has any
    in the publications' language.

    Captions somebody wrote before any the platform recognized from the speech.
    Of those, the `-orig` track is the speech as recognized,
    where a bare language can be a translation of a track in another.
    """
    for automatic, key in ((False, "subtitles"), (True, "automatic_captions")):
        tracks: dict[str, list[dict[str, Any]]] = info.get(key) or {}
        languages = [
            language
            for language in tracks
            if language == CAPTIONS_LANGUAGE or language.startswith(f"{CAPTIONS_LANGUAGE}-")
        ]
        languages.sort(key=lambda language: (not language.endswith("-orig"), language))
        for language in languages:
            formats = {track.get("ext"): track for track in tracks[language] if track.get("url")}
            if "vtt" in formats:
                text = ydl.urlopen(formats["vtt"]["url"]).read().decode("utf-8-sig")
            elif "srt" in formats:
                text = srt_to_vtt(ydl.urlopen(formats["srt"]["url"]).read().decode("utf-8-sig"))
            else:
                continue
            if not text.lstrip().startswith("WEBVTT"):
                continue
            name = f"{stem}.vtt"
            # Only recognized captions roll; written ones are kept as written.
            replace_bytes(outdir / name, (unrolled(text) if automatic else text).encode())
            return Captions(name, automatic)
    return None


def srt_to_vtt(srt: str) -> str:
    """SubRip as WebVTT, which differs in its header and its decimal comma."""
    body = re.sub(r"(\d\d:\d\d:\d\d),(\d\d\d)", r"\1.\2", srt.replace("\r\n", "\n"))
    return f"WEBVTT\n\n{body.strip()}\n"


_TIMING = re.compile(r"^(\S+ --> \S+)")
_TAG = re.compile(r"<[^>]*>")


def _seconds(timestamp: str) -> float:
    parts = [float(part) for part in timestamp.split(":")]
    return sum(part * 60**power for power, part in enumerate(reversed(parts)))


def unrolled(vtt: str) -> str:
    """Captions with one cue a line, from YouTube's rolling ones.

    YouTube's recognized captions scroll: each cue repeats the line before it
    over the one being spoken, timed word by word, with a cue a hundredth of a second long
    between each pair to hold the finished line. Played in a browser, every line shows twice.
    Each cue here is only what it adds, with the word timings dropped.
    Captions that do not roll come through with only their cue settings dropped.
    """
    cues: list[tuple[str, list[str]]] = []
    # Split only at an empty line: YouTube's rolling cues open with a line of one space.
    for block in re.split(r"\n\n+", vtt.replace("\r\n", "\n")):
        lines = block.strip("\n").split("\n")
        timed = next((n for n, line in enumerate(lines) if "-->" in line), None)
        if timed is None:
            continue
        timing = _TIMING.match(lines[timed])
        if timing is None:
            continue
        start, _, end = timing.group(1).partition(" --> ")
        if _seconds(end) - _seconds(start) < 0.05:
            continue
        text = [_TAG.sub("", line).strip() for line in lines[timed + 1 :]]
        text = [line for line in text if line]
        if cues and len(text) > 1 and text[0] == cues[-1][1][-1]:
            text = text[1:]
        if text:
            cues.append((timing.group(1), text))
    body = "\n\n".join("\n".join([timing, *text]) for timing, text in cues)
    return f"WEBVTT\n\n{body}\n"


def _check_size(embed: Embed, size: int, doc: Document) -> None:
    if size > PAGES_FILE_LIMIT:
        doc.warn(
            Check.VIDEO_TOO_LARGE,
            f"the video {{}} is {size:,} bytes, over the {PAGES_FILE_LIMIT:,} bytes "
            "GitHub Pages will publish; the deploy will fail until it is smaller",
            Shown(embed.url),
        )
