"""`eta-publish suggest`, against a document held in memory (`fake_docs`), with no network.

Each warning is made by hand at a place in the document as the build reads it,
so what is tested is what becomes of it: where it is written, and what a second run does.
"""

import json
from collections.abc import Callable
from io import StringIO
from pathlib import Path
from typing import override

import pytest
from fake_docs import TAB, FakeDocs
from googleapiclient.errors import HttpError
from httplib2 import Response
from rich.console import Console
from test_linked_charts import (
    formatted_values,
    hidden_dimensions,
    linked_document,
    spreadsheet_charts,
    spreadsheet_export,
)
from typer.testing import CliRunner

from eta_publish import __main__ as cli
from eta_publish import console
from eta_publish import suggest as suggest_module
from eta_publish.check_names import Check
from eta_publish.docs_json import JsonObject
from eta_publish.nodes import (
    Document,
    Edit,
    HeadingLink,
    Link,
    Listed,
    Location,
    Mark,
    Notice,
    ParagraphStyle,
    Quoted,
    Replace,
    Shown,
    Underline,
    key_line,
)
from eta_publish.site import Publication
from eta_publish.suggest import (
    DocsApi,
    Outcome,
    Overlap,
    SuggestFailed,
    Thing,
    Verb,
    suggest,
    tally,
    warnings_of,
    write,
)

URL = f"https://docs.google.com/document/d/doc/edit?tab={TAB}"

BODY = "A headline\nThe line is 137 feet long, and the ETA says so.\nA last paragraph.\n"


def warned(*marks: Mark, check: Check = Check.UNIT_NOT_ABBREVIATED) -> Notice:
    return Notice(check, (f"{check} here",), marks)


def given(*notices: Notice) -> Callable[[JsonObject, Path | None], tuple[Document, list[str]]]:
    """Warnings as the build would find them, whatever the document says."""

    def warnings(document: JsonObject, records: Path | None) -> tuple[Document, list[str]]:
        doc = Document()
        doc.warnings = list(notices)
        return doc, []

    return warnings


def run(
    docs: FakeDocs, *notices: Notice, apply: bool = True, overlap: Overlap = Overlap.COMMENT
) -> Outcome:
    outcome = suggest(
        docs, Publication(url=URL), None, apply, warnings=given(*notices), overlap=overlap
    )
    assert not outcome.error, outcome.error
    return outcome


def verbs(outcome: Outcome) -> list[tuple[Verb, Thing, str]]:
    return [(step.verb, step.thing, step.key) for step in outcome.steps]


def test_inserted_header_labels_are_underlined_and_kept_on_rerun() -> None:
    docs = FakeDocs(BODY)
    where = docs.point("A headline\n")
    text = "Goals:\nAudience:\n"
    notice = warned(
        Mark(docs.at("A headline"), fix=(Replace(where, text, underlines=((0, 5), (7, 15))),)),
        check=Check.HEADER_FIELD_MISSING,
    )
    label = docs.at("The line")
    unmark = warned(Mark(label, fix=(Underline(label, False),)), check=Check.HEADER_FIELD_UNKNOWN)
    outcome = run(docs, notice, unmark)
    assert [(step.verb, step.thing) for step in outcome.steps] == [
        (Verb.CREATE, Thing.SUGGESTION),
        (Verb.CREATE, Thing.SUGGESTION),
    ]
    assert [
        unit.char
        for unit in docs.segments[None]
        if unit.inserted is not None
        and dict(unit.restyle.get(unit.inserted, ())).get("underline") is True
    ] == list("GoalsAudience")
    assert [
        unit.char
        for unit in docs.segments[None]
        if any(dict(style).get("underline") is False for style in unit.restyle.values())
    ] == list(":\n:\nThe line")
    again_changes_nothing(docs, notice, unmark)


def test_an_underline_suggestion_docs_takes_onto_the_newline_is_kept() -> None:
    docs = FakeDocs(BODY)
    where = docs.at("headline")
    notice = warned(
        Mark(where, fix=(Underline(where, underline=False),)), check=Check.LABEL_UNDERLINE_RUNS_ON
    )
    run(docs, notice)
    (sid,) = docs.open_suggestions()
    newline = docs.segments[None][where.end - docs.offset(None)]
    assert newline.char == "\n"
    newline.restyle[sid] = (("underline", False),)
    again_changes_nothing(docs, notice)


def test_a_suggestion_underlining_past_the_label_is_replaced() -> None:
    docs = FakeDocs(BODY)
    text = "Goals:\nVideo: a script\n"
    edit = Replace(
        docs.point("A headline\n"),
        text,
        links=((14, 22, "https://example.org/"),),
        underlines=((0, 5), (7, 12)),
    )
    notice = warned(Mark(docs.at("A headline"), fix=(edit,)), check=Check.HEADER_FIELD_MISSING)
    run(docs, notice)
    again_changes_nothing(docs, notice)
    (old,) = docs.open_suggestions()
    for unit in docs.segments[None]:
        if unit.inserted == old and unit.char == ":":
            unit.restyle[old] = (("underline", True),)

    outcome = run(docs, notice)
    assert sorted(step.verb for step in outcome.steps) == [Verb.CREATE, Verb.DELETE]
    again_changes_nothing(docs, notice)


def again_changes_nothing(
    docs: FakeDocs, *notices: Notice, overlap: Overlap = Overlap.COMMENT
) -> None:
    """The second run of the same warnings, which has to leave the document as it is."""
    sent = len(docs.batches)
    outcome = run(docs, *notices, overlap=overlap)
    assert {step.verb for step in outcome.steps} <= {Verb.KEEP}
    assert len(docs.batches) == sent


def fixed(docs: FakeDocs, *edits: Edit, subject: str = "137 feet") -> Mark:
    return Mark(edits[0].location, fix=edits, subject=subject)


# ---- comments ------------------------------------------------------------


def test_a_comment_says_the_warning_and_its_key_where_it_is_about() -> None:
    docs = FakeDocs(BODY)
    notice = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    outcome = run(docs, notice)
    assert verbs(outcome) == [(Verb.CREATE, Thing.COMMENT, "eta-with-article: the ETA")]
    (comment,) = docs.comments
    assert comment["headPost"]["content"] == (f"{notice}\n{key_line('eta-with-article: the ETA')}")
    assert docs.commented(comment["commentId"]) == "the ETA"
    again_changes_nothing(docs, notice)


def test_a_comment_on_one_of_several_links_speaks_of_that_link_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no count, and no line naming the link, which its key line already does.

    SAS West's comments each said `15 links show their URL as their text`,
    then the URL, then the key line with the URL again.
    """
    docs = FakeDocs("A headline\nSee https://a.example/x and https://b.example/y for more.\n")
    for url in ("https://a.example/x", "https://b.example/y"):
        docs.link(url, url)

    def downloaded(doc: Document) -> None:
        return None

    monkeypatch.setattr("eta_publish.suggest.check_pictures", downloaded)
    outcome = suggest(docs, Publication(url=URL), None, apply=True)
    assert not outcome.error, outcome.error

    said = {
        docs.commented(comment["commentId"]): comment["headPost"]["content"]
        for comment in docs.comments
        if "link-text-is-url" in comment["headPost"]["content"]
    }
    assert said == {
        url: "this link shows its URL as its text; give it words in the doc\n"
        f"{key_line(f'link-text-is-url: {url}')}"
        for url in ("https://a.example/x", "https://b.example/y")
    }
    # The build's own report still counts and lists them.
    (notice,) = [n for n in outcome.warnings if n.check is Check.LINK_TEXT_IS_URL]
    assert str(notice) == (
        "2 links show their URL as their text; give each words in the doc:\n"
        "- `https://a.example/x`\n- `https://b.example/y`"
    )


def test_a_comment_for_someone_mentions_them_and_is_assigned_to_them() -> None:
    """Docs reads `+address` as a mention, as in its editor, and both notify them."""
    docs = FakeDocs(BODY)
    notice = Notice(
        Check.CONTRIBUTOR_CREDITED_BY_ADDRESS,
        ("credited by address",),
        (Mark(docs.at("the ETA"), subject="ada@example.org"),),
        assignee="ada@example.org",
    )
    run(docs, notice)
    (comment,) = docs.comments
    key = key_line("contributor-credited-by-address: ada@example.org")
    assert comment["headPost"]["content"] == f"+ada@example.org credited by address\n{key}"
    assert comment["headPost"]["assigneeEmail"] == "ada@example.org"
    # Read back as it was sent, so a second run neither rewrites it nor notifies them again.
    again_changes_nothing(docs, notice)


def test_a_comment_in_a_footnote_is_anchored_in_it() -> None:
    docs = FakeDocs(BODY, {"kix.note": " A footnote with the ETA in it.\n"})
    notice = warned(Mark(docs.at("the ETA", "kix.note"), subject="x"), check=Check.ETA_WITH_ARTICLE)
    run(docs, notice)
    ((requests, _),) = docs.batches
    assert requests[0]["insertComment"]["range"]["segmentId"] == "kix.note"
    assert docs.commented(docs.comments[0]["commentId"]) == "the ETA"
    again_changes_nothing(docs, notice)


def test_a_comment_whose_warning_says_something_else_now_is_reworded() -> None:
    docs = FakeDocs(BODY)
    mark = Mark(docs.at("the ETA"), subject="the ETA")
    run(docs, warned(mark, check=Check.ETA_WITH_ARTICLE))
    reworded = Notice(Check.ETA_WITH_ARTICLE, ("say ETA, not the ETA",), (mark,))
    outcome = run(docs, reworded)
    assert verbs(outcome) == [(Verb.UPDATE, Thing.COMMENT, "eta-with-article: the ETA")]
    assert docs.comments[0]["headPost"]["content"].startswith("say ETA, not the ETA\n")
    again_changes_nothing(docs, reworded)


def test_a_comment_a_person_resolved_is_reopened_while_its_warning_is_there() -> None:
    docs = FakeDocs(BODY)
    notice = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    run(docs, notice)
    docs.person_resolves(docs.comments[0]["commentId"])
    outcome = run(docs, notice)
    assert verbs(outcome) == [(Verb.REOPEN, Thing.COMMENT, "eta-with-article: the ETA")]
    assert docs.comments[0]["status"] == "OPEN"
    again_changes_nothing(docs, notice)


def test_a_comment_whose_warning_is_gone_is_resolved_and_then_left() -> None:
    docs = FakeDocs(BODY)
    run(docs, warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE))
    outcome = run(docs)
    assert verbs(outcome) == [(Verb.RESOLVE, Thing.COMMENT, "eta-with-article: the ETA")]
    assert docs.comments[0]["status"] == "RESOLVED"
    again_changes_nothing(docs)


def test_a_comment_whose_text_is_gone_is_made_again_where_the_warning_now_is() -> None:
    docs = FakeDocs(BODY)
    run(docs, warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE))
    docs.person_edits("and the ETA says so", "and so says the ETA")
    notice = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    outcome = run(docs, notice)
    assert [step.verb for step in outcome.steps] == [Verb.DELETE, Verb.CREATE]
    (comment,) = docs.comments
    assert docs.commented(comment["commentId"]) == "the ETA"
    again_changes_nothing(docs, notice)


def anchored_at(docs: FakeDocs, comment: JsonObject) -> int:
    segment, first, _ = docs.anchors[comment["anchorId"]]
    return docs.segments[segment].index(first) + docs.offset(segment)


def test_comments_with_one_key_stay_on_their_places_and_a_new_place_gets_its_own() -> None:
    docs = FakeDocs("The ETA and the ETA.\nAnd the ETA.\n")
    first, second, third = (Mark(docs.at("ETA", nth=n), subject="ETA") for n in range(3))
    run(docs, warned(second, third, check=Check.ETA_WITH_ARTICLE))
    notice = warned(first, second, third, check=Check.ETA_WITH_ARTICLE)
    outcome = run(docs, notice)
    assert sorted(step.verb for step in outcome.steps) == [Verb.CREATE, Verb.KEEP, Verb.KEEP]
    assert sorted(anchored_at(docs, c) for c in docs.comments) == [
        mark.location.start for mark in (first, second, third)
    ]
    again_changes_nothing(docs, notice)


def test_fixing_one_of_two_places_resolves_the_comment_on_that_one() -> None:
    docs = FakeDocs("Say the ETA and the ETA.\n")
    first, second = (Mark(docs.at("ETA", nth=n), subject="ETA") for n in range(2))
    run(docs, warned(first, second, check=Check.ETA_WITH_ARTICLE))
    on_first, on_second = sorted(docs.comments, key=lambda c: anchored_at(docs, c))
    # A person fixes the first place, leaving its "ETA", which the comment is on.
    docs.person_edits("Say the ", "Say ")
    notice = warned(Mark(docs.at("ETA", nth=1), subject="ETA"), check=Check.ETA_WITH_ARTICLE)
    run(docs, notice)
    status = {c["commentId"]: c["status"] for c in docs.comments}
    assert status == {on_first["commentId"]: "RESOLVED", on_second["commentId"]: "OPEN"}
    again_changes_nothing(docs, notice)


def test_a_comment_on_the_end_of_a_paragraph_is_on_its_last_character() -> None:
    docs = FakeDocs(BODY)
    notice = warned(Mark(docs.point("A headline"), subject="x"), check=Check.ETA_WITH_ARTICLE)
    run(docs, notice)
    assert docs.commented(docs.comments[0]["commentId"]) == "e"
    again_changes_nothing(docs, notice)


def test_someone_elses_comment_is_left_alone() -> None:
    docs = FakeDocs(BODY)
    theirs = docs.person_comments(f"mine\n{key_line('eta-with-article: the ETA')}", on="the ETA")
    outcome = run(docs)
    assert outcome.steps == []
    assert [c["commentId"] for c in docs.comments] == [theirs]


# ---- suggestions -----------------------------------------------------------


def test_a_fix_is_suggested_as_a_replacement_and_kept_the_second_time() -> None:
    docs = FakeDocs(BODY)
    notice = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    outcome = run(docs, notice)
    assert verbs(outcome) == [(Verb.CREATE, Thing.SUGGESTION, "unit-not-abbreviated: 137 feet")]
    (sid,) = docs.open_suggestions()
    assert docs.suggested_by(sid) == ("ft", "feet")
    assert docs.inline_text() == BODY.replace("feet", "ftfeet")
    again_changes_nothing(docs, notice)


def test_a_fix_of_several_edits_is_suggested_whole_and_kept_whole() -> None:
    docs = FakeDocs(BODY)
    notice = warned(
        fixed(
            docs,
            Replace(docs.at(" feet"), " ft"),
            Replace(docs.point("The line"), " A"),
            Replace(docs.at(", and"), ""),
        )
    )
    run(docs, notice)
    assert sorted(docs.suggested_by(sid) for sid in docs.open_suggestions()) == [
        ("", ", and"),
        (" A", ""),
        (" ft", " feet"),
    ]
    again_changes_nothing(docs, notice)


def test_neighboring_lines_moved_together_are_kept() -> None:
    docs = FakeDocs("Short: s\nGoals: g\nAudience: a\nEnd\n")
    notice = warned(
        fixed(
            docs,
            Replace(docs.at("Goals: g\n"), ""),
            Replace(docs.at("Audience: a\n"), ""),
            Replace(docs.at("Short"), "Brief"),
        )
    )
    run(docs, notice)
    assert sorted(docs.suggested_by(sid) for sid in docs.open_suggestions()) == [
        ("", "Goals: g\nAudience: a\n"),
        ("Brief", "Short"),
    ]
    again_changes_nothing(docs, notice)


def test_an_image_source_becomes_a_source_line_with_its_url_linked() -> None:
    """`Image Source:` linked to its URL becomes `Source: <url>` with the URL linked,
    the link part of the insertion's own suggestion, as Docs makes it."""
    url = "https://a.example/b.jpg"
    docs = FakeDocs("A caption.\nImage Source:\nAfter it.\n")
    notice = warned(
        fixed(
            docs,
            Replace(docs.at("Image "), ""),
            Link(docs.at("Source"), ""),
            Replace(docs.point("Source:"), f" {url}", links=((1, 1 + len(url), url),)),
            subject=url,
        ),
        check=Check.IMAGE_SOURCE_LABEL,
    )
    outcome = run(docs, notice)
    assert verbs(outcome) == [(Verb.CREATE, Thing.SUGGESTION, f"image-source-label: {url}")]
    styles = [
        (
            style["range"]["startIndex"],
            style["range"]["endIndex"],
            style["fields"],
            style["textStyle"],
        )
        for requests, _ in docs.batches
        for request in requests
        if (style := request.get("updateTextStyle"))
    ]
    inserted = docs.point("Source:").end
    assert (inserted + 1, inserted + 1 + len(url), "link", {"link": {"url": url}}) in styles
    # Inserted, deleted, and unlinked: three suggestions, the link being the insertion's.
    assert len(docs.open_suggestions()) == 3
    again_changes_nothing(docs, notice)


def test_a_style_fix_is_suggested_and_kept() -> None:
    docs = FakeDocs(BODY)
    notices = (
        warned(fixed(docs, Underline(docs.at("137"), underline=True))),
        warned(
            fixed(docs, Link(docs.at("last"), "https://example.org/")), check=Check.URL_NOT_LINKED
        ),
        warned(
            Mark(
                docs.at("A headline\n"),
                fix=(ParagraphStyle(docs.at("A headline\n"), "NORMAL_TEXT"),),
            ),
            check=Check.IMAGE_STYLED_AS_HEADING,
        ),
        # A link taken off, as from a label it spilled onto.
        warned(fixed(docs, Link(docs.at("ETA"), "")), check=Check.LABEL_PARTLY_LINKED),
    )
    log = StringIO()
    write(run(docs, *notices, apply=False), False, Console(file=log, width=200))
    assert log.getvalue().endswith(
        "  ! label-partly-linked here\n    → suggest taking the link off `ETA`\n"
    )
    outcome = run(docs, *notices)
    assert [step.verb for step in outcome.steps] == [Verb.CREATE] * 4
    assert len(docs.open_suggestions()) == 4
    links = [
        (style["fields"], style["textStyle"])
        for requests, _ in docs.batches
        for request in requests
        if (style := request.get("updateTextStyle")) and "link" in style["fields"].split(",")
    ]
    assert links == [
        ("link", {"link": {"url": "https://example.org/"}}),
        ("link,underline", {"underline": True}),
    ]
    again_changes_nothing(docs, *notices)


def test_a_section_in_italics_is_suggested_as_one_link_to_its_heading_and_kept() -> None:
    docs = FakeDocs(BODY)
    notice = warned(
        fixed(docs, HeadingLink(docs.at("last"), "h.last")), check=Check.SECTION_NAMED_IN_ITALICS
    )
    log = StringIO()
    write(run(docs, notice, apply=False), False, Console(file=log, width=200))
    assert "→ suggest linking `last` to its heading and taking the italics off\n" in log.getvalue()
    run(docs, notice)
    assert len(docs.open_suggestions()) == 1
    ((request,), suggested) = docs.batches[-1]
    assert suggested
    assert request["updateTextStyle"]["textStyle"] == {
        "link": {"heading": {"id": "h.last", "tabId": TAB}},
        "italic": False,
    }
    assert request["updateTextStyle"]["fields"] == "link,italic"
    again_changes_nothing(docs, notice)
    # The heading was deleted and written again, so its id is another one.
    moved = warned(
        fixed(docs, HeadingLink(docs.at("last"), "h.new")), check=Check.SECTION_NAMED_IN_ITALICS
    )
    assert sorted(step.verb for step in run(docs, moved).steps) == [Verb.CREATE, Verb.DELETE]
    again_changes_nothing(docs, moved)


def test_an_old_label_unlink_suggestion_is_replaced_with_an_underlined_unlink() -> None:
    docs = FakeDocs(BODY)
    where = docs.at("ETA")
    notice = warned(fixed(docs, Link(where, "")), check=Check.LABEL_PARTLY_LINKED)
    run(docs, notice)
    (old,) = docs.open_suggestions()
    for unit in docs.segments[None][where.start - 1 : where.end - 1]:
        unit.restyle[old] = (("link", ""),)

    outcome = run(docs, notice)
    assert sorted(step.verb for step in outcome.steps) == [Verb.CREATE, Verb.DELETE]
    (new,) = docs.open_suggestions()
    assert new != old
    again_changes_nothing(docs, notice)


def test_a_suggestion_whose_fix_changed_is_deleted_and_made_again() -> None:
    docs = FakeDocs(BODY)
    run(docs, warned(fixed(docs, Replace(docs.at("feet"), "ft"))))
    notice = warned(fixed(docs, Replace(docs.at("feet"), " ft")))
    outcome = run(docs, notice)
    assert sorted(step.verb for step in outcome.steps) == [Verb.CREATE, Verb.DELETE]
    (sid,) = docs.open_suggestions()
    assert docs.suggested_by(sid) == (" ft", "feet")
    again_changes_nothing(docs, notice)


def test_a_suggestion_no_warning_asks_for_is_deleted() -> None:
    docs = FakeDocs(BODY)
    run(docs, warned(fixed(docs, Replace(docs.at("feet"), "ft"))))
    outcome = run(docs)
    assert [step.verb for step in outcome.steps] == [Verb.DELETE]
    assert docs.open_suggestions() == []
    assert docs.inline_text() == BODY
    again_changes_nothing(docs)


def test_a_suggestion_a_person_rejected_is_suggested_again() -> None:
    docs = FakeDocs(BODY)
    notice = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    run(docs, notice)
    (rejected,) = docs.open_suggestions()
    docs.person_rejects(rejected)
    outcome = run(docs, notice)
    assert verbs(outcome) == [(Verb.CREATE, Thing.SUGGESTION, "unit-not-abbreviated: 137 feet")]
    (sid,) = docs.open_suggestions()
    assert sid != rejected
    assert docs.suggested_by(sid) == ("ft", "feet")
    again_changes_nothing(docs, notice)


def test_someone_elses_suggestion_is_left_alone() -> None:
    docs = FakeDocs(BODY)
    theirs = docs.person_inserts("very ", after="The line is ")
    run(docs)
    assert docs.open_suggestions() == [theirs]


def test_overlapping_fixes_are_not_both_written_in_one_run() -> None:
    docs = FakeDocs(BODY)
    outcome = run(
        docs,
        warned(fixed(docs, Replace(docs.at("feet"), "ft"))),
        warned(fixed(docs, Replace(docs.at("137 feet"), "137 ft"), subject="x")),
    )
    assert sorted((step.verb, step.why) for step in outcome.steps) == [
        (Verb.CREATE, ""),
        (Verb.SKIP, "it overlaps another fix made in this run"),
    ]
    (sid,) = docs.open_suggestions()
    assert docs.suggested_by(sid) == ("137 ft", "137 feet")


def test_a_deletion_and_an_insertion_at_its_start_from_two_marks_are_kept() -> None:
    docs = FakeDocs(BODY)
    notices = (
        warned(fixed(docs, Replace(docs.at("137 "), ""))),
        warned(fixed(docs, Replace(docs.point("is "), "about "), subject="y")),
    )
    run(docs, *notices)
    # Sent together, the two are one replacement, as Docs makes them.
    (sid,) = docs.open_suggestions()
    assert docs.suggested_by(sid) == ("about ", "137 ")
    again_changes_nothing(docs, *notices)


@pytest.mark.parametrize("underline", [False, True], ids=["replacement", "underline"])
def test_our_suggestion_with_someone_elses_insertion_inside_it_is_kept(underline: bool) -> None:
    docs = FakeDocs(BODY)
    where = docs.at("137 feet")
    edit = Underline(where, underline=True) if underline else Replace(where, "137 ft")
    notice = warned(fixed(docs, edit))
    run(docs, notice)
    docs.person_inserts("X", after="137 f")
    again_changes_nothing(docs, notice)


# ---- where, with other people's suggestions in the text -----------------------


def test_what_someone_suggested_before_a_warning_moves_where_it_is_written() -> None:
    docs = FakeDocs(BODY)
    docs.person_inserts("XYZ ", after="A head")
    docs.person_deletes("A last")
    notices = (
        warned(fixed(docs, Replace(docs.at("feet"), "ft"))),
        warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE),
    )
    run(docs, *notices)
    ours = [sid for sid in docs.open_suggestions() if "ours" in sid]
    assert [docs.suggested_by(sid) for sid in ours] == [("ft", "feet")]
    assert docs.commented(docs.comments[0]["commentId"]) == "the ETA"
    again_changes_nothing(docs, *notices)


def test_a_fix_overlapping_someone_elses_suggestion_is_skipped_and_said_why() -> None:
    docs = FakeDocs(BODY)
    docs.person_deletes("137 feet")
    outcome = run(docs, warned(fixed(docs, Replace(docs.at("feet"), "ft"))), overlap=Overlap.SKIP)
    ((verb, why),) = [(step.verb, step.why) for step in outcome.steps]
    assert verb is Verb.SKIP
    assert "overlaps a suggestion" in why
    assert docs.batches == []


def test_an_insertion_against_someone_elses_insertion_is_skipped() -> None:
    docs = FakeDocs(BODY)
    docs.person_inserts("very ", after="The line is ")
    notice = warned(fixed(docs, Replace(docs.point("The line is "), "now ")))
    outcome = run(docs, notice, overlap=Overlap.SKIP)
    assert [step.verb for step in outcome.steps] == [Verb.SKIP]


def test_a_fix_overlapping_someone_elses_suggestion_is_a_comment_with_the_fix_by_default() -> None:
    docs = FakeDocs(BODY)
    theirs = docs.person_deletes("137 feet")
    notice = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    outcome = run(docs, notice)
    assert verbs(outcome) == [(Verb.CREATE, Thing.COMMENT, notice.key(notice.marks[0]))]
    assert outcome.steps[0].why == "its fix would overlap someone else's suggestion"
    (comment,) = docs.comments
    assert comment["headPost"]["content"].splitlines()[1:] == [
        "Not suggested, since it would overlap someone else's suggestion: “feet” to “ft”.",
        key_line(notice.key(notice.marks[0])),
    ]
    assert docs.commented(comment["commentId"]) == "feet"
    assert docs.open_suggestions() == [theirs]
    again_changes_nothing(docs, notice)

    # Once theirs is gone, the fix is suggested, and the comment resolved as that.
    docs.person_rejects(theirs)
    outcome = run(docs, notice)
    assert sorted((step.verb, step.thing, step.why) for step in outcome.steps) == [
        (Verb.CREATE, Thing.SUGGESTION, ""),
        (Verb.RESOLVE, Thing.COMMENT, "suggested as a fix now"),
    ]
    (ours,) = docs.open_suggestions()
    assert docs.suggested_by(ours) == ("ft", "feet")
    again_changes_nothing(docs, notice)


@pytest.mark.parametrize("insertion", [False, True], ids=["over a deletion", "at an insertion"])
def test_a_fix_overlapping_someone_elses_suggestion_is_suggested_anyway_if_asked(
    insertion: bool,
) -> None:
    docs = FakeDocs(BODY)
    if insertion:
        theirs = docs.person_inserts("very ", after="The line is ")
        notice = warned(fixed(docs, Replace(docs.point("The line is "), "now ")))
    else:
        theirs = docs.person_deletes("137 feet")
        notice = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    outcome = run(docs, notice, overlap=Overlap.SUGGEST)
    assert [(step.verb, step.why) for step in outcome.steps] == [
        (Verb.CREATE, "over someone else's open suggestion")
    ]
    (ours,) = [sid for sid in docs.open_suggestions() if sid != theirs]
    assert docs.suggested_by(ours) == (("now ", "") if insertion else ("ft", "feet"))
    assert theirs in docs.open_suggestions()
    again_changes_nothing(docs, notice, overlap=Overlap.SUGGEST)


def test_a_fix_is_never_suggested_over_one_of_ours() -> None:
    docs = FakeDocs(BODY)
    first = warned(fixed(docs, Replace(docs.at("137 feet"), "137 ft")))
    run(docs, first)
    second = warned(fixed(docs, Replace(docs.at("feet"), "foot"), subject="x"))
    for overlap in Overlap:
        outcome = run(docs, first, second, apply=False, overlap=overlap)
        assert sorted((step.verb, step.thing) for step in outcome.steps) == [
            (Verb.KEEP, Thing.SUGGESTION),
            (Verb.SKIP, Thing.SUGGESTION),
        ]


def test_text_that_changed_before_the_write_is_skipped() -> None:
    docs = FakeDocs(BODY)
    run(docs, warned(Mark(docs.at("A last"), subject="x"), check=Check.ETA_WITH_ARTICLE))
    # The first batch resolves that comment; someone edits the text before the next is sent.
    docs.before_batch = lambda d: d.person_edits("137", "140")
    outcome = run(docs, warned(fixed(docs, Replace(docs.at("feet"), "ft"))))
    skipped = [step for step in outcome.steps if step.verb is Verb.SKIP]
    assert [step.why for step in skipped] == [
        "the text there has changed since the warnings were read"
    ]
    assert docs.open_suggestions() == []


def test_a_write_the_document_moved_on_from_is_placed_again() -> None:
    docs = FakeDocs(BODY)
    notice = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    # Something else is suggested between the read the comment is placed in and its write.
    docs.before_batch = lambda d: d.person_inserts("XYZ ", after="A head")
    run(docs, notice)
    assert docs.commented(docs.comments[0]["commentId"]) == "the ETA"


# ---- the run -------------------------------------------------------------------


def test_without_apply_nothing_is_written_and_everything_is_said() -> None:
    docs = FakeDocs(BODY)
    notice = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    outcome = run(docs, notice, apply=False)
    assert verbs(outcome) == [(Verb.CREATE, Thing.SUGGESTION, "unit-not-abbreviated: 137 feet")]
    assert docs.batches == []
    assert docs.suggestions == {}


def test_the_command_writes_nothing_without_apply(monkeypatch: pytest.MonkeyPatch) -> None:
    docs = FakeDocs(BODY)
    notice = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    monkeypatch.setattr(cli, "DocsApi", lambda: docs)

    def warnings(document: JsonObject, records: Path | None) -> tuple[Document, list[str]]:
        doc = Document()
        doc.warnings = [notice]
        return doc, []

    monkeypatch.setattr(suggest_module, "warnings_of", warnings)
    result = CliRunner().invoke(cli.app, ["suggest", URL])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[1:3] == [
        "  ! unit-not-abbreviated here",
        "    → suggest changing `feet` to `ft`",
    ]
    assert "`--apply` writes it" in result.output
    assert docs.batches == []
    result = CliRunner().invoke(cli.app, ["suggest", URL, "--apply"])
    assert result.exit_code == 0, result.output
    assert "    → suggested changing `feet` to `ft`\n" in result.output
    assert len(docs.open_suggestions()) == 1


def test_a_viewer_is_told_so_without_apply_and_with_what_would_be_done() -> None:
    docs = FakeDocs(BODY)
    docs.viewer_only = True
    notice = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    outcome = run(docs, notice, apply=False)
    assert verbs(outcome) == [(Verb.CREATE, Thing.COMMENT, "eta-with-article: the ETA")]
    unread, said = outcome.notes
    assert unread == (
        "a viewer cannot read the open suggestions and comments, "
        "so this is planned as if there were none"
    )
    assert "can only view this document" in said
    assert "`--apply` could not write it" in said
    assert "`eta-publish-ci@eta-publish.iam.gserviceaccount.com` as a Commenter" in said
    assert docs.batches == []


def test_a_viewer_plans_as_if_nothing_were_open_in_the_document() -> None:
    docs = FakeDocs(BODY)
    commented = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    run(docs, commented)
    docs.person_deletes("137 feet")
    # Shared for viewing only after it commented, as a document can be.
    docs.viewer_only = True
    batches = len(docs.batches)
    fix = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    outcome = run(docs, commented, fix, apply=False)
    # Its own comment is not seen to be there already,
    # nor someone else's suggestion to be in the way of the fix.
    assert verbs(outcome) == [
        (Verb.CREATE, Thing.COMMENT, "eta-with-article: the ETA"),
        (Verb.CREATE, Thing.SUGGESTION, fix.key(fix.marks[0])),
    ]
    assert "as if there were none" in outcome.notes[0]
    assert len(docs.batches) == batches


def test_a_viewer_fails_with_apply_and_nothing_is_written() -> None:
    docs = FakeDocs(BODY)
    docs.viewer_only = True
    notice = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    outcome = suggest(docs, Publication(url=URL), None, True, warnings=given(notice))
    assert "can only view this document" in outcome.error
    assert "as a Commenter" in outcome.error
    assert verbs(outcome) == [(Verb.CREATE, Thing.COMMENT, "eta-with-article: the ETA")]
    assert not any(step.done for step in outcome.steps)
    assert docs.batches == []


def test_a_commenter_is_not_told_it_can_only_view() -> None:
    docs = FakeDocs(BODY)
    outcome = run(
        docs,
        warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE),
        apply=False,
    )
    assert outcome.notes == []


def test_the_command_fails_a_viewer_document_with_apply_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    docs = FakeDocs(BODY)
    docs.viewer_only = True
    notice = warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE)
    monkeypatch.setattr(cli, "DocsApi", lambda: docs)
    monkeypatch.setattr(suggest_module, "warnings_of", given(notice))
    result = CliRunner().invoke(cli.app, ["suggest", URL])
    assert result.exit_code == 0, result.output
    assert "  ! eta-with-article here\n    → comment on `the ETA`\n" in result.output
    assert "could not write it" in result.output
    result = CliRunner().invoke(cli.app, ["suggest", URL, "--apply"])
    assert result.exit_code == 1
    assert "  ! eta-with-article here\n    ✗ not done: comment on `the ETA`\n" in result.output
    assert "as a Commenter" in result.output
    assert docs.batches == []


def test_what_access_the_service_account_has_comes_from_drive_capabilities() -> None:
    class Request:
        def __init__(self, answer: JsonObject) -> None:
            self.answer = answer

        def execute(self) -> JsonObject:
            return self.answer

    class Files:
        def __init__(self, answer: JsonObject) -> None:
            self.answer = answer
            self.asked: JsonObject = {}

        def get(self, **asked: object) -> Request:
            self.asked = asked
            return Request(self.answer)

    def api(capabilities: JsonObject) -> tuple[DocsApi, Files]:
        files = Files({"capabilities": capabilities})
        api = DocsApi.__new__(DocsApi)
        api.files = files
        return api, files

    viewer, files = api({"canComment": False, "canEdit": False})
    assert not viewer.can_comment("doc")
    assert files.asked == {
        "fileId": "doc",
        "fields": "capabilities(canComment,canEdit)",
        "supportsAllDrives": True,
    }
    assert api({"canComment": True, "canEdit": False})[0].can_comment("doc")
    assert api({"canComment": False, "canEdit": True})[0].can_comment("doc")


def test_a_failed_capabilities_call_is_said_not_guessed_at() -> None:
    class Failing:
        def get(self, **asked: object) -> Failing:
            return self

        def execute(self) -> JsonObject:
            raise HttpError(Response({"status": "404"}), b"", uri="x")

    api = DocsApi.__new__(DocsApi)
    api.files = Failing()
    with pytest.raises(SuggestFailed, match="could not tell what access it has: not found"):
        api.can_comment("doc")


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("-foot", "“-foot”"),
        (" ft", "“ ft”"),
        ("a  b ", "“a  b ”"),
        ("   ", "“···”"),
        ("a\nb", "“a↵b”"),
        ("\0", "“\ufffc”"),
        ("a\0 b", "“a\ufffc b”"),
    ],
)
def test_quoted_text_shows_its_spaces(text: str, said: str) -> None:
    assert suggest_module._quoted(text) == said


def test_a_comment_on_spaces_says_them() -> None:
    docs = FakeDocs("Sixty -foot rails.\nTwo   spaces and  more.\n")
    notices = (
        warned(Mark(docs.at("   "), subject="x"), check=Check.ETA_WITH_ARTICLE),
        warned(Mark(docs.at("-foot rails"), subject="y"), check=Check.UNIT_NOT_ABBREVIATED),
    )
    outcome = run(docs, *notices, apply=False)
    log = StringIO()
    write(outcome, False, Console(file=log, width=200))
    assert "on `···`" in log.getvalue()
    assert "on `-foot rails`" in log.getvalue()


def test_a_comment_on_an_image_says_the_image_and_not_its_name() -> None:
    docs = FakeDocs("A chart: \0 and \0 more.\n")
    notices = (
        warned(Mark(docs.at("\0"), subject="img-159b2c77"), check=Check.CHART_WITHOUT_SVG),
        warned(Mark(docs.at("\0 more"), subject="img-0"), check=Check.ETA_WITH_ARTICLE),
    )
    outcome = run(docs, *notices, apply=False)
    log = StringIO()
    write(outcome, False, Console(file=log, width=200))
    said = log.getvalue()
    assert "  ! chart-without-svg here\n    → comment on the image\n" in said
    assert "comment on `[image] more`" in said
    assert "img-" not in said
    assert "\ufffc" not in said


def test_a_suggestion_to_add_a_space_and_one_to_delete_spaces_say_them() -> None:
    docs = FakeDocs("Sixty -foot rails.\nTwo   spaces.\n")
    notices = (
        warned(fixed(docs, Replace(docs.at("-foot"), " ft"), subject="-foot")),
        warned(
            fixed(docs, Replace(docs.at("   "), ""), subject="   "), check=Check.ETA_WITH_ARTICLE
        ),
    )
    outcome = run(docs, *notices, apply=False)
    log = StringIO()
    write(outcome, False, Console(file=log, width=200))
    assert "`-foot` to ` ft`" in log.getvalue()
    assert "suggest deleting `···`" in log.getvalue()


@pytest.mark.parametrize(
    ("options", "said"),
    [
        ([], "→ comment on `feet`"),
        (["--overlap", "suggest"], "→ suggest changing"),
        (["--overlap", "skip"], "→ skip suggesting"),
    ],
)
def test_the_command_does_with_an_overlapping_fix_what_it_is_told(
    monkeypatch: pytest.MonkeyPatch, options: list[str], said: str
) -> None:
    docs = FakeDocs(BODY)
    docs.person_deletes("137 feet")
    notice = warned(fixed(docs, Replace(docs.at("feet"), "ft")))
    monkeypatch.setattr(cli, "DocsApi", lambda: docs)
    monkeypatch.setattr(suggest_module, "warnings_of", given(notice))
    result = CliRunner().invoke(cli.app, ["suggest", URL, *options])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[1] == f"  ! {notice}"
    assert lines[2].startswith(f"    {said}")


def test_each_warning_is_written_as_a_build_writes_it_with_what_is_done_under_it() -> None:
    docs = FakeDocs(BODY)
    notice = Notice(
        Check.ETA_WITH_ARTICLE,
        (
            "Two places say ",
            Shown("the ETA"),
            ":",
            Quoted("A ", Shown("quoted"), " part"),
            Listed(("the ETA",), ("A last",)),
        ),
        (
            Mark(docs.at("the ETA"), text=("the ETA",), subject="the ETA"),
            Mark(docs.at("A last"), text=("A last",), subject="last"),
        ),
    )
    built = StringIO()
    building = Console(file=built, width=200)
    console.write(console.notice(notice, building), building)
    run(docs, notice)
    log = StringIO()
    write(run(docs, notice, apply=False), False, Console(file=log, width=200))
    assert log.getvalue() == (
        f"{URL} · 1 warning\n{built.getvalue()}    → already commented in 2 places, unchanged\n"
    )


class FailingSuggestions(FakeDocs):
    @override
    def batch(
        self, doc_id: str, requests: list[JsonObject], suggest: bool, revision: str | None
    ) -> JsonObject:
        if suggest:
            raise SuggestFailed("the API returned 400: invalid range")
        return super().batch(doc_id, requests, suggest, revision)


def test_what_a_failed_batch_was_to_make_is_said_to_be_not_done() -> None:
    docs = FailingSuggestions(BODY)
    run(docs, warned(Mark(docs.at("the ETA"), subject="the ETA"), check=Check.ETA_WITH_ARTICLE))
    notices = (
        warned(Mark(docs.at("A last"), subject="last"), check=Check.ETA_WITH_ARTICLE),
        warned(fixed(docs, Replace(docs.at("feet"), "ft"))),
    )
    outcome = suggest(docs, Publication(url=URL), None, True, warnings=given(*notices))
    assert outcome.error == "the API returned 400: invalid range"
    log = StringIO()
    write(outcome, True, Console(file=log, width=200))
    lines = log.getvalue().splitlines()
    # The comments went out before the failure; the suggestion did not.
    assert lines[1:] == [
        "  ! eta-with-article here",
        "    → commented on `A last`",
        "  ! unit-not-abbreviated here",
        "    ✗ not done: suggest changing `feet` to `ft`",
        "  → eta-with-article: resolved the comment on `the ETA`: no longer warned",
        "  ✗ the API returned 400: invalid range",
    ]
    assert str(tally([outcome], True)) == "1 created · 1 resolved · 1 not done · 1 failed"


def test_comments_the_api_says_it_did_not_save_fail_the_batch() -> None:
    class Request:
        def execute(self) -> JsonObject:
            return {"commentUpdateState": "ALL_FAILED_UNKNOWN_REASON"}

    class Documents:
        def batchUpdate(self, documentId: str, body: JsonObject) -> Request:
            return Request()

    api = DocsApi.__new__(DocsApi)
    api.documents = Documents()
    with pytest.raises(SuggestFailed, match="ALL_FAILED_UNKNOWN_REASON"):
        api.batch("doc", [{"insertComment": {}}], suggest=False, revision=None)


def test_a_fix_skipped_in_one_read_is_placed_again_after_the_document_moves_on() -> None:
    docs = FakeDocs(BODY)
    # A comment for the first batch to resolve, so something happens before the suggestions.
    run(docs, warned(Mark(docs.at("A last"), subject="last"), check=Check.ETA_WITH_ARTICLE))
    notices = (
        warned(fixed(docs, Replace(docs.point("The line is "), "now "))),
        warned(fixed(docs, Replace(docs.at("feet"), "ft")), check=Check.ETA_WITH_ARTICLE),
    )

    def suggested_beside(d: FakeDocs) -> None:
        # Someone suggests text right where the insertion goes, so it is skipped in that read,
        # and withdraws it as the other fix is sent, which moves the document on.
        theirs = d.person_inserts("very ", after="The line is ")
        d.before_batch = lambda again: again.person_rejects(theirs)

    docs.before_batch = suggested_beside
    outcome = run(docs, *notices)
    assert [(step.verb, step.done) for step in outcome.steps if step.thing is Thing.SUGGESTION] == [
        (Verb.CREATE, True),
        (Verb.CREATE, True),
    ]
    assert sorted(docs.suggested_by(sid) for sid in docs.open_suggestions()) == [
        ("ft", "feet"),
        ("now ", ""),
    ]


def _list(path: Path, *names: str) -> Path:
    path.write_text(
        "".join(
            f'[[report]]\nname = "{name}"\ntab = "Tab"\n'
            f'url = "https://docs.google.com/document/d/{name}/edit?tab=t.0"\npublished = "draft"\n'
            for name in names
        )
    )
    return path


def test_one_document_is_chosen_by_its_name_in_either_list_or_by_its_url(tmp_path: Path) -> None:
    public = _list(tmp_path / "publications.toml", "One", "Two")
    drafts = _list(tmp_path / "drafts.toml", "Three")
    lists = [public, drafts]
    assert [p.name for p in cli.suggested_publications(None, lists)] == ["One", "Two", "Three"]
    assert [p.name for p in cli.suggested_publications("three", lists)] == ["Three"]
    assert cli.suggested_publications(URL, lists) == [Publication(url=URL)]


def test_the_command_alone_is_its_help_naming_the_publications(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    public = _list(tmp_path / "publications.toml", "One", "Two")
    drafts = _list(tmp_path / "drafts.toml", "Three")
    monkeypatch.setattr(cli, "default_lists", lambda: [public, drafts])

    def no_api() -> FakeDocs:
        raise AssertionError("nothing is to be run")

    monkeypatch.setattr(cli, "DocsApi", no_api)
    result = CliRunner().invoke(cli.app, ["suggest"])
    assert "Usage:" in result.output
    names = {line.split("│")[1].split()[0] for line in result.output.splitlines() if "│" in line}
    assert {"all", "One", "Two", "Three"} <= names


def test_all_is_every_listed_publication(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    lists = [_list(tmp_path / "publications.toml", "One", "Two")]
    chosen: list[list[str | None]] = []
    choose = cli.suggested_publications

    def suggested(doc: str | None, read: list[Path]) -> list[Publication]:
        chosen.append([publication.name for publication in choose(doc, read)])
        return []

    monkeypatch.setattr(cli, "default_lists", lambda: lists)
    monkeypatch.setattr(cli, "suggested_publications", suggested)
    result = CliRunner().invoke(cli.app, ["suggest", "all"])
    assert result.exit_code == 0, result.output
    assert chosen == [["One", "Two"]]


def test_the_shell_completes_all_and_the_listed_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    public = _list(tmp_path / "publications.toml", "One", "Two")
    drafts = _list(tmp_path / "drafts.toml", "Three")
    monkeypatch.setattr(cli, "default_lists", lambda: [public, drafts])
    assert [name for name, _ in cli.complete_doc("")] == ["all", "One", "Two", "Three"]
    assert cli.complete_doc("t") == [("Two", str(public)), ("Three", str(drafts))]


def test_a_listed_document_that_is_not_the_one_named_is_not_written_to() -> None:
    docs = FakeDocs(BODY)
    publication = Publication(url=URL, name="Another", tab="Tab")
    outcome = suggest(
        docs,
        publication,
        None,
        apply=True,
        warnings=lambda d, r: (Document(file_title="Doc", tab_title="Tab"), []),
    )
    assert "calls this `Another`" in outcome.error
    assert docs.batches == []


def test_pictures_that_cannot_be_downloaded_are_said_and_the_rest_is_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing(doc: Document) -> None:
        raise OSError("no network")

    monkeypatch.setattr(suggest_module, "check_pictures", failing)
    saved = Path(__file__).parent.parent / "site/unpublished/reports/monthly-passes"
    doc, said = warnings_of(json.loads((saved / "doc.json").read_text()), saved)
    assert said == [
        "could not download the pictures to check them (no network); written into all the same"
    ]
    assert any(notice.marks for notice in doc.warnings)


def test_the_build_s_own_checks_give_the_marks(monkeypatch: pytest.MonkeyPatch) -> None:
    def undownloaded(doc: Document) -> None:
        pass

    monkeypatch.setattr(suggest_module, "check_pictures", undownloaded)
    saved = Path(__file__).parent.parent / "site/unpublished/reports/monthly-passes"
    doc, said = warnings_of(json.loads((saved / "doc.json").read_text()), saved)
    assert said == []
    assert any(notice.marks for notice in doc.warnings)
    assert all(
        isinstance(mark.location, Location) for notice in doc.warnings for mark in notice.marks
    )


class LinkedChartsDocs(FakeDocs):
    """A document that links charts from Sheets, read as the build reads it."""

    def __init__(self, document: JsonObject) -> None:
        super().__init__("")
        self.document: JsonObject = {
            "documentId": "doc",
            "tabs": [{"tabProperties": {"tabId": TAB, "title": "Tab"}, "documentTab": document}],
        }

    @override
    def get(self, doc_id: str, inline: bool) -> JsonObject:
        return self.document


@pytest.mark.usefixtures("empty_build_cache")
def test_charts_linked_from_sheets_are_read_and_not_warned_unsaved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The build reads each linked chart from Sheets, so `suggest` must too.

    Else every one of them was warned of as unsaved,
    whatever the last build had drawn of it.
    """
    docs = LinkedChartsDocs(linked_document())
    docs.viewer_only = True

    def downloaded(doc: Document) -> None:
        return None

    monkeypatch.setattr("eta_publish.suggest.check_pictures", downloaded)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_charts", spreadsheet_charts)
    monkeypatch.setattr("eta_publish.fetch.formatted_values", formatted_values)
    monkeypatch.setattr("eta_publish.fetch.hidden_dimensions", hidden_dimensions)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_export", spreadsheet_export)

    outcome = suggest(docs, Publication(url=URL), None, apply=False)

    assert not outcome.error, outcome.error
    checks = {notice.check for notice in outcome.warnings}
    assert Check.LINKED_CHART_UNSAVED not in checks
    # Read, and so spoken of for what Sheets says: this one's spreadsheet has no such chart.
    said = [str(notice) for notice in outcome.warnings]
    assert any("the chart `gone` could not be read from Sheets" in text for text in said)
