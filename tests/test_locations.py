"""Where in the document each thing the parser reads sits, as Docs counts.

Docs counts in UTF-16 code units and Python in code points,
so every test here with an emoji in it is one the two would disagree on.
"""

import pytest
from paths import HOST

from eta_publish.check_names import Check
from eta_publish.checks import check
from eta_publish.docs_json import JsonObject
from eta_publish.embeds import check_embeds
from eta_publish.emit.html import HtmlEmitter
from eta_publish.nodes import (
    Card,
    Category,
    Document,
    Figure,
    FootnoteRef,
    Heading,
    HeadingLink,
    Inline,
    Link,
    List,
    Listed,
    Location,
    Mark,
    Notice,
    Paragraph,
    ParagraphStyle,
    Replace,
    Shown,
    Table,
    Text,
    Underline,
    key_line,
    locate,
    plain_text,
    sliced,
    span,
    utf16_length,
)
from eta_publish.parse import REQUIRED_FIELDS, after_label, labelled, parse

TAB = "t.0"


def test_a_character_past_the_basic_plane_is_two_units() -> None:
    assert utf16_length("abc") == 3
    assert utf16_length("é") == 1
    assert utf16_length("🚇") == 2
    assert utf16_length("a🚇b🚉") == 6
    assert utf16_length("") == 0


def test_a_part_of_a_run_counts_the_units_before_it() -> None:
    run = Location(TAB, None, 10, 10 + utf16_length("a🚇 TODO"))
    assert run.part("a🚇 TODO", 3, 7) == Location(TAB, None, 14, 18)
    assert run.part("a🚇 TODO", 1, 2) == Location(TAB, None, 11, 13)


def test_an_empty_part_is_a_point() -> None:
    run = Location(TAB, "kix.fn", 0, 5)
    point = run.part("hello", 2, 2)
    assert point == Location(TAB, "kix.fn", 2, 2)
    assert point.empty
    assert not run.empty


def test_any_part_of_a_chip_is_the_whole_chip() -> None:
    """A person chip is one unit of the document, however long the name it shows."""
    chip = Location(TAB, None, 40, 41)
    assert chip.part("Alon Levy", 0, 4) == chip


def test_through_runs_from_one_start_to_another_end() -> None:
    first = Location(TAB, None, 3, 8)
    last = Location(TAB, None, 12, 20)
    assert first.through(last) == Location(TAB, None, 3, 20)


# ---- the parsed tree -----------------------------------------------


def _run(text: str, start: int, **style: object) -> JsonObject:
    return {
        "startIndex": start,
        "endIndex": start + utf16_length(text),
        "textRun": {"content": text, "textStyle": dict(style)},
    }


def _para(
    start: int, *runs: str | tuple[str, JsonObject], style: str = "NORMAL_TEXT"
) -> JsonObject:
    """A paragraph of runs, with the indices Docs would give them, from `start`.

    Each a string of plain text, or the text and its style."""
    elements: list[JsonObject] = []
    at = start
    for run in runs:
        plain: JsonObject = {}
        text, styled = (run, plain) if isinstance(run, str) else run
        elements.append(_run(text, at, **styled))
        at += utf16_length(text)
    return {
        "startIndex": start,
        "endIndex": at,
        "paragraph": {"paragraphStyle": {"namedStyleType": style}, "elements": elements},
    }


def _end(item: JsonObject) -> int:
    return int(item["endIndex"])


def _doc(*content: JsonObject, footnotes: JsonObject | None = None) -> JsonObject:
    return {
        "tabId": TAB,
        "title": "Test",
        "body": {"content": [{"endIndex": 1, "sectionBreak": {}}, *content]},
        "footnotes": footnotes or {},
    }


def _texts(content: list[Inline]) -> list[Text]:
    return [node for node in content if isinstance(node, Text)]


def test_a_run_after_an_emoji_starts_where_docs_says() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    body = _para(_end(title), "Trains 🚇 ", ("and TODO\n", {"bold": True}))
    doc = parse(_doc(title, body))
    assert doc.tab_id == TAB
    paragraph = doc.blocks[0]
    assert isinstance(paragraph, Paragraph)
    assert paragraph.location == Location(TAB, None, 10, 10 + utf16_length("Trains 🚇 and TODO\n"))
    first, second = _texts(paragraph.content)
    assert first.location == Location(TAB, None, 10, 20)
    # The newline that ends the paragraph is structure, and not in the run.
    assert second.location == Location(TAB, None, 20, 28)
    # `TODO`, code points 13 to 17 of the paragraph's text.
    assert locate(paragraph.content, 13, 17) == Location(TAB, None, 24, 28)
    # From the space before the emoji into the second run.
    assert locate(paragraph.content, 6, 11) == Location(TAB, None, 16, 22)


def test_each_line_of_a_soft_broken_run_is_where_it_was_typed() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    body = _para(_end(title), "one 🚇\vtwo\n")
    doc = parse(_doc(title, body))
    paragraph = doc.blocks[0]
    assert isinstance(paragraph, Paragraph)
    one, two = _texts(paragraph.content)
    assert (one.text, one.location) == ("one 🚇", Location(TAB, None, 10, 16))
    # After the vertical tab, which is one unit of its own.
    assert (two.text, two.location) == ("two", Location(TAB, None, 17, 20))


def test_a_heading_and_a_list_item_carry_their_paragraphs() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    heading = _para(_end(title), "Section\n", style="HEADING_1")
    item = _para(_end(heading), "first\n")
    item["paragraph"]["bullet"] = {"listId": "l"}
    doc = parse(_doc(title, heading, item))
    section, listed = doc.blocks
    assert isinstance(section, Heading)
    assert isinstance(listed, List)
    assert section.location == Location(TAB, None, 10, 18)
    assert listed.items[0].location == Location(TAB, None, 18, 24)
    assert listed.location == listed.items[0].location


def test_a_person_chip_is_one_unit() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    body = _para(_end(title), "By ")
    body["paragraph"]["elements"].append(
        {
            "startIndex": 13,
            "endIndex": 14,
            "person": {"personProperties": {"name": "Alon Levy"}},
        }
    )
    body["paragraph"]["elements"].append(_run(".\n", 14))
    body["endIndex"] = 16
    doc = parse(_doc(title, body))
    paragraph = doc.blocks[0]
    assert isinstance(paragraph, Paragraph)
    chip = _texts(paragraph.content)[1]
    assert (chip.text, chip.location) == ("Alon Levy", Location(TAB, None, 13, 14))
    assert locate(paragraph.content, 3, 7) == Location(TAB, None, 13, 14)


def test_a_footnote_is_its_own_segment_and_starts_at_zero() -> None:
    """Docs leaves out a zero, so the footnote's first run has an end and no start."""
    title = _para(1, "Headline\n", style="TITLE")
    body = _para(_end(title), "Claim")
    body["paragraph"]["elements"].append(
        {"startIndex": 15, "endIndex": 16, "footnoteReference": {"footnoteId": "kix.fn"}}
    )
    body["paragraph"]["elements"].append(_run("\n", 16))
    body["endIndex"] = 17
    note = _para(0, " Source 🚇 here.\n")
    del note["startIndex"]
    del note["paragraph"]["elements"][0]["startIndex"]
    doc = parse(_doc(title, body, footnotes={"kix.fn": {"content": [note]}}))
    paragraph = doc.blocks[0]
    assert isinstance(paragraph, Paragraph)
    ref = paragraph.content[1]
    assert isinstance(ref, FootnoteRef)
    assert ref.location == Location(TAB, None, 15, 16)
    footnote = doc.footnotes[0]
    assert footnote.location == Location(TAB, "kix.fn", 0, 17)
    first = footnote.content[0]
    assert isinstance(first, Paragraph)
    assert first.location == Location(TAB, "kix.fn", 0, 17)
    (run,) = _texts(first.content)
    # The space after the marker is taken off, and the location with it.
    assert (run.text, run.location) == ("Source 🚇 here.", Location(TAB, "kix.fn", 1, 16))


def test_a_paragraph_in_a_table_cell_is_where_the_cell_puts_it() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    cell = _para(13, "cell 🚇\n")
    table = {
        "startIndex": 10,
        "endIndex": 22,
        "table": {
            "tableRows": [
                {
                    "startIndex": 11,
                    "endIndex": 21,
                    "tableCells": [{"startIndex": 12, "endIndex": 21, "content": [cell]}],
                }
            ]
        },
    }
    doc = parse(_doc(title, table))
    parsed = doc.blocks[0]
    assert isinstance(parsed, Table)
    assert parsed.location == Location(TAB, None, 10, 22)
    inside = parsed.rows[0][0][0]
    assert isinstance(inside, Paragraph)
    assert inside.location == Location(TAB, None, 13, 21)
    assert _texts(inside.content)[0].location == Location(TAB, None, 13, 20)


def test_an_image_is_one_unit_and_its_figure_is_its_paragraph() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    picture = {
        "startIndex": 10,
        "endIndex": 12,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {"startIndex": 10, "endIndex": 11, "inlineObjectElement": {"inlineObjectId": "i"}},
                _run("\n", 11),
            ],
        },
    }
    document = _doc(title, picture)
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    doc = parse(document)
    figure = doc.blocks[0]
    assert isinstance(figure, Figure)
    assert figure.location == Location(TAB, None, 10, 12)
    assert figure.image.location == Location(TAB, None, 10, 11)


def test_a_response_without_indices_has_no_locations() -> None:
    """As the tests' own hand-written responses mostly are."""
    doc = parse(
        {
            "title": "Test",
            "body": {
                "content": [
                    {"paragraph": {"elements": [{"textRun": {"content": "Words\n"}}]}},
                ]
            },
        }
    )
    paragraph = doc.blocks[0]
    assert isinstance(paragraph, Paragraph)
    assert paragraph.location is None
    assert _texts(paragraph.content)[0].location is None
    assert doc.tab_id == ""


def test_a_label_s_value_keeps_where_it_is() -> None:
    run = Text("Video: clip", location=Location(TAB, None, 5, 16))
    (rest,) = after_label([run])
    assert isinstance(rest, Text)
    assert (rest.text, rest.location) == (" clip", Location(TAB, None, 11, 16))
    assert sliced(run, 7).location == Location(TAB, None, 12, 16)


def test_locate_spans_runs_and_points_between_them() -> None:
    runs: list[Inline] = [
        Text("ab", location=Location(TAB, None, 1, 3)),
        Text("cd", location=Location(TAB, None, 3, 5)),
    ]
    assert locate(runs, 1, 3) == Location(TAB, None, 2, 4)
    assert locate(runs, 2, 2) == Location(TAB, None, 3, 3)
    assert locate(runs, 4, 4) == Location(TAB, None, 5, 5)
    assert locate(runs, 0, 5) is None
    assert span(runs) == Location(TAB, None, 1, 5)
    assert span([Text("x")]) is None


# ---- marks ---------------------------------------------------------


def test_what_a_warning_becomes_is_what_its_marks_say() -> None:
    doc = Document()
    here = Location(TAB, None, 3, 7)
    doc.warn(Check.ARCHIVE_FAILED, "nowhere")
    doc.warn(Check.UNFINISHED_TEXT, "somewhere {}", Shown("x"), marks=[here, None])
    doc.warn(Check.URL_NOT_LINKED, "fixable", marks=[Mark(here, fix=(Replace(here, ""),))])
    reported, commented, suggested = doc.warnings
    assert reported.marks == ()
    assert reported.categories == {Category.REPORT}
    assert commented.marks == (Mark(here),)
    assert commented.categories == {Category.COMMENT}
    assert str(commented) == "somewhere `x`"
    assert suggested.categories == {Category.SUGGESTION}


# ---- what the parser warns about, and where ------------------------

UNDERLINED: JsonObject = {"underline": True}


def _edits(doc: Document, words: str) -> list[tuple[str, int, int, object]]:
    """The fix of the one warning saying `words`, as each edit's kind, place, and new value."""
    (notice,) = [w for w in doc.warnings if words in str(w)]
    (mark,) = notice.marks
    out: list[tuple[str, int, int, object]] = []
    for edit in mark.fix:
        match edit:
            case Replace(location, text):
                out.append(("replace", location.start, location.end, text))
            case Underline(location, underline):
                out.append(("underline", location.start, location.end, underline))
            case Link(location, url):
                out.append(("link", location.start, location.end, url))
            case ParagraphStyle(location, style):
                out.append(("style", location.start, location.end, style))
    return out


def test_a_stray_shift_enter_is_deleted() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    body = _para(_end(title), "🚇 words\v\n")
    doc = parse(_doc(title, body))
    # `🚇 words` is 8 units from 10, so the break is the 18th.
    assert _edits(doc, "stray") == [("replace", 18, 19, "")]


def test_shift_enter_between_lines_becomes_enter_and_extra_ones_go() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    body = _para(_end(title), "\vone\v", "\vtwo 🚇\v\n")
    doc = parse(_doc(title, body))
    assert _edits(doc, "give each line its own") == [
        ("replace", 10, 11, ""),
        ("replace", 14, 15, "\n"),
        ("replace", 15, 16, ""),
        ("replace", 22, 23, ""),
    ]


def test_a_caption_label_is_deleted_with_its_space() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    picture = {
        "startIndex": 10,
        "endIndex": 12,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {"startIndex": 10, "endIndex": 11, "inlineObjectElement": {"inlineObjectId": "i"}},
                _run("\n", 11),
            ],
        },
    }
    caption = _para(12, " Caption:  🚇 A train.\n")
    document = _doc(title, picture, caption)
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    doc = parse(document)
    assert _edits(doc, "starts with `Caption:`") == [("replace", 13, 23, "")]


def test_an_uncropped_source_loses_its_qualifier() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    picture = {
        "startIndex": 10,
        "endIndex": 12,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {"startIndex": 10, "endIndex": 11, "inlineObjectElement": {"inlineObjectId": "i"}},
                _run("\n", 11),
            ],
        },
    }
    source = _para(12, ("Uncropped  Source", {"underline": True}), ": 🚇.jpg\n")
    document = _doc(title, picture, source)
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    doc = parse(document)
    assert _edits(doc, "write `Uncropped Source:` as just `Source:`") == [("replace", 12, 23, "")]


def test_an_image_source_becomes_a_source_line_in_its_place() -> None:
    url = "https://a.example/b.jpg"
    title = _para(1, "Headline\n", style="TITLE")
    picture = {
        "startIndex": 10,
        "endIndex": 12,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {"startIndex": 10, "endIndex": 11, "inlineObjectElement": {"inlineObjectId": "i"}},
                _run("\n", 11),
            ],
        },
    }
    caption = _para(12, "A 🚇.\n")
    source = _para(18, ("Image Source", {"underline": True, "link": {"url": url}}), ":\n")
    document = _doc(title, picture, caption, source)
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    doc = parse(document)
    assert _edits(doc, "write `Image Source` as a `Source:` line") == [
        ("replace", 18, 24, ""),
        ("link", 24, 30, ""),
        ("replace", 31, 31, f" {url}"),
    ]
    (notice,) = [w for w in doc.warnings if "Image Source" in str(w)]
    (mark,) = notice.marks
    assert isinstance(mark.fix[2], Replace)
    assert mark.fix[2].links == ((1, 1 + len(url), url),)


def test_a_picture_styled_as_a_heading_is_set_to_normal_text() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    picture = {
        "startIndex": 10,
        "endIndex": 12,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "HEADING_2"},
            "elements": [
                {"startIndex": 10, "endIndex": 11, "inlineObjectElement": {"inlineObjectId": "i"}},
                _run("\n", 11),
            ],
        },
    }
    document = _doc(title, picture)
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    doc = parse(document)
    assert _edits(doc, "styled as a `Heading`") == [("style", 10, 12, "NORMAL_TEXT")]


def test_an_archive_today_link_is_pointed_at_the_page_it_captured() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    capture = "https://archive.ph/2024.01.01-000000/https://example.org/page"
    body = _para(_end(title), "See ", ("the 🚇 page", {"link": {"url": capture}}), ".\n")
    doc = parse(_doc(title, body))
    assert _edits(doc, "archive.today link;") == [
        ("link", 14, 25, "https://example.org/page"),
    ]


def test_a_header_label_s_underline_is_taken_off_its_colon() -> None:
    header = _header(("Goals", ""), ("Audience", "Riders"), ("Phase", "Draft"))
    header[1] = _para(8, ("Goals:\n", UNDERLINED))
    header[2] = _para(
        15,
        ("Audience:", UNDERLINED),
        " ",
        ("Riders", {**UNDERLINED, "link": {"url": "https://example.org/"}}),
        "\n",
    )
    doc = parse(_doc(*header))
    notices = [w for w in doc.warnings if w.check == Check.LABEL_UNDERLINE_RUNS_ON]
    assert [notice.marks[0].fix for notice in notices] == [
        (Underline(Location(TAB, None, 13, 14), underline=False),),
        (Underline(Location(TAB, None, 23, 24), underline=False),),
    ]


def test_a_label_s_underline_is_taken_off_its_value() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    picture = {
        "startIndex": 10,
        "endIndex": 12,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {"startIndex": 10, "endIndex": 11, "inlineObjectElement": {"inlineObjectId": "i"}},
                _run("\n", 11),
            ],
        },
    }
    credit = _para(12, ("Credit: 🚇 MT", UNDERLINED), "A\n")
    document = _doc(title, picture, credit)
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    doc = parse(document)
    # From the colon, 18 units on, to the end of the underlined run.
    assert _edits(doc, "runs past its name") == [("underline", 18, 25, False)]


def test_a_link_carried_onto_a_label_is_taken_off_it_and_only_it() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    picture = {
        "startIndex": 10,
        "endIndex": 12,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {"startIndex": 10, "endIndex": 11, "inlineObjectElement": {"inlineObjectId": "i"}},
                _run("\n", 11),
            ],
        },
    }
    article: JsonObject = {"link": {"url": "https://a.example/article/"}}
    credit = _para(12, ("Credit: A", article), "\n")
    # The `Credit:` line's link, carried onto the `S` of the line under it.
    source = _para(
        _end(credit),
        ("S", {**UNDERLINED, **article}),
        ("ource", UNDERLINED),
        ": ",
        ("a.jpg", {"link": {"url": "https://a.example/a.jpg"}}),
        "\n",
    )
    document = _doc(title, picture, credit, source)
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    doc = parse(document)
    assert _edits(doc, "`S` of `Source:`") == [("link", 22, 23, "")]


def test_a_label_and_its_mark_are_where_they_are_written_after_spaces_or_a_bracket() -> None:
    for line, label_at, mark_at in [
        ("Credit: x", 0, 6),
        ("  Credit: x", 2, 8),
        ("[Image Source] x", 1, 13),
    ]:
        note = labelled([Text(text=line)])
        assert (note.label_at, note.mark_at) == (label_at, mark_at)
        assert line[note.mark_at] == note.mark


# ---- the `Header` section ------------------------------------------


def _field(start: int, key: str, value: str) -> JsonObject:
    return _para(start, (key, UNDERLINED), f": {value}\n")


def _header(*lines: tuple[str, str]) -> list[JsonObject]:
    """A `Header` heading at 1 and a field paragraph for each of `lines` after it."""
    content = [_para(1, "Header\n", style="HEADING_1")]
    for key, value in lines:
        content.append(_field(_end(content[-1]), key, value))
    content.append(_para(_end(content[-1]), "Headline\n", style="TITLE"))
    # Something under the headline, which `check` needs to be there.
    content.append(_para(_end(content[-1]), "Body.\n"))
    return content


def test_each_header_line_is_where_it_was_written() -> None:
    doc = parse(_doc(*_header(("Short", "🚇 Trains."), ("URL", "/reports/x"))))
    assert doc.header == Location(TAB, None, 1, 8)
    short = doc.header_lines["Short"]
    assert short.key == Location(TAB, None, 8, 13)
    # The line, newline left out: `Short: 🚇 Trains.` is 17 units.
    assert short.location == Location(TAB, None, 8, 25)
    assert doc.header_line("URL") == Location(TAB, None, 26, 41)
    assert short.find("Trains", 1, 3) == Location(TAB, None, 19, 21)
    assert doc.meta == {"Short": "🚇 Trains.", "URL": "/reports/x"}


def test_a_wrapped_header_line_runs_onto_the_next() -> None:
    content = [
        _para(1, "Header\n", style="HEADING_1"),
        _para(8, ("Short", UNDERLINED), ": one\vtwo\n"),
        _para(23, "Headline\n", style="TITLE"),
    ]
    doc = parse(_doc(*content))
    assert doc.meta["Short"] == "one two"
    # To the end of `two`, after the vertical tab at 18.
    assert doc.header_line("Short") == Location(TAB, None, 8, 22)
    assert doc.header_lines["Short"].find("two") == Location(TAB, None, 19, 22)


def test_a_retired_field_is_renamed() -> None:
    doc = parse(_doc(*_header(("Excerpt", "🚇"))))
    assert _edits(doc, "no longer used") == [("replace", 8, 15, "Short")]


def test_a_repeated_field_marks_both_lines() -> None:
    doc = parse(_doc(*_header(("Short", "one"), ("Short", "two"))))
    (notice,) = [w for w in doc.warnings if "more than one" in str(w)]
    assert [mark.location for mark in notice.marks] == [
        Location(TAB, None, 8, 18),
        Location(TAB, None, 19, 29),
    ]
    assert doc.header_line("Short") == Location(TAB, None, 19, 29)


def test_a_missing_comma_after_an_address_is_put_in() -> None:
    doc = parse(_doc(*_header(("Public Contributors", "Ana 🚇 (ana@x.org) Bo Li, Cy"))))
    check(doc)
    # `Public Contributors: Ana 🚇 (ana@x.org)` from 8 is 38 units.
    assert _edits(doc, "a comma is missing") == [("replace", 47, 47, ",")]


# ---- what the checks warn about, and where -------------------------


def _picture(start: int) -> JsonObject:
    return {
        "startIndex": start,
        "endIndex": start + 2,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {
                    "startIndex": start,
                    "endIndex": start + 1,
                    "inlineObjectElement": {"inlineObjectId": "i"},
                },
                _run("\n", start + 1),
            ],
        },
    }


def _with_picture(document: JsonObject) -> JsonObject:
    properties: JsonObject = {}
    document["inlineObjects"] = {
        "i": {"inlineObjectProperties": {"embeddedObject": {"imageProperties": properties}}}
    }
    return document


@pytest.mark.parametrize(
    "chip_label", [None, "Source", "SVG"], ids=["link", "file-chip", "svg-chip"]
)
def test_a_late_figure_source_can_move_with_its_label_and_link(chip_label: str | None) -> None:
    title = _para(1, "Headline\n", style="TITLE")
    picture = _picture(_end(title))
    caption = _para(_end(picture), "🚇 A train.\n")
    credit = _para(_end(caption), ("Credit", UNDERLINED), ": MTA\n")
    url = "https://drive.google.com/file/d/train/view"
    label = chip_label or "Source"
    source = _para(
        _end(credit), (label, UNDERLINED), ": ", ("train.jpg", {"link": {"url": url}}), "\n"
    )
    if chip_label is not None:
        at = _end(credit) + len(label) + 2
        source["paragraph"]["elements"][2:] = [
            {
                "startIndex": at,
                "endIndex": at + 1,
                "richLink": {"richLinkProperties": {"title": "train.jpg", "uri": url}},
            },
            _run("\n", at + 1),
        ]
        source["endIndex"] = at + 2
    after = _para(_end(source), "Next paragraph.\n")
    doc = parse(_with_picture(_doc(title, picture, caption, credit, source, after)))
    check(doc)

    (warning,) = [w for w in doc.warnings if w.check is Check.FIGURE_FIELDS_OUT_OF_ORDER]
    (mark,) = warning.marks
    if chip_label == "SVG":
        assert not mark.fix
        return
    assert mark.fix == (
        Replace(Location(TAB, None, _end(credit), _end(source)), ""),
        Replace(
            Location(TAB, None, _end(picture), _end(picture)),
            "Source: train.jpg\n",
            links=((8, 17, url),),
            underlines=((0, 6),),
        ),
    )


def test_a_section_named_in_italics_is_warned_about_with_the_link_to_its_heading() -> None:
    """In the body and in a footnote, over a name part of which is bold and one with a bullet,
    and without the space beside a name that is in italics too.
    Not emphasis, nor a link to the heading already, nor a heading in italics."""
    italic: JsonObject = {"italic": True}
    title = _para(1, "Headline\n", style="TITLE")
    named = _para(
        _end(title),
        "🚇 See ",
        ("Tail ", italic),
        ("Tracks ", {**italic, "bold": True}),
        "and ",
        ("The [7]", italic),
        ", ",
        ("slowly", italic),
        ", as ",
        ("Tail Tracks", {"link": {"heading": {"id": "h.tail", "tabId": TAB}}}),
        ".\n",
    )
    tail = _para(_end(named), ("Tail Tracks", italic), "\n", style="HEADING_2")
    tail["paragraph"]["paragraphStyle"]["headingId"] = "h.tail"
    seven = _para(_end(tail), "The [7]\n", style="HEADING_2")
    seven["paragraph"]["paragraphStyle"]["headingId"] = "h.seven"
    note = _para(0, "As in ", ("tail tracks", italic), ".\n")
    cited = _para(_end(seven), "Cited.")
    at = _end(cited)
    cited["paragraph"]["elements"].append(
        {"startIndex": at, "endIndex": at + 1, "footnoteReference": {"footnoteId": "fn.1"}}
    )
    cited["endIndex"] = at + 1
    doc = parse(_doc(title, named, tail, seven, cited, footnotes={"fn.1": {"content": [note]}}))
    check(doc)

    (warning,) = [w for w in doc.warnings if w.check is Check.SECTION_NAMED_IN_ITALICS]
    assert str(warning) == (
        "3 sections named in italics rather than linked; "
        "link each to its heading in the doc, without the italics:\n"
        "- `Tail Tracks`\n- `The 7`\n- `tail tracks`"
    )
    start = _end(title) + utf16_length("🚇 See ")
    second = start + len("Tail Tracks and ")
    assert [mark.fix for mark in warning.marks] == [
        (HeadingLink(Location(TAB, None, start, start + len("Tail Tracks")), "h.tail"),),
        (HeadingLink(Location(TAB, None, second, second + len("The [7]")), "h.seven"),),
        (HeadingLink(Location(TAB, "fn.1", 6, 17), "h.tail"),),
    ]


@pytest.mark.parametrize(("before", "after"), [("ETA, ", ""), ("", ", ETA"), ("", " (ETA)")])
def test_an_eta_credit_suggestion_preserves_the_linked_name(before: str, after: str) -> None:
    name = "𠮷田 Blair"
    *header, _ = _header(("Public Contributors", name))
    picture = _picture(_end(header[-1]))
    at = _end(picture)
    credit = _para(
        at,
        ("Credit", UNDERLINED),
        f": {before}",
        (name, {"link": {"url": "https://example.com/blair"}, "italic": True}),
        f"{after}\n",
    )
    doc = parse(_with_picture(_doc(*header, picture, credit)))
    (notice,) = [warning for warning in doc.warnings if warning.check is Check.ETA_CREDIT_ORDER]
    (mark,) = notice.marks
    prefix, suffix = mark.fix
    assert isinstance(prefix, Replace) and isinstance(suffix, Replace)
    offset = at + len("Credit: ")
    assert prefix == Replace(Location(TAB, None, offset, offset + len(before)), "ETA (")
    offset += utf16_length(before + name)
    assert suffix == Replace(Location(TAB, None, offset, offset + len(after)), ")")
    assert plain_text(doc.figures[0].credit) == f"Credit: {before}{name}{after}"


def _credit_notices(value: str) -> tuple[list[Notice], int]:
    """What is said of a credit to `value`, and where `value` starts."""
    *header, _ = _header(("Public Contributors", "Bo, Alex Levy"))
    picture = _picture(_end(header[-1]))
    credit = _para(_end(picture), ("Credit", UNDERLINED), f": {value}\n")
    doc = parse(_with_picture(_doc(*header, picture, credit)))
    notices = [notice for notice in doc.warnings if notice.check is Check.ETA_CREDIT_ORDER]
    return notices, _end(picture) + len("Credit: ")


@pytest.mark.parametrize(
    "value",
    [
        "ETA, Alex Levy, Sam Anders, Bo",
        "Alex Levy, Sam Anders, Bo, ETA",
        "Alex Levy, Sam Anders, and Bo (ETA)",
        "Alex Levy (ETA), Sam Anders (ETA), Bo (ETA)",
        "ETA (Alex Levy, Sam Anders and Bo)",
        "ETA (Alex Levy/Sam Anders & Bo)",
        "ETA, Alex Levy; Sam Anders AND Bo",
    ],
)
def test_an_eta_credit_to_several_people_is_suggested_as_one_list(value: str) -> None:
    (notice,), start = _credit_notices(value)
    (mark,) = notice.marks
    # Applying the edits to the line gives the form the warning asks for.
    fixed = value
    for edit in reversed(mark.fix):
        assert isinstance(edit, Replace)
        begin, end = edit.location.start - start, edit.location.end - start
        fixed = fixed[:begin] + edit.text + fixed[end:]
    assert fixed == "ETA (Alex Levy, Sam Anders, Bo)"


@pytest.mark.parametrize(
    "value",
    [
        "ETA (Alex Levy)",
        "ETA (Alex Levy, Sam Anders)",
        "ETA (Sandy Anders)",
        "ETA, MTA",
        "Alex Levy, MTA, ETA",
        "Alex Levy (MTA), Sam Anders (ETA)",
    ],
)
def test_eta_credits_in_form_or_beside_an_organization_are_left_alone(value: str) -> None:
    notices, _ = _credit_notices(value)
    assert not notices


def test_a_credit_label_left_plain_is_underlined() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    caption = _para(12, "🚇 A train.\n")
    credit = _para(_end(caption), " Credit : MTA\n")
    doc = parse(_with_picture(_doc(title, _picture(10), caption, credit)))
    check(doc)
    # `Credit`, after the caption's 12 units and the space, before the space and colon.
    assert _edits(doc, "not read as its credit") == [("underline", 25, 31, True)]


def test_a_video_line_is_made_a_copy() -> None:
    title = _para(1, "Headline 🚇\n", style="TITLE")
    url = "https://www.youtube.com/watch?v=abc"
    video = _para(13, ("Video", UNDERLINED), ": ", ("clip", {"link": {"url": url}}), "\n")
    captions = _para(_end(video), ("Captions", UNDERLINED), ": 0:01-0:02 Hi\n")
    doc = parse(_doc(title, video, captions))
    doc.cards[url] = Card(text="clip")
    check_embeds(doc)
    assert _edits(doc, "add `Copy`") == [("replace", 18, 18, " (Copy)")]


# ---- warnings listing many places ----------------------------------


def test_a_tracking_tag_is_taken_off_each_link() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    tagged = "https://example.org/a?id=1&utm_source=chatgpt.com#top"
    linked: JsonObject = {"link": {"url": tagged}}
    bold: JsonObject = {"link": {"url": tagged}, "bold": True}
    body = _para(10, "🚇 ", ("the ", linked), ("page", bold), ", and ", ("again", linked), ".\n")
    doc = parse(_doc(title, body))
    check(doc)
    (notice,) = [w for w in doc.warnings if "copied with" in str(w)]
    untagged = "https://example.org/a?id=1#top"
    assert [(m.location.start, m.location.end, m.fix, m.text) for m in notice.marks] == [
        (
            13,
            21,
            (Link(Location(TAB, None, 13, 21), untagged),),
            (Shown("utm_source=chatgpt.com"), " on ", Shown(tagged)),
        ),
        (
            27,
            32,
            (Link(Location(TAB, None, 27, 32), untagged),),
            (Shown("utm_source=chatgpt.com"), " on ", Shown(tagged)),
        ),
    ]


def test_an_archived_link_keeps_its_archive_when_its_tag_comes_off() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    page = "https://example.org/a?utm_medium=x"
    archived = f"https://web.archive.org/web/20240101000000/{page}"
    body = _para(10, ("cited", {"link": {"url": archived}}), ".\n")
    doc = parse(_doc(title, body))
    check(doc)
    (notice,) = [w for w in doc.warnings if "copied with" in str(w)]
    (mark,) = notice.marks
    assert mark.fix == (
        Link(
            Location(TAB, None, 10, 15),
            "https://web.archive.org/web/20240101000000/https://example.org/a",
        ),
    )


def test_each_bare_url_is_linked_where_it_is_typed() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    body = _para(
        10,
        "See 🚇 https://doi.org/10.3141/",
        "1735-13. Or ",
        ("this", {"link": {"url": "https://x.org"}}),
        " http://a.b/c\n",
    )
    doc = parse(_doc(title, body))
    check(doc)
    (notice,) = [w for w in doc.warnings if "typed out" in str(w)]
    assert [(m.fix, m.text) for m in notice.marks] == [
        (
            (Link(Location(TAB, None, 17, 48), "https://doi.org/10.3141/1735-13"),),
            (Shown("https://doi.org/10.3141/1735-13"),),
        ),
        (
            (Link(Location(TAB, None, 58, 70), "http://a.b/c"),),
            (Shown("http://a.b/c"),),
        ),
    ]


def test_each_unnamed_image_and_url_shown_as_text_is_marked_with_its_own_line() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    caption = _para(12, "A train.\n")
    url = "https://x.org/page"
    body = _para(_end(caption), ("🚇 " + url, {"link": {"url": url}}), "\n")
    doc = parse(_with_picture(_doc(title, _picture(10), caption, body)))
    check(doc)
    (unnamed,) = [w for w in doc.warnings if "unnamed" in str(w)]
    filename = doc.figures[0].image.filename
    assert unnamed.marks == (
        Mark(Location(TAB, None, 10, 11), text=(Shown(filename), ": A train."), subject=filename),
    )
    # Not a URL as text: it opens with the emoji, so nothing is marked for it.
    assert not [w for w in doc.warnings if "as its text" in str(w)]


def test_a_link_showing_its_url_is_marked() -> None:
    title = _para(1, "Headline\n", style="TITLE")
    url = "https://x.org/page"
    body = _para(10, "🚇 ", (url, {"link": {"url": url}}), "\n")
    doc = parse(_doc(title, body))
    check(doc)
    (notice,) = [w for w in doc.warnings if "as its text" in str(w)]
    assert notice.marks == (Mark(Location(TAB, None, 13, 31), text=(Shown(url),), subject=url),)


# ---- what a mark is known by ---------------------------------------


def test_a_key_is_the_check_and_then_what_its_mark_is_about() -> None:
    doc = Document()
    here = Location(TAB, None, 3, 7)
    doc.warn(
        Check.HEADER_FIELD_EMPTY, "x", marks=[here, Mark(here, subject="Goals")], about="Short"
    )
    doc.warn(Check.SEO_DESCRIPTION_TOO_LONG, "y", marks=[here])
    doc.warn(Check.SHIFT_ENTER_BETWEEN_LINES, "z", marks=[here], about=" one\vtwo  three ")
    doc.warn(Check.OPEN_COMMENTS, "reported")
    assert [notice.keys for notice in doc.warnings] == [
        ("header-field-empty: Short", "header-field-empty: Goals"),
        ("seo-description-too-long",),
        # One line, whatever the text it is about runs over.
        ("shift-enter-between-lines: one two three",),
        (),
    ]
    assert key_line("seo-description-too-long") == "eta-publish: seo-description-too-long"


def test_a_mark_with_a_line_of_its_own_is_said_with_that_line_in_place_of_the_list() -> None:
    doc = Document()
    here = Location(TAB, None, 3, 7)
    doc.warn(
        Check.URL_NOT_LINKED,
        "2 URLs typed out but not linked; link each in the doc:{}",
        Listed((Shown("https://a.org"),), (Shown("https://b.org"),)),
        marks=[Mark(here, text=(Shown("https://b.org"),)), here],
    )
    (notice,) = doc.warnings
    one, whole = notice.marks
    assert (
        notice.said_at(one)
        == "2 URLs typed out but not linked; link each in the doc:\n- `https://b.org`"
    )
    assert notice.said_at(whole) == str(notice)


def _tagged(*urls: str) -> Document:
    """A document citing each of `urls` once, each with a tracking tag on it."""
    content = [_para(1, "Headline\n", style="TITLE")]
    for url in urls:
        content.append(_para(_end(content[-1]), ("cited", {"link": {"url": url}}), ".\n"))
    doc = parse(_doc(*content))
    check(doc)
    return doc


def test_a_key_stays_when_the_numbers_in_its_warning_move() -> None:
    def seo(length: int) -> Document:
        doc = parse(_doc(*_header(("SEO Description", "word " * length))))
        check(doc)
        return doc

    def notice(doc: Document, check: Check) -> tuple[str, tuple[str, ...]]:
        (found,) = [w for w in doc.warnings if w.check is check]
        return str(found), found.keys

    first = "https://example.org/a?utm_source=x"
    second = "https://example.org/b?utm_source=y"
    for one, other, check_of in [
        (seo(80), seo(90), Check.SEO_DESCRIPTION_TOO_LONG),
        (_tagged(first), _tagged(first, second), Check.LINK_TRACKING_TAG),
    ]:
        said, keys = notice(one, check_of)
        said_again, keys_again = notice(other, check_of)
        assert said != said_again
        assert keys_again[: len(keys)] == keys


def test_related_document_between_header_fields_can_become_a_writer_note() -> None:
    fields = (("Short", "More trains."), ("Related Document", "Video script."))
    doc = parse(_doc(*_header(*fields, ("URL", "/briefs/trains"))))
    (notice,) = [w for w in doc.warnings if w.check == Check.HEADER_FIELD_UNKNOWN]
    (mark,) = notice.marks
    assert mark.fix == (Underline(mark.location, False),)
    assert mark.location == doc.header_lines["Related Document"].key

    doc = parse(_doc(*_header(*fields)))
    (notice,) = [w for w in doc.warnings if w.check == Check.HEADER_FIELD_UNKNOWN]
    assert not notice.marks[0].fix


def test_each_warning_s_key_says_what_it_is_about() -> None:
    header = _header(
        ("Thesis", "More trains."),
        ("Goals", ""),
        ("Excerpt", "Trains."),
        ("SEO Description", "word " * 80),
    )
    tagged = "https://example.org/a?id=1&utm_source=chatgpt.com"
    body = _para(
        _end(header[-1]), "See http://a.b/c and ", ("this", {"link": {"url": tagged}}), "\n"
    )
    caption = _para(_end(body) + 2, ("Credit", UNDERLINED), ": MTA\n")
    doc = parse(_with_picture(_doc(*header, body, _picture(_end(body)), caption)))
    check(doc, suggest_header_fields=True)
    filename = doc.figures[0].image.filename
    keys = {key for notice in doc.warnings for key in notice.keys}
    assert {
        "header-field-retired: Excerpt",
        "header-field-unknown: Thesis",
        "header-field-empty: Goals",
        "seo-description-too-long",
        "url-not-linked: http://a.b/c",
        f"link-tracking-tag: {tagged}",
        f"image-without-caption: {filename}",
        f"image-unnamed: {filename}",
    } <= keys
    (missing,) = [notice for notice in doc.warnings if notice.check == Check.HEADER_FIELD_MISSING]
    goals = doc.header_lines["Goals"].key
    excerpt = doc.header_lines["Excerpt"].key
    seo = doc.header_lines["SEO Description"].location
    assert goals is not None and excerpt is not None and seo is not None
    before_goals, before_excerpt, after_seo = missing.marks[0].fix
    assert isinstance(before_goals, Replace)
    assert isinstance(before_excerpt, Replace)
    assert isinstance(after_seo, Replace)
    assert before_goals.location.start == before_goals.location.end == goals.start
    assert before_goals.text == "".join(f"{label}:\n" for label in REQUIRED_FIELDS[:6])
    assert before_excerpt.location.start == before_excerpt.location.end == excerpt.start
    assert before_excerpt.text == "Audience:\nPublic Contributors:\nPrivate Contributors:\n"
    assert after_seo.location.start == after_seo.location.end == seo.end
    assert after_seo.text == "\nSocial Title Card:"
    assert [after_seo.text[start:end] for start, end in after_seo.underlines] == [
        "Social Title Card"
    ]


def test_out_of_order_header_moves_url_and_inserts_missing_fields_in_their_slots() -> None:
    header = _header(
        ("Project Manager", "A writer"),
        ("Discussion Channel", "#trains"),
        ("Goals", "More trains."),
        ("URL", "/briefs/trains"),
        ("Short", "Trains."),
    )
    # Its colon underlined with it, which is not copied.
    url = header[4]
    header[4] = _para(url["startIndex"], ("URL:", UNDERLINED), " /briefs/trains\n")
    doc = parse(_doc(*header))
    check(doc, suggest_header_fields=True)
    (order,) = [
        notice for notice in doc.warnings if notice.check == Check.HEADER_FIELDS_OUT_OF_ORDER
    ]
    deletion, before_channel, *_ = order.marks[0].fix
    assert isinstance(deletion, Replace) and deletion.text == ""
    assert deletion.location == doc.header_lines["URL"].paragraph
    assert isinstance(before_channel, Replace)
    assert before_channel.text == "SME/Liaison:\nPhase:\nURL: /briefs/trains\n"
    assert [before_channel.text[start:end] for start, end in before_channel.underlines] == [
        "SME/Liaison",
        "Phase",
        "URL",
    ]
    channel = doc.header_lines["Discussion Channel"].paragraph
    assert channel is not None
    assert before_channel.location.start == before_channel.location.end == channel.start


def test_header_order_fix_does_not_move_the_winning_duplicate() -> None:
    doc = parse(
        _doc(
            *_header(
                ("Discussion Channel", "#trains"),
                ("Goals", "More trains."),
                ("URL", "/old"),
                ("URL", "/new"),
                ("Short", "Trains."),
            )
        )
    )
    check(doc, suggest_header_fields=True)
    (order,) = [
        notice for notice in doc.warnings if notice.check == Check.HEADER_FIELDS_OUT_OF_ORDER
    ]
    assert doc.meta["URL"] == "/new"
    assert not order.marks[0].fix


def test_header_order_fix_does_not_drop_a_chip_or_an_unread_element() -> None:
    elements: tuple[JsonObject, ...] = (
        {"person": {"personProperties": {"name": "A"}}},
        {"equation": {}},
    )
    for element in elements:
        header = _header(
            ("Discussion Channel", "#trains"),
            ("Goals", "More trains."),
            ("URL", "/trains"),
            ("Short", "Trains."),
        )
        url = header[3]
        runs = url["paragraph"]["elements"]
        at = runs[1]["startIndex"]
        runs[1:] = [
            _run(": ", at),
            {"startIndex": at + 2, "endIndex": at + 3, **element},
            _run("trains\n", at + 3),
        ]
        doc = parse(_doc(*header))
        check(doc, suggest_header_fields=True)
        (order,) = [
            notice for notice in doc.warnings if notice.check == Check.HEADER_FIELDS_OUT_OF_ORDER
        ]
        assert not order.marks[0].fix


def test_a_link_docs_split_into_several_runs_is_one_link_with_one_source_number() -> None:
    """Docs splits a run at the edges of past edits, which made each piece a link of its own,
    each with a source number. A chip is not such a piece, even linking the same page."""
    cited: JsonObject = {"link": {"url": "https://example.com/photo"}}
    title = _para(1, "Headline\n", style="TITLE")
    credit = _para(
        _end(title),
        ("Credit: Casey O", cited),
        ("\u2019", cited),
        ("Neil", cited),
        "\n",
    )
    start = _end(credit)
    chip: JsonObject = {
        "startIndex": start,
        "endIndex": start + 1,
        "richLink": {"richLinkProperties": {"title": "Map", "uri": "https://example.com/map"}},
    }
    after_chip = _run(" legend\n", start + 1, link={"url": "https://example.com/map"})
    chipped: JsonObject = {
        "startIndex": start,
        "endIndex": _end(after_chip),
        "paragraph": {"elements": [chip, after_chip]},
    }

    doc = parse(_doc(title, credit, chipped))
    first, second = doc.blocks
    assert isinstance(first, Paragraph) and isinstance(second, Paragraph)
    [joined] = _texts(first.content)
    assert joined.text == "Credit: Casey O\u2019Neil"
    assert joined.location == Location(TAB, None, _end(title), _end(credit) - 1)
    assert [t.text for t in _texts(second.content)] == ["Map", " legend"]

    out = HtmlEmitter(site_url=HOST).emit(doc)
    assert out.count('href="https://example.com/photo"') == 2  # the link, and its source
    assert 'id="srcref1-1"' in out
    assert 'id="srcref1-2"' not in out
    assert "Credit: Casey O\u2019Neil</a>" in out
