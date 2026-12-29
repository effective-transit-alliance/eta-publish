"""The public comments of an MTA Board meeting, whose document says little more than its date."""

import io
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
import requests
from docs_json import PUBLICATION_URL, field, link, para, rich, text_of, warned
from paths import HOSTS
from PIL import ExifTags
from PIL import Image as Pillow

from eta_publish.board_meeting import describe, look_up_recording, spoken
from eta_publish.board_meeting_card import card
from eta_publish.board_meeting_hero import write_speakers
from eta_publish.build_cache import BUILD_CACHE
from eta_publish.docs_json import JsonObject
from eta_publish.embeds import download
from eta_publish.fonts import fonts
from eta_publish.naming import IMAGE_DIR, UNPUBLISHED_DIR
from eta_publish.nodes import (
    BoardMeeting,
    Card,
    Document,
    DriveClip,
    Embed,
    Figure,
    Platform,
    SpokenComment,
)
from eta_publish.publish import Suggestions, publish
from eta_publish.site import Publication, Site, index_page

DAY = "2026-12-16"
RECORDING: dict[str, object] = {
    "day": DAY,
    "key": "meeting",
    "title": "MTA Board Meeting - 12/16/2026",
    "length": 11955,
    "started": "2026-12-16T13:57:09+00:00",
    "ended": "2026-12-16T17:16:12+00:00",
}


def video(text: str, url: str) -> JsonObject:
    return rich(("Video", {"underline": True}), ": ", (text, link(url)))


def build(
    tmp_path: Path, header: list[JsonObject], body: list[JsonObject], recording: dict[str, object]
) -> tuple[Site, Path]:
    """Build a board meeting's document offline, from what the last build recorded of its video."""
    root = tmp_path / "site"
    dest = root / UNPUBLISHED_DIR / "public-comments/mta-board" / DAY
    dest.mkdir(parents=True)
    url = field(f"URL: /public-comments/mta-board/{DAY}")
    document = {
        "title": "MTA Board Meeting",
        "body": {"content": [para("Header", "HEADING_2"), url, *header, *body]},
        "documentId": "abc",
        "tabId": "t.1",
        "suggestions": Suggestions.REJECTED.value,
    }
    (dest / "doc.json").write_text(json.dumps(document))
    (dest / "recording.json").write_text(json.dumps(recording))
    photo = {"board.photo": {"file": "mta_boardroom.jpg", "width": 597, "height": 336}}
    (dest / "images.json").write_text(json.dumps(photo))
    seconds = (1219, 2730, 190, 10911)
    keys = ("meeting", "meeting", "extra", "meeting")
    cards = {
        f"https://www.youtube.com/watch?v={key}&t={at}s": {"author": "MTA Live", "text": "Meeting"}
        for key, at in zip(keys, seconds, strict=True)
    }
    (dest / "embeds.json").write_text(json.dumps(cards))
    site = publish(
        [Publication(url=PUBLICATION_URL)],
        root,
        Suggestions.REJECTED,
        False,
        False,
        False,
        offline=True,
        archive=False,
        hosts=HOSTS,
    )
    return site, dest


def test_a_meetings_comments_are_published_from_its_date_and_their_times(tmp_path: Path) -> None:
    site, dest = build(
        tmp_path,
        [field("Video: "), field("Publish Due Date: Dec 22, 2026")],
        [
            para("Three of us spoke."),
            para("OPTO on the [G]", "HEADING_1"),
            field("Speaker: Blair Lorenzo"),
            field("Time: 9:17:28\u20139:18:49 AM"),
            para("Good morning."),
            para("Costs", "HEADING_1"),
            # In the MTA's other video, so its time is only for the page to say.
            field("Speaker: Darius Jankauskas"),
            field("Time: 12:25 PM"),
            video("Additional Public Comments", "https://youtu.be/extra"),
            field("Clip: 3:10\u20135:09"),
            para("Hello."),
            para("DeKalb", "HEADING_1"),
            field("Speaker: Khyber Sen"),
            field("Time: 9:42:39\u20139:44:40 AM"),
            para("Hi."),
        ],
        RECORDING,
    )

    assert warned(site) == []
    markdown = (dest / "statement.md").read_text()
    assert (
        markdown
        == """\
MTA Board Meeting Public Comment, December 2026

# OPTO on the G, Costs, and DeKalb

December 22, 2026

![The MTA\u2019s boardroom during a meeting, with the board around a long table \
and staff and the public seated behind](images/mta_boardroom.jpg)\\
The MTA\u2019s boardroom at 2 Broadway, during a meeting in 2015.\\
Credit: MTA (Patrick Cashin)

Three of us spoke.

## OPTO on the G

**Blair Lorenzo** \u00b7 December 16, 2026, 9:17 AM

[Video: Meeting (MTA Live on YouTube, 20:19\u201321:40)](<https://www.youtube.com/watch?v=meeting&t=1219s>)

Good morning.

## Costs

**Darius Jankauskas** \u00b7 December 16, 2026, 12:25 PM

[Video: Additional Public Comments (MTA Live on YouTube, 3:10\u20135:09)](<https://www.youtube.com/watch?v=extra&t=190s>)

Hello.

## DeKalb

**Khyber Sen** \u00b7 December 16, 2026, 9:42 AM

[Video: Meeting (MTA Live on YouTube, 45:30\u201347:31)](<https://www.youtube.com/watch?v=meeting&t=2730s>)

Hi.
"""
    )
    page = (dest / "statement.html").read_text()
    assert (
        'content="MTA Board Meeting Public Comment (Dec 2026): '
        'OPTO on the G, Costs, and DeKalb"' in page
    )
    assert "<span>MTA Board Meeting Public Comment</span> <span>December 2026</span>" in page
    assert "images/mta_boardroom.jpg" in page
    assert "embed/meeting?autoplay=1&amp;start=1219&amp;end=1300" in page
    assert "embed/extra?autoplay=1&amp;start=190&amp;end=309" in page
    assert 'aria-label="Play on YouTube (1:21)"' in page
    assert "images/social_card-mta-board-2026-12-16.jpg" in page
    assert (
        "ETA\u2019s public comments at the December 16, 2026 MTA Board meeting "
        "on OPTO on the G, Costs, and DeKalb." in page
    )
    index = str(index_page(site))
    managers = "Blair Lorenzo, Darius Jankauskas, Khyber Sen"
    assert f'<span class="role">Project Managers</span>: {managers}' in index
    assert "Contributor" not in index


def test_a_committees_meeting_is_named_for_it(tmp_path: Path) -> None:
    title = "MTA Board - NYCT/Bus Committee Meeting - 12/16/2026"
    body = [
        para("OPTO", "HEADING_1"),
        field("Speaker: Blair Lorenzo"),
        field("Time: 9:17:28\u20139:18:49 AM"),
        para("Good morning."),
    ]
    header = [field("Publish Due Date: Dec 22, 2026")]
    site, dest = build(tmp_path, header, body, {**RECORDING, "title": title})

    assert warned(site) == []
    markdown = (dest / "statement.md").read_text()
    assert markdown.startswith("MTA Board Meeting Public Comment, December 2026\n")
    assert "**Blair Lorenzo** \u00b7 NYCT Committee \u00b7 December 16, 2026, 9:17 AM" in markdown
    page = (dest / "statement.html").read_text()
    assert 'content="MTA Board Meeting Public Comment (Dec 2026): OPTO"' in page
    assert "at the December 16, 2026 MTA Board\u2019s NYCT Committee meeting on OPTO." in page


def test_what_is_wrong_with_a_meetings_document_is_warned_about(tmp_path: Path) -> None:
    site, _ = build(
        tmp_path,
        [
            video("November", "https://www.youtube.com/watch?v=meeting"),
            field("Publish Due Date: Dec 22, 2026"),
            field("Goals: Speak."),
        ],
        [
            para("Early", "HEADING_1"),
            field("Speaker: Blair Lorenzo"),
            field("Time: 8:40:00\u20138:42:00 AM"),
            para("Unreadable", "HEADING_1"),
            field("Speaker: Darius Jankauskas"),
            field("Time: 9:25:25\u20139:27:18"),
            para("Nobody", "HEADING_1"),
            field("Time: 11:59:00\u201312:01:00 PM"),
            para("Moved", "HEADING_1"),
            field("Speaker: Khyber Sen"),
            video("Extra", "https://youtu.be/extra?t=100"),
            field("Clip: 3:10\u20135:09"),
        ],
        {**RECORDING, "title": "MTA Board Meeting - 11/18/2026", "length": 11880},
    )

    assert warned(site) == [
        "the `Time:` line has to be a time or a range of them, as in "
        "`9:17:28\u20139:18:49 AM`; ignoring it: `9:25:25\u20139:27:18`",
        "the comment under `Unreadable` has no `Time:` line",
        "the comment under `Nobody` has no `Speaker:` line",
        "the `Video:` link starts at `1:40` and its `Clip:` line at `3:10`; using the `Clip:` line",
        "public comments at a board meeting have no `Goals:` line; take it out",
        "the `Video:` line links `MTA Board Meeting - 11/18/2026`, "
        "which is not of the meeting on `2026-12-16`",
        "the meeting's video is 63 seconds shorter than its stream was, "
        "so a comment may start or end up to that much early; "
        "check each, and correct it with a `Clip:` line",
        "the comment by `Blair Lorenzo` is not in the meeting's video at the time given; "
        "if it is in the MTA\u2019s video of additional public comments, "
        "link that on a `Video:` line under it, with a `Clip:` line for where",
    ]


@pytest.mark.parametrize(
    ("day", "at", "found"),
    [
        ("2026-12-16", None, "live"),
        # Only on the older channel, and titled as a joint meeting.
        ("2026-01-28", None, "joint"),
        # Committees' meetings, not the board's: at 8:30 AM, and two at once at 10 AM.
        ("2026-12-14", None, None),
        ("2026-12-14", "8:29 AM", None),
        ("2026-12-14", "8:59 AM", "bus"),
        ("2026-12-14", "9:45 AM", None),
        ("2026-12-14", "10:15 AM", None),
    ],
)
def test_a_meetings_video_is_found_by_its_date_and_times(
    monkeypatch: pytest.MonkeyPatch, day: str, at: str | None, found: str | None
) -> None:
    channels = {
        "@mta-live": [
            ("live", "MTA Board Meeting - 12/16/2026"),
            ("finance", "MTA Board - Finance Committee Meeting - 12/14/2026"),
            ("audit", "MTA Board - Audit Committee Meeting - 12/14/2026"),
            ("bus", "MTA Board - NYCT/Bus Committee Meeting - 12/14/26"),
        ],
        "@mtainfo": [
            ("older", "MTA Board Meeting - 12/16/2026"),
            # The same meeting on the other channel, which is not a second one.
            ("older-bus", "MTA Board - NYCT/Bus Committee Meeting - 12/14/2026"),
            ("joint", "MTA Joint Committee & Board Meeting - 1/28/2026"),
        ],
    }

    class Channels:
        def __init__(self, options: object) -> None:
            pass

        def __enter__(self) -> Channels:
            return self

        def __exit__(self, *raised: object) -> None:
            pass

        def extract_info(self, url: str, **kwargs: object) -> dict[str, object]:
            videos = channels[url.split("/")[-2]]
            return {"entries": ({"id": key, "title": title} for key, title in videos)}

    def get(session: object, url: str, **kwargs: object) -> requests.Response:
        key = url.partition("v=")[2]
        details = {"title": "A title", "lengthSeconds": "3600"}
        started = f"{day}T{'13:30' if key.endswith('bus') else '15:00'}:00+00:00"
        stream = {"startTimestamp": started, "endTimestamp": f"{day}T16:00:00+00:00"}
        answer = requests.Response()
        answer.status_code = 200
        answer._content = (
            f'<script>var a = {{"videoDetails":{json.dumps(details)},'
            f'"liveBroadcastDetails":{json.dumps(stream)}}};</script>'
        ).encode()
        return answer

    monkeypatch.setattr("eta_publish.board_meeting.YoutubeDL", Channels)
    monkeypatch.setattr("requests.Session.get", get)
    doc = Document(board=BoardMeeting(date.fromisoformat(day)))
    if at is not None:
        doc.blocks.append(SpokenComment(speaker="Blair Lorenzo", time=spoken(at)))
    look_up_recording(doc)
    assert doc.board is not None
    recording = doc.board.recording
    assert (recording.key if recording is not None else None) == found


@pytest.mark.parametrize(
    ("source", "recorded_end", "cut"),
    [
        ("youtube", None, 1.5),
        ("youtube", None, 3),
        ("youtube", 7, 1.5),
        ("drive", 8, 1.5),
        ("drive", 7, 1.5),
        ("neither", None, 1.5),
    ],
)
def test_a_comments_preview_is_a_frame_from_just_after_the_camera_is_on_its_speaker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    recorded_end: int | None,
    cut: float,
) -> None:
    """From YouTube, whose clip a person's build saves in Drive; from Drive, where YouTube refuses,
    as it does all of CI; or with neither, YouTube's picture of the whole meeting and a warning.

    A clip saved before the comment's end changed is replaced where it can be, and else used."""
    # Red until the camera cuts to the speaker, and then blue.
    meeting = tmp_path / "meeting.mp4"
    colors = f"color=red:s=64x64:d={cut}[a];color=blue:s=64x64:d=4[b];[a][b]concat"
    make = ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", colors, str(meeting)]
    subprocess.run(make, check=True)

    class Video:
        def __init__(self, options: dict[str, object]) -> None:
            self.out = str(options["outtmpl"])

        def __enter__(self) -> Video:
            return self

        def __exit__(self, *raised: object) -> None:
            pass

        def download(self, urls: list[str]) -> None:
            if source != "youtube":
                raise ValueError("Sign in to confirm you're not a bot")
            shutil.copyfile(meeting, self.out)

    def get(session: object, url: str, **kwargs: object) -> requests.Response:
        out = io.BytesIO()
        Pillow.new("RGB", (64, 64), "white").save(out, "JPEG")
        answer = requests.Response()
        answer.status_code = 200
        answer._content = out.getvalue()
        answer.headers["content-type"] = "image/jpeg"
        return answer

    saved: list[tuple[str, str, DriveClip | None]] = []

    def upload(doc_id: str, name: str, path: Path, mime: str, *, replaces: DriveClip | None) -> str:
        saved.append((doc_id, name, replaces))
        return "drive-id"

    def from_drive(file_id: str) -> bytes:
        return meeting.read_bytes()

    monkeypatch.setenv(BUILD_CACHE, str(tmp_path / "cache"))
    monkeypatch.setattr("eta_publish.clips.YoutubeDL", Video)
    monkeypatch.setattr("eta_publish.clips.can_upload", lambda: source == "youtube")
    monkeypatch.setattr("eta_publish.clips.upload_beside", upload)
    monkeypatch.setattr("eta_publish.clips.download_drive_file", from_drive)
    monkeypatch.setattr("requests.Session.get", get)
    url = "https://www.youtube.com/watch?v=meeting&t=3s"
    embed = Embed(url=url, platform=Platform.YOUTUBE, key="meeting", start=3, end=8)
    doc = Document(doc_id="abc", file_title="Meeting")
    doc.blocks.append(SpokenComment(speaker="Blair Lorenzo", embed=embed))
    doc.cards[url] = Card(author="MTA Live", text="Meeting", thumbnail="https://i.invalid/hq.jpg")
    before = None if recorded_end is None else DriveClip("drive-id", recorded_end)
    if before is not None:
        doc.media_clips[url] = before
    download(doc, tmp_path)
    download(doc, tmp_path)
    assert doc.media_files[url] == "Blair_Lorenzo_-_MTA_Board_Public_Comment.jpg"
    shown = Pillow.open(tmp_path / IMAGE_DIR / doc.media_files[url]).convert("RGB")
    red, green, blue = shown.resize((1, 1)).tobytes()
    assert blue > 200
    refused = source == "neither"
    assert (red > 200, green > 200) == (refused, refused)
    assert saved == (
        [("abc", "Meeting - Blair Lorenzo (0.03-0.08).mp4", before)] if source == "youtube" else []
    )
    after = DriveClip("drive-id", 8) if source == "youtube" else before
    assert doc.media_clips == ({} if after is None else {url: after})
    assert ("embed-frame-failed" in [w.check.value for w in doc.warnings]) == refused


def test_the_page_opens_with_everyone_who_spoke(tmp_path: Path) -> None:
    """Side by side in the order they spoke, once each, or the boardroom if a frame is missing."""
    doc = Document(title="Comments", board=BoardMeeting(date(2026, 12, 16)))
    (tmp_path / IMAGE_DIR).mkdir()
    for n, (speaker, color) in enumerate([("A B", "red"), ("C D", "blue"), ("A B", "lime")]):
        embed = Embed(url=f"https://youtu.be/{n}", platform=Platform.YOUTUBE, key=str(n))
        doc.blocks.append(SpokenComment(speaker=speaker, embed=embed))
        doc.media_files[embed.url] = f"{n}.jpg"
        Pillow.new("RGB", (192, 108), color).save(tmp_path / IMAGE_DIR / f"{n}.jpg")
        if n:
            doc.media_frames.add(embed.url)
    describe(doc)
    assert write_speakers(doc, tmp_path) is None
    assert isinstance(doc.hero, Figure)
    assert doc.hero.image.filename == "mta_boardroom"

    doc.media_frames.add("https://youtu.be/0")
    drawn = write_speakers(doc, tmp_path)
    assert drawn is not None
    assert text_of(doc.hero.caption) == (
        "From left, A B and C D speaking at the MTA Board meeting on December 16, 2026."
    )
    assert text_of(doc.hero.credit) == "Credit: MTA"
    assert doc.hero.image.alt == "A B and C D speaking at the MTA Board meeting, side by side"
    with Pillow.open(drawn) as picture:
        halves = [picture.convert("RGB").getpixel((x, 540)) for x in (480, 1440)]
    assert [
        max(range(3), key=pixel.__getitem__) for pixel in halves if isinstance(pixel, tuple)
    ] == [
        0,
        2,
    ]


def test_a_long_headline_fits_the_card() -> None:
    """With the top of the logo and the photo still clear of it."""
    room = io.BytesIO()
    Pillow.new("RGB", (900, 900), "black").save(room, "JPEG")
    topics = ", ".join(f"Deinterlining Junction Number {n}" for n in range(9))
    doc = Document(title=topics, overline=("MTA Board Meeting Public Comment", "December 2026"))
    doc.board = BoardMeeting(date(2026, 12, 16))
    drawn = Pillow.open(io.BytesIO(card(doc, room.getvalue(), fonts(offline=True) / "Yaldevi.ttf")))
    assert drawn.size == (1200, 628)
    assert "Patrick Cashin" in drawn.getexif()[ExifTags.Base.Copyright]
    # Only the headline is white on the photo's half, which is black here.
    ink = drawn.convert("L").crop((600, 0, 1200, 628)).point(lambda v: 255 if v > 200 else 0)
    box = ink.getbbox()
    assert box is not None
    left, top, right, bottom = box
    assert top > 200
    assert right < 600 - 20
    assert bottom < 628 - 5
