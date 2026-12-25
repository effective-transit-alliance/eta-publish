"""`eta-publish suggest`: a publication's warnings, written into its Google Doc.

A build reports what it finds to whoever runs it. This puts it where the writers are:
a warning whose fix the code knows becomes a suggested edit at the place it is about,
and one only a person can fix becomes a comment there, ending with the line `key_line` writes.
A warning about no place in the document stays in the build's report.

Signed by the service account `eta-publish-ci`, which each document is shared with as a Commenter.
That is enough to suggest any edit, to comment anywhere, footnotes included,
and to reword, resolve, reopen, and delete its own threads;
not enough to edit the document or accept a suggestion, which stay a person's.

By default it only says what it would do: `--apply` is what writes.
Shared with it only for viewing, a document is still read and planned for, but not written into.
A viewer cannot read the suggestions and comments open in it,
so the plan is made as if there were none.

Run again, it changes only what changed, and nothing at all when nothing did.
Only its own threads are ever touched, and they are told apart from a person's by their author.
A comment is the warning's by its key line.
A suggestion carries no text to keep a key in, so it is the warning's by the edit it makes, where.

The warnings are worked out here rather than read off the last build:
writing to a place needs to know exactly where it is in the document as it is now,
and a build's saved response is of the document as it was.
So the document is read twice, at one revision:
once as the build reads it, with open suggestions left out, to find the warnings,
and once with every suggestion and comment in it, which is what the writes are counted in.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from rich.console import Console, RenderableType
from rich.text import Text
lazy from googleapiclient.discovery import build
lazy from googleapiclient.errors import HttpError

from . import console
from .archive import check_pending, check_unreadable, read_archive_index
from .board_meeting import name_meeting, read_recording
from .build import DOC_JSON, read_image_index, recorded_drive_names, recorded_pixels
from .checks import check, check_charts, check_described, check_pages
from .docs_json import JsonObject
from .embeds import check_embeds, read_embed_index
from .fetch import (
    SERVICE_ACCOUNT,
    WRITE_SCOPES,
    chart_references,
    iter_tabs,
    linked_charts,
    parse_ref,
    saved_charts,
    saved_response,
    select_tab,
    service_account_credentials,
    tab_id,
)
from .images import check_pictures
from .inline import (
    PLACEHOLDER,
    Change,
    Kind,
    Live,
    Overlapping,
    Units,
    Unplaceable,
    align,
    join_deletions,
    read_units,
    suggested_changes,
    wanted_change,
)
from .linked_charts import LINKED_CHARTS
from .nodes import (
    KEY_LABEL,
    Document,
    Edit,
    HeadingLink,
    Link,
    Location,
    Mark,
    Notice,
    ParagraphStyle,
    Replace,
    Shown,
    Span,
    Underline,
    key_line,
    utf16_length,
)
from .parse import parse
from .site import Publication, check_kind, publication_path
from .style import style

READS = 3
"""How many times to read a document before giving up on reading it at one revision,
or to write one batch that someone else's edit got in ahead of."""

COMMENT_LIMIT = 2048
"""The longest a comment can be, in UTF-8 bytes, as the Docs API takes one."""


class SuggestFailed(RuntimeError):
    """A document this could not write into, for a reason to tell the person running it."""


class RevisionChanged(SuggestFailed):
    """A write refused because the document changed after the read it was worked out from."""


# ---- the API ----------------------------------------------------------

METADATA_SCOPE = "https://www.googleapis.com/auth/drive.metadata.readonly"

VIEW_ONLY = (
    f"`eta-publish-ci` can only view this document, so {{what}}: "
    f"share it with `{SERVICE_ACCOUNT}` as a Commenter"
)

UNREAD = (
    "a viewer cannot read the open suggestions and comments, "
    "so this is planned as if there were none"
)


class Api(Protocol):
    """The calls this makes: reading a document, what it may be done to, and writing to it."""

    def can_comment(self, doc_id: str) -> bool:
        """Whether the service account may comment on, and so suggest in, the document.

        Not so when the document is shared with it only for viewing. Editing it is more than enough.
        """
        ...

    def get(self, doc_id: str, inline: bool) -> JsonObject:
        """The whole document, every tab: as the build reads it, or with everything open in it.

        `inline` is every suggestion in the text and every comment thread alongside it.
        """
        ...

    def batch(
        self, doc_id: str, requests: list[JsonObject], suggest: bool, revision: str | None
    ) -> JsonObject:
        """Send `requests` together, as suggestions if `suggest`.

        With a `revision`, only if the document is still at it, or `RevisionChanged`.
        """
        ...


class DocsApi:
    """The Docs API, as the service account."""

    def __init__(self) -> None:
        service = build("docs", "v1", credentials=service_account_credentials())
        # Generated from the discovery document at runtime, as in `fetch`.
        self.documents = service.documents()  # pyrefly: ignore[missing-attribute]
        # Whether the document may be commented on is Drive's to say, and a Docs write only
        # fails after the fact; reading a file's capabilities needs no more than its metadata.
        drive = build(
            "drive",
            "v3",
            credentials=service_account_credentials([*WRITE_SCOPES, METADATA_SCOPE]),
        )
        self.files = drive.files()  # pyrefly: ignore[missing-attribute]

    def can_comment(self, doc_id: str) -> bool:
        request = self.files.get(
            fileId=doc_id, fields="capabilities(canComment,canEdit)", supportsAllDrives=True
        )
        try:
            capabilities = request.execute().get("capabilities", {})
        except HttpError as e:
            raise SuggestFailed(f"could not tell what access it has: {_explain(e)}") from e
        return bool(capabilities.get("canComment") or capabilities.get("canEdit"))

    def get(self, doc_id: str, inline: bool) -> JsonObject:
        extra = {"commentsViewMode": "COMMENTS_VIEW_MODE_INCLUDED"} if inline else {}
        request = self.documents.get(
            documentId=doc_id,
            includeTabsContent=True,
            suggestionsViewMode="SUGGESTIONS_INLINE" if inline else "PREVIEW_WITHOUT_SUGGESTIONS",
            **extra,
        )
        try:
            return request.execute()
        except HttpError as e:
            raise SuggestFailed(_explain(e)) from e

    def batch(
        self, doc_id: str, requests: list[JsonObject], suggest: bool, revision: str | None
    ) -> JsonObject:
        control: JsonObject = {}
        if suggest:
            control["writeMode"] = "SUGGEST"
        if bool(revision):
            control["requiredRevisionId"] = revision
        body: JsonObject = {"requests": requests}
        if control:
            body["writeControl"] = control
        request = self.documents.batchUpdate(documentId=doc_id, body=body)
        try:
            answer = request.execute()
        except HttpError as e:
            if bool(revision) and e.status_code == 400 and "revision" in str(e.reason).lower():
                raise RevisionChanged(str(e.reason)) from e
            raise SuggestFailed(_explain(e)) from e
        # A comment write can fail with the batch still answered 200: only this says so.
        state = answer.get("commentUpdateState", "NO_UPDATES_REQUESTED")
        if state not in ("NO_UPDATES_REQUESTED", "ALL_SAVED"):
            raise SuggestFailed(f"the comments were not saved: `{state}`")
        return answer


def _explain(error: HttpError) -> str:
    """What the API said, with what to do about the refusals that have one thing to do."""
    if error.status_code == 403:
        return (
            f"refused ({error.reason}); the document has to be shared with "
            "the service account as a Commenter"
        )
    if error.status_code == 404:
        return "not found, or not shared with the service account"
    return f"the API returned {error.status_code}: {error.reason}"


# ---- in the way of someone else's suggestion ----------------------------


class Overlap(StrEnum):
    """What to do with a fix whose suggestion would overlap or touch someone else's."""

    SUGGEST = "suggest"
    """Suggest it all the same, over theirs."""
    COMMENT = "comment"
    """Comment instead, with the fix written out."""
    SKIP = "skip"
    """Leave it, and say so."""


def _place_fix(
    live: Live, start: int, end: int, ours: set[str], overlap: Overlap
) -> tuple[int, int]:
    """Where a suggestion for `start` to `end` goes, as `Live.place` puts it with `clear`,
    or over someone else's open suggestion if `overlap` says to suggest anyway.

    Never over one of ours: Docs makes two overlapping suggestions by one author one,
    and a fix merged into one of ours is then neither.
    """
    try:
        return live.place(start, end, clear=True)
    except Overlapping as e:
        if overlap is Overlap.SUGGEST and not e.ids & ours:
            return live.place(start, end, clear=False)
        raise


# ---- the plan ----------------------------------------------------------


class Verb(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    REOPEN = "reopen"
    RESOLVE = "resolve"
    DELETE = "delete"
    KEEP = "keep"
    SKIP = "skip"


DONE = {
    Verb.CREATE: "created",
    Verb.UPDATE: "updated",
    Verb.REOPEN: "reopened",
    Verb.RESOLVE: "resolved",
    Verb.DELETE: "deleted",
    Verb.KEEP: "unchanged",
    Verb.SKIP: "skipped",
}


class Thing(StrEnum):
    COMMENT = "comment"
    SUGGESTION = "suggestion"


@dataclass
class Step:
    """One thing this does to the document, or decides not to, and why."""

    verb: Verb
    thing: Thing
    key: str
    """The warning's key; for a suggestion no warning asks for, what Docs sums it up as."""
    why: str = ""
    mark: Mark | None = None
    notice: Notice | None = None
    """The warning it is for, as the build found it; `None` for a step no warning asks for:
    a comment resolved now that its warning is gone, or a suggestion withdrawn."""
    content: str = ""
    """A comment's text, for one created or updated."""
    comment_id: str = ""
    post_id: str = ""
    suggestion_id: str = ""
    made: str = ""
    """The id of the thread a write made, once it is made."""
    on: str = ""
    """The text a comment of ours is on, for one with no mark to say: one whose warning is gone."""
    done: bool = False
    """Whether its write was sent and taken. A step a failed batch was to make is not."""


def comment_text(notice: Notice, mark: Mark, key: str, fix: str = "") -> str:
    """A comment's text: what the warning says there, then its key, on a line of its own.

    With `fix`, a fix written out in place of the suggestion it could not be made as,
    on a line of its own before the key.
    With an assignee, a mention of them first, which Docs turns into a notification.
    Cut short to fit, which only ever loses words of the warning: the key is what finds it again.
    """
    last = "\n" + key_line(key)
    if fix:
        last = f"\nNot suggested, since it would overlap someone else's suggestion: {fix}." + last
    said = notice.said_at(mark)
    if notice.assignee:
        said = f"+{notice.assignee} {said}"
    room = COMMENT_LIMIT - len(last.encode())
    if len(said.encode()) > room:
        said = said.encode()[: room - len("…".encode())].decode(errors="ignore") + "…"
    return said + last


def key_of(thread: JsonObject) -> str | None:
    """The key a comment ends with, if it is one of ours with a key line."""
    head = thread.get("headPost", {})
    if not head.get("author", {}).get("me"):
        return None
    lines = str(head.get("content", "")).rstrip().splitlines()
    if not lines or not lines[-1].startswith(KEY_LABEL):
        return None
    return lines[-1].removeprefix(KEY_LABEL)


def _order(location: Location | None) -> tuple[int, str, int]:
    """Document order, near enough: the body, then footnotes, then nowhere at all."""
    if location is None:
        return (2, "", 0)
    if location.segment_id is None:
        return (0, "", location.start)
    return (1, location.segment_id, location.start)


def tab_content(document: JsonObject, wanted: str) -> JsonObject:
    """One tab of a document read with `includeTabsContent`."""
    for _, tab in iter_tabs(document.get("tabs", [])):
        if tab_id(tab) == wanted or not wanted:
            return tab.get("documentTab", {})
    raise SuggestFailed(f"no tab `{wanted}` in the document as read for writing")


def _anchor(ranges: list[JsonObject], tab: str) -> Location | None:
    """Where a comment's anchor is in this tab, by its first stretch of text, if it has one."""
    for found in ranges:
        start = found.get("startIndex", 0)
        end = found.get("endIndex", start)
        if end > start:
            return Location(tab, found.get("segmentId"), start, end)
    return None


@dataclass
class Placed:
    """One mark of one warning, as this run wants it in the document."""

    notice: Notice
    mark: Mark
    key: str
    fix: str = ""
    """A fix written out, for a comment made in place of its suggestion."""


def plan(
    notices: Sequence[Notice],
    seen: dict[str | None, Units],
    document: JsonObject,
    tab: str,
    overlap: Overlap = Overlap.COMMENT,
) -> list[Step]:
    """What to do so the document says what the warnings say, and no more of what it said.

    `document` is the whole document read with its suggestions and comments in it,
    at the revision `seen`, the tab as the build read it, is of.
    Only the service account's own threads on this tab are considered.

    A suggestion of ours a person rejected is gone from the text, so the mark it was for
    has no suggestion open and is suggested again, as a resolved comment is reopened:
    a warning is answered by fixing the document, or by fixing `eta-publish` where it is wrong.
    The API has no way to reopen a rejected suggestion, so the new one is a suggestion of its own.

    A fix whose suggestion would overlap or touch someone else's open suggestion
    is done as `overlap` says. As a comment, it is a comment like any other:
    once the suggestion in the way is gone, the fix is suggested and the comment resolved.
    """
    content = tab_content(document, tab)
    lives = {
        segment: align(units, seen.get(segment)) for segment, units in read_units(content).items()
    }
    placed = [Placed(notice, mark, notice.key(mark)) for notice in notices for mark in notice.marks]
    suggesting, instead = _plan_suggestions(
        [p for p in placed if p.mark.fix], document, lives, seen, overlap
    )
    suggested = {
        step.key: step.notice
        for step in suggesting
        if step.verb in (Verb.CREATE, Verb.KEEP) and step.notice is not None
    }
    commenting = [p for p in placed if not p.mark.fix] + instead
    return [*_plan_comments(commenting, document, content, tab, lives, suggested), *suggesting]


def _placeable(mark: Mark, lives: dict[str | None, Live]) -> str:
    """Why a comment on a mark cannot be written where it is, or nothing if it can."""
    where = mark.location
    live = lives.get(where.segment_id)
    if live is None:
        return "its footnote is not in the document as read for writing"
    try:
        live.place(where.start, where.end, clear=False)
    except Unplaceable as e:
        return str(e)
    return ""


def _fixable(
    mark: Mark, lives: dict[str | None, Live], ours: set[str], overlap: Overlap
) -> Unplaceable | None:
    """Why a mark's fix cannot be suggested where it is, or `None` if it can."""
    for edit in mark.fix:
        where = edit.location
        live = lives.get(where.segment_id)
        if live is None:
            return Unplaceable("its footnote is not in the document as read for writing")
        try:
            _place_fix(live, where.start, where.end, ours, overlap)
        except Unplaceable as e:
            return e
    return None


def _theirs(reason: Unplaceable | None, ours: set[str]) -> bool:
    """Whether what is in a fix's way is a suggestion of someone else's."""
    return isinstance(reason, Overlapping) and bool(reason.ids - ours)


def _plan_comments(
    placed: list[Placed],
    document: JsonObject,
    content: JsonObject,
    tab: str,
    lives: dict[str | None, Live],
    suggested: dict[str, Notice],
) -> list[Step]:
    """`suggested` is the keys suggested as a fix, whose comments are resolved as that,
    each with the warning it is suggested for."""
    here = content.get("commentAnchors", {})
    elsewhere = {
        anchor
        for _, other in iter_tabs(document.get("tabs", []))
        if tab_id(other) != tab
        for anchor in other.get("documentTab", {}).get("commentAnchors", {})
    }
    threads: dict[str, list[tuple[Location | None, JsonObject]]] = defaultdict(list)
    for thread in document.get("comments", []):
        key = key_of(thread)
        anchor = thread.get("anchorId", "")
        if key is None or (anchor in elsewhere and anchor not in here):
            continue
        # One whose anchor is in no tab at all is ours wherever its key is warned:
        # its text is gone, so nothing says which tab it was on.
        where = _anchor(here.get(anchor, {}).get("ranges", []), tab)
        threads[key].append((where, thread))
    marks: dict[str, list[Placed]] = defaultdict(list)
    for one in placed:
        marks[one.key].append(one)

    steps: list[Step] = []
    for key in sorted(set(threads) | set(marks), key=lambda k: (k not in marks, k)):
        wanted = sorted(marks.get(key, []), key=lambda p: _order(p.mark.location))
        have = sorted(threads.get(key, []), key=lambda t: _order(t[0]))
        # Each comment with the warning at the very place it is on, first;
        # only the rest are paired in document order, so fixing one of two places
        # resolves the comment on that place and not the other.
        pairs: list[tuple[Placed | None, tuple[Location | None, JsonObject] | None]] = []
        unmatched: list[Placed] = []
        for one in wanted:
            spot = _comment_place(one.mark, lives)
            hit = next((t for t in have if spot is not None and _anchored_on(t[0], spot)), None)
            if hit is None:
                unmatched.append(one)
                continue
            have.remove(hit)
            pairs.append((one, hit))
        for n in range(max(len(unmatched), len(have))):
            pairs.append(
                (unmatched[n] if n < len(unmatched) else None, have[n] if n < len(have) else None)
            )
        for one, had in pairs:
            if had is None:
                assert one is not None
                steps.append(_create_comment(one, lives))
                continue
            where, thread = had
            ids = {
                "comment_id": thread["commentId"],
                "post_id": thread.get("headPost", {}).get("postId", ""),
            }
            if one is None:
                if thread.get("status") != "RESOLVED":
                    why = "suggested as a fix now" if key in suggested else "no longer warned"
                    on = _live_text(lives, where)
                    steps.append(
                        Step(
                            Verb.RESOLVE,
                            Thing.COMMENT,
                            key,
                            why,
                            notice=suggested.get(key),
                            on=on,
                            **ids,
                        )
                    )
                continue
            text = comment_text(one.notice, one.mark, key, one.fix)
            if where is None:
                steps.append(
                    Step(
                        Verb.DELETE,
                        Thing.COMMENT,
                        key,
                        "the text it was on is gone",
                        notice=one.notice,
                        **ids,
                    )
                )
                steps.append(_create_comment(one, lives, "where the warning now is"))
                continue
            kept = True
            if thread.get("headPost", {}).get("content", "") != text:
                steps.append(
                    Step(
                        Verb.UPDATE,
                        Thing.COMMENT,
                        key,
                        "the warning says something else now",
                        mark=one.mark,
                        notice=one.notice,
                        content=text,
                        **ids,
                    )
                )
                kept = False
            if thread.get("status") == "RESOLVED":
                steps.append(
                    Step(
                        Verb.REOPEN,
                        Thing.COMMENT,
                        key,
                        "resolved while the warning is still there",
                        mark=one.mark,
                        notice=one.notice,
                        **ids,
                    )
                )
                kept = False
            if kept:
                steps.append(
                    Step(Verb.KEEP, Thing.COMMENT, key, mark=one.mark, notice=one.notice, **ids)
                )
    return steps


def _live_text(lives: dict[str | None, Live], where: Location | None) -> str:
    """The text at `where` in the document as read for writing, or nothing if it is not there."""
    live = lives.get(where.segment_id) if where is not None else None
    if where is None or live is None or where.end > len(live.units.chars):
        return ""
    return live.units.text(where.start, where.end)


def _create_comment(one: Placed, lives: dict[str | None, Live], why: str = "") -> Step:
    reason = _placeable(one.mark, lives)
    if reason:
        return Step(Verb.SKIP, Thing.COMMENT, one.key, reason, mark=one.mark, notice=one.notice)
    if one.fix and not why:
        why = "its fix would overlap someone else's suggestion"
    text = comment_text(one.notice, one.mark, one.key, one.fix)
    return Step(
        Verb.CREATE, Thing.COMMENT, one.key, why, mark=one.mark, notice=one.notice, content=text
    )


def _plan_suggestions(
    placed: list[Placed],
    document: JsonObject,
    lives: dict[str | None, Live],
    seen: dict[str | None, Units],
    overlap: Overlap,
) -> tuple[list[Step], list[Placed]]:
    """The steps for the marks with a fix, and the marks to comment on instead."""
    ours = _own_suggestions(document)
    mine = set(ours)
    open_ids = {sid for sid, thread in ours.items() if thread.get("status") == "OPEN"}
    on_tab = suggested_changes(lives, open_ids)
    # Each open change of ours, by what it changes, with the suggestions making it.
    open_changes: dict[Change, list[tuple[str, Change]]] = defaultdict(list)
    for sid, changes in on_tab.items():
        for change in changes:
            open_changes[change].append((sid, change))
            if change.kind is Kind.REPLACE and change.start < change.end and change.value:
                # Also the deletion and the insertion it is made of: a deletion and
                # an insertion at its start, sent together for two marks, are one
                # suggestion in Docs, and each mark's is in it.
                for part in (replace(change, value=""), replace(change, end=change.start)):
                    open_changes[part].append((sid, part))

    steps: list[Step] = []
    creating: list[tuple[Step, Placed]] = []
    claimed: set[str] = set()
    for one in sorted(placed, key=lambda p: _order(p.mark.location)):
        changes = join_deletions(wanted_change(edit, seen) for edit in one.mark.fix)
        made = [
            next((m for m in open_changes.get(change, ()) if change.underlined_as(m[1])), None)
            for change in changes
        ]
        if None not in made:
            for change, match in zip(changes, made, strict=True):
                if match is not None:
                    open_changes[change].remove(match)
                    claimed.add(match[0])
            steps.append(
                Step(Verb.KEEP, Thing.SUGGESTION, one.key, mark=one.mark, notice=one.notice)
            )
            continue
        step = Step(Verb.CREATE, Thing.SUGGESTION, one.key, mark=one.mark, notice=one.notice)
        creating.append((step, one))
        steps.append(creating[-1][0])
    deleting: set[str] = set()
    for sid in sorted(set(on_tab) - claimed):
        segments = {change.segment for change in on_tab[sid]}
        said = str(ours[sid].get("summaryText", sid))
        if not all(lives[segment].aligned for segment in segments):
            steps.append(
                Step(
                    Verb.SKIP,
                    Thing.SUGGESTION,
                    said,
                    "the text there has changed since the warnings were read",
                    suggestion_id=sid,
                )
            )
            continue
        deleting.add(sid)
        steps.append(
            Step(Verb.DELETE, Thing.SUGGESTION, said, "no warning asks for it", suggestion_id=sid)
        )
    # Placed in the text as it will be once those are deleted, which is how it is placed
    # when it is written: a fix that changed overlaps its old suggestion until that is gone.
    after = {
        segment: align(live.units.without(deleting), seen.get(segment))
        for segment, live in lives.items()
    }
    planned: dict[str | None, list[tuple[int, int]]] = defaultdict(list)
    instead: list[Placed] = []
    commented: set[int] = set()
    for step, one in creating:
        unplaceable = _fixable(one.mark, after, mine, Overlap.SKIP)
        if _theirs(unplaceable, mine) and overlap is Overlap.COMMENT:
            fix = "; ".join(
                _comment_text(_edit_said(edit, seen, width=None)) for edit in one.mark.fix
            )
            instead.append(replace(one, fix=fix))
            commented.add(id(step))
            continue
        if _theirs(unplaceable, mine) and overlap is Overlap.SUGGEST:
            unplaceable = _fixable(one.mark, after, mine, overlap)
            if unplaceable is None:
                step.why = "over someone else's open suggestion"
        reason = str(unplaceable or "")
        assert step.mark is not None
        spans = [(e.location.segment_id, e.location.start, e.location.end) for e in step.mark.fix]
        if not reason and any(
            _overlap((start, end), other)
            for segment, start, end in spans
            for other in planned[segment]
        ):
            # Placed in one read and sent last to first, the second of two edits
            # on the same text would be placed in text the first has already moved.
            reason = "it overlaps another fix made in this run"
        if reason:
            step.verb = Verb.SKIP
            step.why = reason
            continue
        for segment, start, end in spans:
            planned[segment].append((start, end))
    # A fix commented on instead is that comment's step, not one of these.
    return [step for step in steps if id(step) not in commented], instead


def _own_suggestions(document: JsonObject) -> dict[str, JsonObject]:
    """The service account's own suggestions on the document, by id, whatever their status."""
    return {
        thread["suggestionId"]: thread
        for thread in document.get("suggestions", [])
        if thread.get("headPost", {}).get("author", {}).get("me")
    }


def _overlap(one: tuple[int, int], other: tuple[int, int]) -> bool:
    """Whether two edits' places share text, or are one point; touching is not overlapping."""
    (start, end), (other_start, other_end) = one, other
    if start == end and other_start == other_end:
        return start == other_start
    if start == end:
        return other_start < start < other_end
    if other_start == other_end:
        return start < other_start < end
    return start < other_end and other_start < end


# ---- carrying it out ---------------------------------------------------


def _range(tab: str, segment: str | None, start: int, end: int) -> JsonObject:
    found: JsonObject = {"startIndex": start, "endIndex": end}
    if bool(segment):
        found["segmentId"] = segment
    if tab:
        found["tabId"] = tab
    return found


def _point(tab: str, segment: str | None, index: int) -> JsonObject:
    found: JsonObject = {"index": index}
    if bool(segment):
        found["segmentId"] = segment
    if tab:
        found["tabId"] = tab
    return found


def _thread_requests(steps: list[Step]) -> list[JsonObject]:
    """Every change to a thread already there, none of which moves any text."""
    requests: list[JsonObject] = []
    for step in steps:
        if step.thing is Thing.COMMENT:
            if step.verb is Verb.UPDATE:
                requests.append(
                    {
                        "updateCommentPost": {
                            "commentId": step.comment_id,
                            "postId": step.post_id,
                            "content": step.content,
                        }
                    }
                )
            elif step.verb in (Verb.REOPEN, Verb.RESOLVE):
                action = "REOPEN" if step.verb is Verb.REOPEN else "RESOLVE"
                requests.append(
                    {
                        "addCommentReply": {
                            "commentId": step.comment_id,
                            "post": {"commentAction": action},
                        }
                    }
                )
            elif step.verb is Verb.DELETE:
                requests.append({"deleteComment": {"commentId": step.comment_id}})
        elif step.verb is Verb.DELETE:
            requests.append({"deleteSuggestion": {"suggestionId": step.suggestion_id}})
    return requests


def _comment_place(mark: Mark, lives: dict[str | None, Live]) -> tuple[str | None, int, int] | None:
    """Where a comment on `mark` goes in the document as read for writing, or `None`.

    A comment is on text, so one about a point is on the character after it,
    or the one before where the next is not text: a paragraph's newline,
    which Docs leaves out of an anchor, or a table's edge.
    """
    where = mark.location
    live = lives.get(where.segment_id)
    if live is None:
        return None
    try:
        start, end = live.place(where.start, where.end, clear=False)
    except Unplaceable:
        return None
    if start == end:
        chars = live.units.chars
        after = chars[start] if start < len(chars) else PLACEHOLDER
        if start > 0 and after in ("\n", PLACEHOLDER):
            start -= 1
        else:
            end += 1
    return where.segment_id, start, end


def _anchored_on(where: Location | None, spot: tuple[str | None, int, int]) -> bool:
    """Whether a comment anchored at `where` is on `spot`, as `_comment_place` gives one.

    The API drops a newline ending an anchor, so one ending one unit short is on it too.
    """
    if where is None:
        return False
    segment, start, end = spot
    return where.segment_id == segment and where.start == start and where.end in (end, end - 1)


def _comment_request(step: Step, lives: dict[str | None, Live], tab: str) -> JsonObject:
    assert step.mark is not None
    if lives.get(step.mark.location.segment_id) is None:
        raise Unplaceable("its footnote is not in the document as read for writing")
    where = step.mark.location
    live = lives[where.segment_id]
    live.place(where.start, where.end, clear=False)
    spot = _comment_place(step.mark, lives)
    assert spot is not None
    segment, start, end = spot
    insert: JsonObject = {"content": step.content, "range": _range(tab, segment, start, end)}
    if step.notice is not None and step.notice.assignee:
        insert["assigneeEmailAddress"] = step.notice.assignee
    return {"insertComment": insert}


def _suggestion_requests(
    step: Step, lives: dict[str | None, Live], tab: str, ours: set[str], overlap: Overlap
) -> list[tuple[str | None, int, int, list[JsonObject]]]:
    """Each edit of a mark's fix as the requests making it, with where it starts."""
    assert step.mark is not None
    made = []
    for edit in step.mark.fix:
        where = edit.location
        segment = where.segment_id
        live = lives.get(segment)
        if live is None:
            raise Unplaceable("its footnote is not in the document as read for writing")
        if isinstance(edit, ParagraphStyle):
            start, end = live.place(where.start, where.end, clear=False)
        else:
            start, end = _place_fix(live, where.start, where.end, ours, overlap)
        requests: list[JsonObject] = []
        match edit:
            case Replace(text=text):
                # Deleted first: a suggested deletion leaves its text where it was,
                # so the insertion goes in at the same index, before it,
                # which is how Docs shows a replacement.
                if end > start:
                    requests.append(
                        {"deleteContentRange": {"range": _range(tab, segment, start, end)}}
                    )
                if text:
                    requests.append(
                        {"insertText": {"location": _point(tab, segment, start), "text": text}}
                    )
                if text and edit.sets_underlines:
                    # Docs styles inserted text as the text beside it, often an underlined label.
                    # Before the links, since linking text underlines it.
                    requests.append(
                        {
                            "updateTextStyle": {
                                "range": _range(tab, segment, start, start + utf16_length(text)),
                                "textStyle": {"underline": False},
                                "fields": "underline",
                            }
                        }
                    )
                requests += _inserted_links(tab, segment, start, edit.links)
                for first, last in edit.underlines:
                    requests.append(
                        {
                            "updateTextStyle": {
                                "range": _range(tab, segment, start + first, start + last),
                                "textStyle": {"underline": True},
                                "fields": "underline",
                            }
                        }
                    )
            case Underline(underline=underline):
                requests.append(
                    {
                        "updateTextStyle": {
                            "range": _range(tab, segment, start, end),
                            "textStyle": {"underline": underline},
                            "fields": "underline",
                        }
                    }
                )
            case Link(url=url):
                requests.append(
                    {
                        "updateTextStyle": {
                            "range": _range(tab, segment, start, end),
                            # A field left out of `textStyle` is cleared.
                            "textStyle": {"link": {"url": url}} if url else {"underline": True},
                            "fields": "link" if url else "link,underline",
                        }
                    }
                )
            case HeadingLink(heading_id=heading_id):
                heading: JsonObject = {"id": heading_id}
                if tab:
                    heading["tabId"] = tab
                requests.append(
                    {
                        "updateTextStyle": {
                            "range": _range(tab, segment, start, end),
                            "textStyle": {"link": {"heading": heading}, "italic": False},
                            "fields": "link,italic",
                        }
                    }
                )
            case ParagraphStyle(style=named):
                requests.append(
                    {
                        "updateParagraphStyle": {
                            "range": _range(tab, segment, start, max(end, start + 1)),
                            "paragraphStyle": {"namedStyleType": named},
                            "fields": "namedStyleType",
                        }
                    }
                )
        made.append((segment, start, end, requests))
    return made


def _inserted_links(
    tab: str, segment: str | None, start: int, links: tuple[tuple[int, int, str], ...]
) -> list[JsonObject]:
    """The links in text just inserted at `start`.

    Docs makes a style on a suggested insertion part of that suggestion, not one of its own,
    so long as it is on nothing but the inserted text."""
    return [
        {
            "updateTextStyle": {
                "range": _range(tab, segment, start + first, start + last),
                "textStyle": {"link": {"url": url}},
                "fields": "link",
            }
        }
        for first, last, url in links
    ]


def read(api: Api, doc_id: str) -> tuple[JsonObject, JsonObject]:
    """The document as the build reads it and with everything in it, at one revision."""
    for _ in range(READS):
        preview = api.get(doc_id, inline=False)
        inline = api.get(doc_id, inline=True)
        if preview.get("revisionId") == inline.get("revisionId"):
            return preview, inline
    raise SuggestFailed("the document changed every time it was read; try again")


def carry_out(
    api: Api,
    doc_id: str,
    tab: str,
    steps: list[Step],
    seen: dict[str | None, Units],
    overlap: Overlap = Overlap.COMMENT,
) -> None:
    """Make the writes `steps` plan, in three batches, reading the document again before each.

    Changes to threads already there first, which go by id and move no text.
    Then the new comments, then the new suggestions, each placed in the document as just read:
    a suggestion deleted in the first batch takes its text with it.
    The suggestions go last to first, so none moves the place of one after it.
    The last two are sent only if the document is still at the revision they were placed in,
    and placed again if it is not. A step that can no longer be placed is skipped,
    and so is a suggestion someone else's has got in the way of since the plan,
    unless `overlap` says to suggest anyway.
    """
    threads = _thread_requests(steps)
    if threads:
        api.batch(doc_id, threads, suggest=False, revision=None)
        for step in steps:
            if step.verb in (Verb.UPDATE, Verb.REOPEN, Verb.RESOLVE, Verb.DELETE):
                step.done = True
    for thing in (Thing.COMMENT, Thing.SUGGESTION):
        wanted = [s for s in steps if s.verb is Verb.CREATE and s.thing is thing]
        if not wanted:
            continue
        why = {id(step): step.why for step in wanted}
        for attempt in range(READS):
            # Every one placed afresh in each read, a step skipped in the last included.
            for step in wanted:
                step.verb = Verb.CREATE
                step.why = why[id(step)]
            creating = list(wanted)
            _, inline = read(api, doc_id)
            ours = set(_own_suggestions(inline))
            lives = {
                segment: align(units, seen.get(segment))
                for segment, units in read_units(tab_content(inline, tab)).items()
            }
            placed: list[tuple[Step, list[tuple[str | None, int, int, list[JsonObject]]]]] = []
            for step in creating:
                try:
                    if thing is Thing.COMMENT:
                        placed.append((step, [(None, 0, 0, [_comment_request(step, lives, tab)])]))
                    else:
                        placed.append((step, _suggestion_requests(step, lives, tab, ours, overlap)))
                except Unplaceable as e:
                    step.verb = Verb.SKIP
                    step.why = str(e)
            creating = [step for step, _ in placed]
            if not placed:
                break
            edits = [
                (segment, start, end, n, requests)
                for n, (_, made) in enumerate(placed)
                for segment, start, end, requests in made
            ]
            # Last to first within each segment: an insertion moves only what comes after it.
            # A range starting at an insertion point must still see the original text.
            edits.sort(key=lambda e: (e[0] or "", e[1], e[2]), reverse=True)
            requests = [request for *_, made in edits for request in made]
            owners = [n for *_, n, made in edits for _ in made]
            try:
                answer = api.batch(
                    doc_id,
                    requests,
                    suggest=thing is Thing.SUGGESTION,
                    revision=inline.get("revisionId"),
                )
            except RevisionChanged:
                if attempt + 1 == READS:
                    raise
                continue
            _record(answer, placed, owners)
            for step, _ in placed:
                step.done = True
            break


def _record(
    answer: JsonObject,
    placed: list[tuple[Step, list[tuple[str | None, int, int, list[JsonObject]]]]],
    owners: list[int],
) -> None:
    """Note on each step the id of what its requests made."""
    replies = answer.get("replies", [])
    suggested = answer.get("suggestionResponses", [])
    for n, owner in enumerate(owners):
        step = placed[owner][0]
        reply = replies[n] if n < len(replies) else {}
        thread = (reply or {}).get("insertComment", {}).get("commentThread", {})
        made = [thread.get("commentId", "")] if thread else []
        if n < len(suggested):
            made += (suggested[n] or {}).get("createdSuggestionIds", [])
        for one in made:
            if one and one not in step.made.split(", "):
                step.made = ", ".join(filter(None, [step.made, one]))


# ---- the warnings --------------------------------------------------------


def warnings_of(document: JsonObject, records: Path | None) -> tuple[Document, list[str]]:
    """The document parsed and checked as a build checks it, and anything to say about that.

    In the order `build.build_one` runs its checks, with what the last build recorded
    (image shapes, embeds, archive captures) read from `records`, its directory,
    and nothing written. The only downloads are the pictures `check_pictures` needs,
    to say whether one differs from its source or crops to nothing.

    A document with nothing saying where it publishes is still written into, which a build
    refuses: what is said about that, and the checks that need a path left out.
    So is one whose pictures could not be downloaded, without those two checks.
    """
    # Named as a build that does not download the pictures names them,
    # so a picture placed twice is called what the page calls it.
    doc = (
        parse(document)
        if records is None
        else parse(document, recorded_pixels(records), recorded_drive_names(records))
    )
    if records is not None:
        read_recording(doc, records)
    name_meeting(doc)
    check(doc, suggest_header_fields=True)
    said: list[str] = []
    try:
        publication_path(doc)
        check_kind(doc)
    except ValueError as e:
        said.append(f"{e}; written into all the same")
    style(doc)
    try:
        check_pictures(doc)
    except (OSError, ValueError) as e:
        said.append(
            f"could not download the pictures to check them ({e}); written into all the same"
        )
    if records is not None:
        read_image_index(records, doc)
    check_described(doc)
    check_charts(doc)
    if records is not None:
        read_embed_index(records, doc)
    check_embeds(doc)
    if records is not None:
        read_archive_index(records, doc)
    check_pages(doc)
    check_pending(doc)
    check_unreadable(doc)
    return doc, said


def mismatch(publication: Publication, doc: Document) -> str:
    """How the document is not the one the entry names, or nothing.

    Only the name and the tab: those say whether this is the document meant at all,
    and writing into the wrong one is the mistake this has to refuse.
    """
    for said, expected, found in (
        ("calls this", publication.name, doc.file_title),
        ("expects the tab", publication.tab, doc.tab_title),
    ):
        if expected is not None and expected != found:
            return f"the list {said} `{expected}`, but the document says `{found}`"
    return ""


# ---- one publication, and all of them ---------------------------------------


@dataclass
class Outcome:
    publication: Publication
    steps: list[Step] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    error: str = ""
    warnings: list[Notice] = field(default_factory=list)
    """Every warning the build found, in the order it lists them, as the output shows them."""
    seen: dict[str | None, Units] = field(default_factory=dict)
    """The tab as the build read it, for quoting what a step is on."""


def read_linked_charts(document: JsonObject, records: Path | None) -> None:
    """Put into `document` what Sheets says of the charts it links, as the build's fetch does.

    Without it every linked chart is warned of as unsaved, since the parser reads them
    from the response and the document as Docs answers has none.
    The records the last build saved in `records` stand for a chart Sheets could not answer for.
    """
    saved = saved_response(records / DOC_JSON) if records is not None else {}
    charts = linked_charts(chart_references(document), saved_charts(saved))
    if charts:
        document[LINKED_CHARTS] = charts


def suggest(
    api: Api,
    publication: Publication,
    records: Path | None,
    apply: bool,
    warnings: Callable[[JsonObject, Path | None], tuple[Document, list[str]]] | None = None,
    overlap: Overlap = Overlap.COMMENT,
) -> Outcome:
    """Work out what writing into one publication's document takes, and do it if `apply`.

    `warnings` is how the warnings are found, `warnings_of` unless a test says otherwise.
    """
    outcome = Outcome(publication)
    if "docs.google.com" not in publication.url and Path(publication.url).exists():
        outcome.error = "a saved response, not a document: there is nothing to write into"
        return outcome
    doc_id, wanted = parse_ref(publication.url)
    try:
        commenter = api.can_comment(doc_id)
        if commenter:
            preview, inline = read(api, doc_id)
        else:
            # A viewer may read the document only as the build does: planned against that,
            # every step is new, and nothing in the way of one is seen.
            preview = inline = api.get(doc_id, inline=False)
            outcome.notes.append(UNREAD)
        document = select_tab(preview, wanted)
        read_linked_charts(document, records)
        doc, said = (warnings or warnings_of)(document, records)
        outcome.notes += said
        wrong = mismatch(publication, doc)
        if wrong:
            raise SuggestFailed(wrong)
        tab = str(document.get("tabId", ""))
        outcome.seen = read_units(document)
        outcome.warnings = list(doc.warnings)
        notices = [notice for notice in doc.warnings if notice.marks]
        outcome.steps = plan(notices, outcome.seen, inline, tab, overlap)
        if not commenter:
            if apply:
                raise SuggestFailed(VIEW_ONLY.format(what="nothing was written"))
            outcome.notes.append(VIEW_ONLY.format(what="`--apply` could not write it"))
        if apply:
            carry_out(api, doc_id, tab, outcome.steps, outcome.seen, overlap)
    except (SuggestFailed, LookupError, ValueError) as e:
        outcome.error = str(e)
    return outcome


IMAGE = "\ufffc"
"""What a unit that is not text, such as an image, is in a comment's quote of the text.

The character Unicode has for one, so a comment on an image does not read as one on a space.
"""


def _shown(text: str, width: int | None = 40, image: str = IMAGE) -> Shown:
    """`text` as a value to show, exactly, so each space in it shows; a line break is `↵`.

    Text of nothing but spaces has each written `·`, which nothing else would show.
    A unit that is not text is `image`: `IMAGE` in a comment, a word on the command line.
    """
    text = text.replace(PLACEHOLDER, image).replace("\n", "↵")
    if not text.strip(" "):
        text = text.replace(" ", "·")
    return Shown(text if width is None or len(text) <= width else text[: width - 1] + "…")


def _quoted(text: str, width: int | None = 40, image: str = IMAGE) -> str:
    """`text` in quotes, as a comment written into a document says it."""
    return f"“{_shown(text, width, image).value}”"


def _comment_text(spans: tuple[Span, ...]) -> str:
    """Spans as a comment says them: a value in quotes, where the command line colours it."""
    return "".join(f"“{span.value}”" if isinstance(span, Shown) else str(span) for span in spans)


def _joined(parts: Sequence[tuple[Span, ...]], between: str = "; ") -> tuple[Span, ...]:
    """Each run of spans one after another, with `between` in between."""
    spans: list[Span] = []
    for number, part in enumerate(parts):
        if number:
            spans.append(between)
        spans.extend(part)
    return tuple(spans)


SAID_IMAGE = "[image]"
"""An image inside text the command line quotes: a terminal draws `IMAGE` as a box or nothing."""


def _said_on(text: str) -> tuple[Span, ...]:
    """The text a step is on, as the command line says it: an image alone is `the image`."""
    if not text:
        return ("a point",)
    if set(text) == {PLACEHOLDER}:
        return ("the image",)
    return (_shown(text, image=SAID_IMAGE),)


PHRASES: dict[tuple[Verb, Thing], tuple[str, str]] = {
    (Verb.CREATE, Thing.COMMENT): ("comment on {}", "commented on {}"),
    (Verb.CREATE, Thing.SUGGESTION): ("suggest {}", "suggested {}"),
    (Verb.UPDATE, Thing.COMMENT): ("reword the comment on {}", "reworded the comment on {}"),
    (Verb.REOPEN, Thing.COMMENT): ("reopen the comment on {}", "reopened the comment on {}"),
    (Verb.RESOLVE, Thing.COMMENT): ("resolve the comment on {}", "resolved the comment on {}"),
    (Verb.DELETE, Thing.COMMENT): ("delete the comment", "deleted the comment"),
    (Verb.DELETE, Thing.SUGGESTION): ("withdraw the suggestion {}", "withdrew the suggestion {}"),
    (Verb.SKIP, Thing.COMMENT): ("skip the comment on {}", "skipped the comment on {}"),
    (Verb.SKIP, Thing.SUGGESTION): ("skip suggesting {}", "skipped suggesting {}"),
}
"""Each step in words, as a plan and as done; `{}` is what it is on or what it changes."""

ARROW = "→"
"""The mark in front of each step: what is done with the warning above it, or on its own,
with what no warning asks for. One mark for every kind, coloured by kind, so it never
reads as another warning's `!` or another item of a warning's list."""

COLOURS = {
    Verb.CREATE: "bold green",
    Verb.UPDATE: "bold blue",
    Verb.REOPEN: "bold blue",
    Verb.RESOLVE: "bold green",
    Verb.DELETE: "bold red",
    Verb.KEEP: "dim",
    Verb.SKIP: "bold yellow",
}
"""What colour each kind of step's mark is, so the eye can run down them."""

KEPT = {Thing.COMMENT: "already commented", Thing.SUGGESTION: "already suggested"}
"""A warning's mark left as it is, by what it already is in the document."""


def describe(step: Step, seen: dict[str | None, Units], log: Console, done: bool = False) -> Text:
    """One step in words: the warning it is for, what it does, and why.

    The warning by its check alone, which is what a reader knows it by.
    Not by the rest of its key, which is what a later run knows it by:
    an image's file name there is one nobody has seen.
    `done` says it as done rather than as a plan.
    What the document says is a value, written as `log` writes one.
    A step under its warning goes without the check, which the warning above it is.
    """
    what: tuple[Span, ...] = ()
    if step.mark is not None:
        where = step.mark.location
        units = seen.get(where.segment_id)
        if step.thing is Thing.SUGGESTION:
            what = _joined(
                [
                    _edit_said(edit, seen, image=SAID_IMAGE, suggesting=True)
                    for edit in step.mark.fix
                ]
            )
        elif units is not None:
            what = _said_on("" if where.empty else units.text(where.start, where.end))
            what += (" in a footnote",) if bool(where.segment_id) else ()
    elif step.thing is Thing.SUGGESTION:
        what = (_shown(step.key, image=SAID_IMAGE),)
    else:
        what = _said_on(step.on) if step.on else ("text that is gone",)
    plan, past = PHRASES[step.verb, step.thing]
    before, _, after = (past if done else plan).partition("{}")
    line = Text()
    if step.notice is None and (step.thing is Thing.COMMENT or step.mark is not None):
        check = step.key.partition(": ")[0]
        line.append(check, style=console.SHOWN).append(": ")
    spans = (before, *what, after) if "{}" in plan else (before,)
    line.append_text(console.spoken(spans, log))
    if step.why:
        line.append(f": {step.why}", style="dim")
    return line


def _edit_said(
    edit: Edit,
    seen: dict[str | None, Units],
    width: int | None = 40,
    image: str = IMAGE,
    suggesting: bool = False,
) -> tuple[Span, ...]:
    """One edit in words, its text cut to `width`; `None` writes it out whole.

    As a comment writes a fix out, or `suggesting`, as what to suggest:
    `suggest inserting`, where a comment says `insert`.
    The text it names is a value, left for the caller to quote or colour.
    """
    where = edit.location
    units = seen.get(where.segment_id)
    old = units.text(where.start, where.end) if units is not None else ""

    def quoted(text: str) -> Shown:
        return _shown(text, width, image)

    def doing(plain: str, ing: str) -> str:
        return ing if suggesting else plain

    match edit:
        case Replace(text=text):
            if not old:
                return (f"{doing('insert', 'inserting')} ", quoted(text))
            if not text:
                return (f"{doing('delete', 'deleting')} ", quoted(old))
            return (doing("", "changing "), quoted(old), " to ", quoted(text))
        case Underline(underline=underline):
            if underline:
                return (f"{doing('underline', 'underlining')} ", quoted(old))
            return (f"{doing('take', 'taking')} the underline off ", quoted(old))
        case Link(url=""):
            return (f"{doing('take', 'taking')} the link off ", quoted(old))
        case Link(url=url):
            return (f"{doing('link', 'linking')} ", quoted(old), f" to {url}")
        case HeadingLink():
            return (
                f"{doing('link', 'linking')} ",
                quoted(old),
                f" to its heading and {doing('take', 'taking')} the italics off",
            )
        case ParagraphStyle(style=named):
            return (f"{doing('make', 'making')} the paragraph {named}",)


def write(outcome: Outcome, apply: bool, log: Console) -> None:
    """What was done to one publication's document, or would be.

    Laid out as a build lays out a publication: its heading, then each warning
    exactly as the build writes it, each with a line under it for what is done with it.
    Then a line for each step no warning asks for, which has no warning to show.
    The heading has no `✓` and no path: this builds no page and puts it nowhere.
    """
    heading = Text(outcome.publication.name or outcome.publication.url, style="bold")
    if bool(outcome.publication.tab):
        heading.append(" · ", style="dim").append(f"tab {outcome.publication.tab}")
    if outcome.warnings:
        count = len(outcome.warnings)
        heading.append(" · ", style="dim")
        heading.append(f"{count} warning{'' if count == 1 else 's'}", "yellow")
    console.write(heading, log)
    for note in outcome.notes:
        console.write(console.note("{}", note), log)
    under: dict[int, list[Step]] = defaultdict(list)
    alone: list[Step] = []
    for step in outcome.steps:
        if step.notice is None:
            alone.append(step)
        else:
            under[id(step.notice)].append(step)
    for notice in outcome.warnings:
        console.write(console.notice(notice, log), log)
        steps = under[id(notice)]
        for step in steps:
            if step.verb is not Verb.KEEP:
                console.write(_step_line(step, outcome.seen, apply, log, "    "), log)
        kept = Counter(step.thing for step in steps if step.verb is Verb.KEEP)
        if kept:
            said = "; ".join(
                KEPT[thing] + ("" if count == 1 else f" in {count} places")
                for thing, count in sorted(kept.items())
            )
            line = Text(f"{said}, unchanged", style="dim")
            console.write(console.item(Text(ARROW, COLOURS[Verb.KEEP]), line, "    "), log)
        if not notice.marks:
            line = Text("nothing to write: it is about no place in the document", style="dim")
            console.write(console.item(Text(ARROW, COLOURS[Verb.KEEP]), line, "    "), log)
    for step in alone:
        if step.verb is not Verb.KEEP:
            console.write(_step_line(step, outcome.seen, apply, log), log)
    if outcome.error:
        console.write(console.item(Text("✗", "bold red"), Text(outcome.error, "red")), log)


def _step_line(
    step: Step, seen: dict[str | None, Units], apply: bool, log: Console, indent: str = "  "
) -> RenderableType:
    """One step behind its mark: `ARROW` in its kind's colour, or `✗` for a write not made."""
    said = describe(step, seen, log, done=apply and step.done)
    sign = Text(ARROW, COLOURS[step.verb])
    if apply and not step.done and step.verb is not Verb.SKIP:
        sign = Text("✗", "bold red")
        said = Text("not done: ", style="red").append_text(said)
    return console.item(sign, said, indent)


def tally(outcomes: Sequence[Outcome], apply: bool) -> Text:
    """The run in a line: how many of each thing it did, or would do, over every document."""
    settled = (Verb.KEEP, Verb.SKIP)
    steps = [step for outcome in outcomes for step in outcome.steps]
    counts = Counter(step.verb for step in steps if not apply or step.done or step.verb in settled)
    failed = sum(1 for outcome in outcomes if outcome.error)
    parts = []
    for verb in Verb:
        if counts[verb]:
            done = DONE[verb] if apply or verb in settled else f"to {verb}"
            parts.append(f"{counts[verb]} {done}")
    undone = sum(1 for step in steps if apply and not step.done and step.verb not in settled)
    if undone:
        parts.append(f"{undone} not done")
    if failed:
        parts.append(f"{failed} failed")
    line = Text(" · ".join(parts) if parts else "nothing to do", style="bold red" if failed else "")
    if not apply:
        line.append("; nothing written: `--apply` writes it", style="dim")
    return line
