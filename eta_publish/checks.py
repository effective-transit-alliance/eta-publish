"""What a publication has to have before it is published.

These read a parsed document and say what is missing.
They are separate from `parse.py`, which warns about what it could not read:
a document can parse perfectly and still not be ready,
and the two questions have different answers for the same file.

Every one of these is something to fix in the document rather than in the code,
which is why they are warnings on the document
and appear both in the build log and on the site's index page.
"""

import re
from dataclasses import replace
from difflib import SequenceMatcher
from itertools import groupby, zip_longest

from .board_meeting import PHOTO
from .branding import credited_to_eta
from .check_names import Check
from .nodes import (
    Cut,
    Document,
    Figure,
    HeaderLine,
    HeadingLink,
    Inline,
    Link,
    Listed,
    Location,
    Mark,
    Paragraph,
    Quoted,
    Replace,
    Shown,
    Span,
    Text,
    Underline,
    Where,
    addressed,
    cited_page,
    document_url,
    is_address,
    locate,
    plain_text,
    replacement_from_lines,
    span,
    utf16_length,
)
from .parse import (
    BOARD_FIELDS,
    BOARD_REQUIRED_FIELDS,
    CREDIT_LABEL,
    HEADER_FIELDS,
    KNOWN_FIELDS,
    REQUIRED_FIELDS,
    SOCIAL_CARD,
    Labelled,
    card_source,
    check_eta_credit,
    is_asset_note,
    is_credit_note,
    is_source_note,
    key_line,
    labelled,
    split_lines,
    starts_with_label,
    unfinished,
)

SEO_LIMIT = 300
"""How long a `SEO Description:` may be.

Past this a search engine truncates it,
so the sentence that decides whether anyone clicks ends mid-word,
and the writer never sees where it was cut.
"""

MAY_BE_EMPTY = frozenset({"Private Contributors", "SME/Liaison"})
"""Fields whose emptiness says something rather than being an omission.

A publication with nobody uncredited has an empty `Private Contributors:` line,
and that is the answer, not a missing one.
A publication with no subject-matter expert to check it has an empty `SME/Liaison:`.
Every other field empty is a line somebody meant to come back to.
"""


def check(doc: Document, *, suggest_header_fields: bool = False) -> None:
    """Warn about everything a live publication should not be missing."""
    _check_figures(doc)
    _check_named(doc)
    _check_review(doc)
    _check_contributors(doc)
    _check_tracked(doc)
    _check_bare_urls(doc)
    _check_url_text(doc)
    _check_italic_sections(doc)
    _check_stray_fields(doc)

    if not doc.meta:
        # `parse` has already said the header is missing or empty.
        # Twelve more warnings saying the same thing would bury it.
        return

    _check_header_order(doc, suggest=suggest_header_fields)
    _check_board_fields(doc)

    for field in required_fields(doc):
        if field not in doc.meta:
            if not suggest_header_fields:
                _warn_missing_header_fields(doc, [field], doc.header)
            continue
        if field == SOCIAL_CARD and not card_source(doc):
            # "Empty" would read as wrong to a writer who pasted the picture there,
            # and a name with no link is not where the card is published from.
            doc.warn(
                Check.SOCIAL_CARD_WITHOUT_FILE,
                "the {} line is missing the link to the card's file; "
                "put the file's name after the colon, linked to the file, "
                "and the picture itself on the line under it",
                Shown(f"{field}:"),
                marks=[doc.header_line(field)],
                about=field,
            )
        elif field not in MAY_BE_EMPTY and not doc.meta[field].strip():
            doc.warn(
                Check.HEADER_FIELD_EMPTY,
                "the {} section leaves {} empty",
                Shown("Header"),
                Shown(f"{field}:"),
                marks=[doc.header_line(field)],
                about=field,
            )

        if unfinished(doc.meta.get(field, "")):
            # The header is consumed before the body walk that flags these,
            # so `Short: TODO` would otherwise reach the page unremarked.
            doc.warn(
                Check.HEADER_FIELD_UNFINISHED,
                "{} is still marked unfinished",
                Shown(f"{field}:"),
                marks=[doc.header_line(field)],
                about=field,
            )

    seo = doc.meta.get("SEO Description", "")
    if len(seo) > SEO_LIMIT:
        # The whole description, with the part that will not survive struck
        # through: which words are lost is the thing to fix.
        # Marked from where it is cut, which only a person can say how to shorten.
        written = doc.header_lines.get("SEO Description")
        cut = None if written is None else written.find(seo, SEO_LIMIT)
        doc.warn(
            Check.SEO_DESCRIPTION_TOO_LONG,
            f"{{}} is {len(seo)} characters, over the {SEO_LIMIT} a search result shows:{{}}",
            Shown("SEO Description:"),
            Quoted(seo[:SEO_LIMIT], Cut(seo[SEO_LIMIT:])),
            marks=[cut or doc.header_line("SEO Description")],
        )


def required_fields(doc: Document) -> tuple[str, ...]:
    """The `Header` fields `doc` is warned about lacking."""
    return REQUIRED_FIELDS if doc.board is None else BOARD_REQUIRED_FIELDS


def _check_board_fields(doc: Document) -> None:
    """A field a board meeting's public comments do not use, most likely from a report's header."""
    if doc.board is None:
        return
    for field in doc.header_lines:
        if field in KNOWN_FIELDS and field not in BOARD_FIELDS:
            doc.warn(
                Check.BOARD_FIELD_UNUSED,
                "public comments at a board meeting have no {} line; take it out",
                Shown(f"{field}:"),
                marks=[doc.header_line(field)],
                about=field,
            )


def _check_header_order(doc: Document, *, suggest: bool) -> None:
    """Keep matching runs in place when suggesting a reorder."""
    present = {field: line for field, line in doc.header_lines.items() if field in KNOWN_FIELDS}
    excerpt = doc.header_lines.get("Excerpt")
    if "Short" not in present and excerpt is not None and excerpt.key is not None:
        # The retired label's existing rename supplies the field.
        present = {
            "Short" if field == "Excerpt" else field: line
            for field, line in doc.header_lines.items()
            if field == "Excerpt" or field in KNOWN_FIELDS
        }
    written = list(present)
    canonical = [field for field in HEADER_FIELDS if field in present]
    missing = [field for field in required_fields(doc) if field not in present] if suggest else []
    if written != canonical:
        matched = SequenceMatcher(None, written, canonical).get_matching_blocks()
        stationary = {
            field for start, _, count in matched for field in written[start : start + count]
        }
        moved = [field for field in written if field not in stationary]
        repeated = any(notice.check == Check.HEADER_FIELD_REPEATED for notice in doc.warnings)
        # Moving the last copy above an earlier one would change which value wins.
        fix = () if repeated else _header_edits(doc, present, moved, missing)
        mark = Mark(doc.header, fix=fix) if doc.header is not None else None
        doc.warn(
            Check.HEADER_FIELDS_OUT_OF_ORDER,
            "the {} fields are out of order; put them in this order: {}",
            Shown("Header"),
            Shown(", ".join(f"{field}:" for field in canonical)),
            marks=[mark],
        )
        if fix and mark is not None:
            if missing:
                _warn_missing_header_fields(doc, missing, None)
            return
    if missing:
        fix = _header_edits(doc, present, [], missing)
        mark = Mark(doc.header, fix=fix) if doc.header is not None else None
        _warn_missing_header_fields(doc, missing, mark)


def _header_edits(
    doc: Document, present: dict[str, HeaderLine], moved: list[str], missing: list[str]
) -> tuple[Replace, ...]:
    """Move standalone fields and group insertions that belong at the same point."""
    edits: list[Replace] = []
    for field in moved:
        line = present[field]
        paragraph = line.paragraph
        where = line.location
        if (
            paragraph is None
            or where is None
            or where.start != paragraph.start
            or where.end + 1 != paragraph.end
            or field == SOCIAL_CARD
            or (field == "Short" and line is doc.header_lines.get("Excerpt"))
        ):
            return ()
        edits.append(Replace(paragraph, ""))

    pending: list[str] = []
    last: Location | None = None
    for field in HEADER_FIELDS:
        if field in moved or field in missing:
            pending.append(field)
        elif field in present:
            line = present[field]
            here = line.paragraph or line.location
            if here is None:
                return ()
            if pending:
                at = replace(here, end=here.start)
                insertion = _header_insertion(at, pending, present)
                if insertion is None:
                    return ()
                edits.append(insertion)
                pending.clear()
            last = line.location
    if pending:
        if last is not None:
            at = replace(last, start=last.end)
        elif doc.header_lines:
            first = next(iter(doc.header_lines.values()))
            here = first.paragraph or first.location
            if here is None:
                return ()
            insertion = _header_insertion(replace(here, end=here.start), pending, present)
            return (*edits, insertion) if insertion is not None else ()
        else:
            return ()
        insertion = _header_insertion(at, pending, present)
        if insertion is None:
            return ()
        edits.append(
            replace(
                insertion,
                text="\n" + insertion.text.removesuffix("\n"),
                links=tuple((start + 1, end + 1, url) for start, end, url in insertion.links),
                underlines=tuple((start + 1, end + 1) for start, end in insertion.underlines),
            )
        )
    return tuple(edits)


def _header_insertion(
    where: Location, fields: list[str], present: dict[str, HeaderLine]
) -> Replace | None:
    lines: list[list[Inline]] = []
    for field in fields:
        if field in present:
            lines.append(list(present[field].lines[0]))
        else:
            label = replace(where, end=where.start + utf16_length(field))
            colon = replace(where, start=label.end, end=label.end + 1)
            lines.append([Text(field, underline=True, location=label), Text(":", location=colon)])
    return replacement_from_lines(where, lines)


def _warn_missing_header_fields(
    doc: Document, missing: list[str], mark: Mark | Location | None
) -> None:
    labels = ", ".join("{}" for field in missing)
    doc.warn(
        Check.HEADER_FIELD_MISSING,
        "the {} section has no " + labels + (" line" if len(missing) == 1 else " lines"),
        Shown("Header"),
        *(Shown(f"{field}:") for field in missing),
        marks=[mark],
        about=", ".join(missing),
    )


def _check_contributors(doc: Document) -> None:
    """Two contributors with no comma between them, which reads as one person,
    and a contributor credited by address alone.

    The first is only detectable where an address was written beside a name,
    because the address is what says the name before it has ended.
    Two bare names run together are two words, and nothing here can tell
    those from a double-barrelled surname.
    """
    written = doc.header_lines.get("Public Contributors")
    for entry in doc.meta.get("Public Contributors", "").split(","):
        found = addressed(entry)
        if found is not None and found[1]:
            doc.warn(
                Check.CONTRIBUTORS_MISSING_COMMA,
                "the {} line reads {} as one contributor; a comma is missing after the address",
                Shown("Public Contributors:"),
                Shown(entry.strip()),
                marks=[None if written is None else _comma(written, entry.strip(), found[1])],
                about=entry.strip(),
            )
    # Docs gives an unresolved chip its address as its name too,
    # so the chip alone publishes the address where the byline wants a name.
    for name in doc.contributors:
        if is_address(name):
            doc.warn(
                Check.CONTRIBUTOR_CREDITED_BY_ADDRESS,
                "the {} line credits {} by address, as a person chip Docs couldn't name; "
                "type their name before the chip, as {}",
                Shown("Public Contributors:"),
                Shown(name),
                Shown(f"Name ({name})"),
                # The chip, which is all of the address there is.
                marks=[None if written is None else written.find(name)],
                about=name,
                # Their name is theirs to give, and the address is how to ask them.
                # A person can make a chip of their own name, so the comment asks for that.
                assignee=name,
                to_them=(
                    "the {} line credits you by your email, as a person chip Docs couldn't name; "
                    "replace it with a chip of your own name: type {} and pick yourself",
                    (Shown("Public Contributors:"), Shown("@")),
                ),
            )


def _comma(written: HeaderLine, entry: str, after: str) -> Mark | None:
    """The comma `entry` is missing, put after the bracket closing its address.

    `after` is what follows that bracket, the second contributor, at the end of `entry`."""
    closed = entry.rfind(")", 0, len(entry) - len(after))
    point = written.find(entry, closed + 1, closed + 1)
    if point is None:
        return None
    return Mark(written.find(entry) or point, fix=(Replace(point, ","),))


SAYS_NOTHING_ABOUT_FIELDS = frozenset({Where.HEADING, Where.FOOTNOTE})
"""Where a `Key: value` line is not a field however much it reads like one.

A heading is styled as one, so it is never a field:
`Appendix A: Freedom Tunnel` and `Ruling Grade: The Wrong Place to Scale Back`
are section names, and the publication is full of them.

A footnote is a citation, written to a convention of its own
that opens with an author and quotes a headline after it:
`Barbara Russo-Lennon, "Subway spots: MTA's ad blitz ..."`.
"""


def _is_figure_note(note: Labelled) -> bool:
    """Whether `note` is one of the notes a figure carries."""
    return is_source_note(note) or is_asset_note(note) or is_credit_note(note)


def _check_stray_fields(doc: Document) -> None:
    """A `Key: value` line written somewhere it does not belong.

    The header is consumed before the body, so a `Short:` line that ended up
    under the headline, or inside a caption, is not the header's `Short:`.
    It publishes as a paragraph reading `Short: ...`,
    and the field it was meant to fill is reported missing somewhere else
    in the same build, with nothing saying the two are the same line.

    An unrecognized one is worth the same warning, and for the same reason:
    `Sort:` in the body is a line nothing reads,
    whether it was meant for the header or meant to be prose.

    What counts depends on where it sits.
    Under a picture, `Source:`, `Credit:` and `SVG:` are the ordinary spellings
    rather than strays, so those are left alone there and warned about in prose.

    Only lines whose name is underlined, which is what makes one a field.
    A sentence holding a colon is prose, and saying otherwise
    on every `and then: this` would make the check worth turning off.
    """
    for run, where in doc.text_runs():
        if where in SAYS_NOTHING_ABOUT_FIELDS:
            continue
        for line in split_lines(run):
            note = labelled(line)
            if where is not Where.BODY and _is_figure_note(note):
                continue
            found = key_line(note)
            if found is None:
                continue
            text = plain_text(line).strip()
            field = found[0]
            if field in KNOWN_FIELDS:
                doc.warn(
                    Check.HEADER_FIELD_OUTSIDE_HEADER,
                    "{} is a {} field, and this one is outside it: {}",
                    Shown(f"{field}:"),
                    Shown("Header"),
                    Shown(text),
                    marks=[span(line)],
                    about=field,
                )
            else:
                doc.warn(
                    Check.NOT_A_FIELD,
                    "{} reads as a field and is not one: {}",
                    Shown(f"{field}:"),
                    Shown(text),
                    marks=[span(line)],
                    about=field,
                )


# The words `biome`'s `noRedundantAlt` looks for.
_ANNOUNCING = re.compile(r"\b(?:image|photo|picture)\b", re.IGNORECASE)


def check_described(doc: Document) -> None:
    """Give a figure its SVG's description, and warn about one with none at all.

    After the images, since only the SVG says what is in it:
    a chart linked on an `SVG:` line is what publishes,
    and its `<title>` and `<desc>` describe it the way alt text would.
    """
    for figure in doc.figures:
        # Ahead of the raster's own alt text, and of the caption standing in for it:
        # the raster is only there because Docs cannot place an SVG.
        alt = doc.image_alts.get(figure.image.object_id, "")
        if alt:
            figure.image = replace(figure.image, alt=alt)
        elif not figure.image.alt and not figure.caption:
            doc.warn(
                Check.IMAGE_WITHOUT_DESCRIPTION,
                "the image {} has no alt text and no caption; add a description to it in the doc",
                Shown(figure.image.filename),
                marks=[figure.image.location],
                about=figure.image.filename,
            )
        elif word := _ANNOUNCING.search(figure.image.alt):
            # A comment, though the code could say the alt text without the word:
            # nothing here edits an image's alt text, and the sentence left may need rewording.
            doc.warn(
                Check.ALT_TEXT_SAYS_IMAGE,
                "the alt text of image {} says {}, which a screen reader already says;"
                " give the image alt text without it in the doc (right-click, Alt text)",
                Shown(figure.image.filename),
                Shown(word.group()),
                marks=[figure.image.location],
                about=figure.image.filename,
            )


CHART_FLATNESS = 0.75
"""How flat a raster has to be, by `Document.image_flatness`, to look like a chart.

From every picture in the publications in `site/` when this was written:
photographs and photo illustrations came to 0.18 at most, ETA's own to 0.05,
and screenshots of maps and drawings to 0.6 at most.
Charts and other flat graphics came to 0.97 or more as PNGs, ETA's one chart among them,
and to 0.79 or more as JPEGs, whose compression spreads each flat color over many near ones.
So a flat graphic credited to ETA, like a sign, is warned about too, and should be an SVG as well.
"""


def check_charts(doc: Document) -> None:
    """Warn about ETA's chart that publishes as a raster, with no `SVG:` line by it,
    and not drawn from the sheet it is linked from.

    ETA draws its charts as SVGs, which stay sharp at any size, carry their own description,
    and get the logo and a dark mode drawn into them,
    so one pasted with no `SVG:` line is almost always one whose line was forgotten.
    ETA's is one credited to ETA, or credited to nobody:
    a chart someone else drew says so, and one with no credit is most likely ETA's own,
    often with ETA's logo drawn into it, which `_check_figures` asks to be credited too.
    After the images, since only the pixels say whether a picture looks like a chart.
    """
    for figure in doc.figures:
        image = figure.image
        flatness = doc.image_flatness.get(image.object_id)
        drawn = image.vector is not None or image.plot is not None
        if drawn or flatness is None or flatness < CHART_FLATNESS:
            continue
        if figure.credit:
            if not credited_to_eta(doc, image):
                continue
            whose = "is credited to ETA"
        else:
            whose = "has no credit, so is taken to be ETA's,"
        doc.warn(
            Check.CHART_WITHOUT_SVG,
            f"the image {{}} {whose} and looks like a chart, but has no {{}} line;"
            " link the chart's SVG on one under it, so the SVG publishes instead of the raster",
            Shown(image.filename),
            Shown("SVG:"),
            marks=[image.location],
            about=image.filename,
        )


def _check_figures(doc: Document) -> None:
    """Every picture is described and attributed, or says which one is not.

    Named by the file it is written as rather than by its Docs object id,
    which nothing in the document shows anybody.
    """
    for block, after in zip_longest(doc.blocks, doc.blocks[1:]):
        if not isinstance(block, Figure) or block.image.object_id == PHOTO:
            continue
        named = Shown(block.image.filename)
        here = block.image.location
        if block.late_assets:
            doc.warn(
                Check.FIGURE_FIELDS_OUT_OF_ORDER,
                "the image {} has asset lines after its caption or credit; move them above both",
                named,
                marks=[_move_figure_assets(block)],
                about=block.image.filename,
            )
        if not block.caption and not block.image.linked_chart:
            doc.warn(
                Check.IMAGE_WITHOUT_CAPTION,
                "the image {} has no caption",
                named,
                marks=[here],
                about=block.image.filename,
            )
        if block.credit:
            continue
        # A label is read only where it is underlined, so an unmarked `Credit:`
        # is the caption when it is the only line under the image, and a
        # paragraph of prose after it otherwise. Either way the image publishes
        # uncredited, with its credit printed under it as something else.
        credit = (
            block.caption
            if starts_with_label(block.caption, CREDIT_LABEL)
            else after.content
            if isinstance(after, Paragraph) and starts_with_label(after.content, CREDIT_LABEL)
            else None
        )
        if credit is not None:
            doc.warn(
                Check.CREDIT_NOT_UNDERLINED,
                "the image {} has a {} line under it that is not read as its credit, "
                "because {} is not underlined; underline it in the doc",
                named,
                Shown("Credit:"),
                Shown("Credit"),
                marks=[_underlined_label(credit)],
                about=block.image.filename,
            )
            check_eta_credit(doc, credit, labelled(credit))
        else:
            doc.warn(
                Check.IMAGE_WITHOUT_CREDIT,
                "the image {} has no {} line",
                named,
                Shown("Credit:"),
                marks=[here],
                about=block.image.filename,
            )


def _move_figure_assets(figure: Figure) -> Mark | Location | None:
    """Move standalone asset paragraphs without rewriting the caption or credit."""
    target = figure.caption_or_credit_start
    anchor = span(figure.late_assets[0][0]) or figure.image.location
    if target is None or anchor is None:
        return anchor
    deletions: list[Replace] = []
    for line, paragraph in figure.late_assets:
        where = span(line)
        if (
            where is None
            or paragraph is None
            or (where.start != paragraph.start or where.end + 1 != paragraph.end)
        ):
            return anchor
        deletions.append(Replace(paragraph, ""))
    lines = [line for line, _ in figure.late_assets]
    # An SVG chip also carries the MIME type the parser uses to validate the asset.
    insert = replacement_from_lines(
        target, lines, link_file_chips=all(is_source_note(labelled(line)) for line in lines)
    )
    if insert is None:
        return anchor
    return Mark(anchor, fix=(*deletions, insert))


def _underlined_label(line: list[Inline]) -> Mark | None:
    """A `Label:` line's label underlined, which is what makes it one."""
    text = plain_text(line)
    start = len(text) - len(text.lstrip())
    end = start + len(text[start : text.index(":", start)].rstrip())
    where = locate(line, start, end)
    return None if where is None else Mark(where, fix=(Underline(where, underline=True),))


def _check_named(doc: Document) -> None:
    """Which pictures the document never said what they are.

    A `Source:` line is what names an image, and the name is the published URL;
    a chart linked from Sheets is named by its title there too.
    Without one the URL is a hash of a Docs object id:
    it says nothing about the picture,
    and it moves if the image is ever replaced.
    A line that names no file, `Image Source` or `SVG: TODO`,
    leaves the image as unnamed as no line at all.

    One warning for all of them rather than one each:
    they are one fix repeated, seventeen times in SAS West.
    """
    unnamed = [block for block in doc.blocks if isinstance(block, Figure) and not block.image.named]
    if not unnamed:
        return
    # One to a line, each with what the publication says the picture is:
    # the difficulty of fixing these is working out which picture
    # `img-6fb0f9c4` is.
    items = [(Shown(block.image.filename), _describe(block)) for block in unnamed]
    are = "is" if len(unnamed) == 1 else "are"
    doc.warn(
        Check.IMAGE_UNNAMED,
        f"{plural(len(unnamed), 'image')} {are} unnamed, so each publishes under a "
        f"hash; give each a {{}} line naming its file:{{}}",
        Shown("Source:"),
        Listed(*items),
        each=(
            "this image is unnamed, so it publishes under a hash; "
            "give it a {} line naming its file:{}",
            (Shown("Source:"), Listed()),
        ),
        marks=[
            Mark(block.image.location, text=item, subject=block.image.filename)
            for block, item in zip(unnamed, items, strict=True)
            if block.image.location is not None
        ],
    )


TRACKING = ("utm_",)
"""Query parameters that say where a link was copied from, not what it points at.

`utm_source`, `utm_medium` and the rest are what an analytics tag looks like,
and they arrive by pasting a link out of somewhere that added them.
The prefix rather than a list of names: they are an open set by design,
and anything beginning `utm_` is one of them whatever follows.
"""


def _check_tracked(doc: Document) -> None:
    """Which sources are cited with an analytics tag still on the URL.

    Left on, it is published as part of the citation, and it says where whoever
    added the link was reading rather than anything about the page. SAS West
    cited a `masstransitmag.com` press release as `?utm_source=chatgpt.com`.

    It also costs the source its archived copy, or nearly:
    nothing had ever captured that URL with the parameter on it,
    because nothing links to it that way. The replay drops tracking parameters
    before it looks, so it found the capture anyway, and the index, which does
    not, had no row for it at all. A build before the replay landed published
    that source as `not archived` with two captures of the page sitting there.

    One warning for all of them, like `_check_named`: it is one fix repeated.
    """
    tracked = [
        source
        for source in doc.sources
        if any(f"?{tag}" in source or f"&{tag}" in source for tag in TRACKING)
    ]
    if not tracked:
        return
    items = [(Shown(_tag(source)), " on ", Shown(source)) for source in tracked]
    carry = "carries" if len(tracked) == 1 else "carry"
    # A mark on each link to each, with the link written without the tag as its fix.
    # An embed's link is its `Video:` line's, and only marked.
    links = _links(doc)
    marks: list[Mark] = []
    for source, item in zip(tracked, items, strict=True):
        for runs, where in links.get(source, []):
            written = runs[0].written_href or source
            untagged = Link(where, _untagged(written))
            marks.append(Mark(where, fix=(untagged,), text=item, subject=source))
        marks += [Mark(where, text=item, subject=source) for where in _embedded(doc, source)]
    doc.warn(
        Check.LINK_TRACKING_TAG,
        f"{plural(len(tracked), 'source')} still {carry} the tag it was copied with; "
        f"take it off the link in the doc:{{}}",
        Listed(*items),
        each=(
            "this source still carries the tag it was copied with; "
            "take it off the link in the doc:{}",
            (Listed(),),
        ),
        marks=marks,
    )


def _links(doc: Document) -> dict[str, list[tuple[list[Text], Location]]]:
    """Every link in what the publication cites, by where it points, with where it is.

    A link split across runs by a change of style is one link, as `_check_url_text` reads it.
    A figure's `Source:` line is left out, as `Document.sources` leaves it out.
    """
    found: dict[str, list[tuple[list[Text], Location]]] = {}
    for runs, where in doc.text_runs():
        if where is Where.SOURCE:
            continue
        for href, linked in groupby(runs, key=_href):
            texts = [run for run in linked if isinstance(run, Text)]
            located = span(list(texts))
            if bool(href) and located is not None:
                found.setdefault(href, []).append((texts, located))
    return found


def _embedded(doc: Document, url: str) -> list[Location]:
    """Where each embed of `url` is."""
    return [embed.location for embed in doc.embeds if embed.url == url and embed.location]


def check_pages(doc: Document) -> None:
    """Which `#page=` citations name a page their PDF does not have.

    Separate from `check`, because the page counts it reads are recorded with
    the archive, and that is read after the document is checked.

    A citation of page 150 of a 6-page PDF cannot open where it says it does,
    and the reader is left on some other page with nothing saying why.
    A PDF nothing has counted yet is left alone:
    there is nothing to check the citation against.

    One warning for all of them, like `_check_named`.
    """
    wrong: list[tuple[Span, ...]] = []
    links = _links(doc)
    marks: list[Mark] = []
    for source in doc.sources:
        page = cited_page(source)
        if page is None:
            continue
        if not page.isdigit() or int(page) < 1:
            item: tuple[Span, ...] = (Shown(source), " names no page")
        else:
            found = doc.archives.get(document_url(source))
            pages = found.pages if found is not None else 0
            if not pages or int(page) <= pages:
                continue
            item = (Shown(source), f" cites page {page} of {plural(pages, 'page')}")
        wrong.append(item)
        marks += [Mark(where, text=item, subject=source) for _, where in links.get(source, [])]
        marks += [Mark(where, text=item, subject=source) for where in _embedded(doc, source)]
    if not wrong:
        return
    cites = "cites" if len(wrong) == 1 else "cite"
    doc.warn(
        Check.PDF_PAGE_OUT_OF_RANGE,
        f"{plural(len(wrong), 'PDF citation')} {cites} a page the PDF does not have:{{}}",
        Listed(*wrong),
        each=("this PDF citation cites a page the PDF does not have:{}", (Listed(),)),
        marks=marks,
    )


BARE_URL = re.compile(r"https?://\S+")

TRAILING = ".,;:!?\"'”’"
"""What ends the sentence a URL sits in rather than the URL."""


def _check_bare_urls(doc: Document) -> None:
    """Which URLs the document typed out without linking.

    Each output treats one differently: the HTML prints it as text, Typst links
    it, and the Markdown leaves it for whatever renders it to guess where it
    ends, which for a DOI like `10.1061/(ASCE)0733-9488(2007)133:4(242)` is a
    guess. Nor is it a source, so it is never archived or listed. Linked in
    the document, it is all of those and the same in every output.

    Read off runs of unlinked text only, joined between links, so a URL split
    across two runs by a change of style is still one URL, and the text of a
    link that happens to be its own address is not bare.

    One warning for all of them, like `_check_tracked`.
    """
    bare: list[str] = []
    marks: list[Mark] = []
    for runs, _ in doc.text_runs():
        stretch: list[Inline] = []
        for run in [*runs, None]:
            if isinstance(run, Text) and not bool(run.href):
                stretch.append(run)
                continue
            # Each linked to itself where it is, which is what the warning asks for.
            for start, url in _bare(plain_text(stretch)):
                bare.append(url)
                where = locate(stretch, start, start + len(url))
                if where is not None:
                    marks.append(
                        Mark(where, fix=(Link(where, url),), text=(Shown(url),), subject=url)
                    )
            stretch = []
    if not bare:
        return
    listed = Listed(*((Shown(url),) for url in bare))
    doc.warn(
        Check.URL_NOT_LINKED,
        f"{plural(len(bare), 'URL')} typed out but not linked; "
        f"link {'it' if len(bare) == 1 else 'each'} in the doc:{{}}",
        listed,
        each=("this URL is typed out but not linked; link it in the doc:{}", (Listed(),)),
        marks=marks,
    )


URL_TEXT = re.compile(r"(https?://|www\.)", re.IGNORECASE)


def _check_url_text(doc: Document) -> None:
    """Which links show their own address rather than words.

    A link is written as text that says what it is, `the 2025 ridership
    figures`, and the address is what clicking it is for. Shown as the URL it
    is a string to read past, and a long one runs across the column.

    A link split across runs by a change of style is one link, so runs are
    taken together while they share an address.

    One warning for all of them, like `_check_tracked`.
    """
    shown: list[str] = []
    marks: list[Mark] = []
    for runs, _ in doc.text_runs():
        for href, linked in groupby(runs, key=_href):
            if not bool(href):
                continue
            texts: list[Inline] = [run for run in linked if isinstance(run, Text)]
            text = plain_text(texts).strip()
            if URL_TEXT.match(text):
                shown.append(text)
                where = span(texts)
                if where is not None:
                    marks.append(Mark(where, text=(Shown(text),), subject=text))
    if not shown:
        return
    listed = Listed(*((Shown(text),) for text in shown))
    one = len(shown) == 1
    doc.warn(
        Check.LINK_TEXT_IS_URL,
        f"{plural(len(shown), 'link')} {'shows its' if one else 'show their'} URL as "
        f"{'its' if one else 'their'} text; give {'it' if one else 'each'} words in the doc:{{}}",
        listed,
        each=("this link shows its URL as its text; give it words in the doc:{}", (Listed(),)),
        marks=marks,
    )


def _check_italic_sections(doc: Document) -> None:
    """Which sections the document names in italics rather than linking.

    The build links each by its name, so it is published as it would be linked in Docs,
    until the heading or the name is reworded and the two no longer match,
    and nobody reading the document can click it.

    A chart named in italics is left alone, since Docs cannot link to one,
    and so is a heading, where the name in italics is most likely its own.

    One warning for all of them, like `_check_tracked`.
    """
    named: list[str] = []
    marks: list[Mark] = []
    for runs, place in doc.text_runs():
        if place is Where.HEADING:
            continue
        for heading_id, linked in groupby(runs, key=_italic_heading_id):
            if not heading_id:
                continue
            texts = list(linked)
            text = plain_text(texts)
            name = text.strip()
            named.append(name)
            # Without any space around the name that is in italics too.
            start = text.index(name)
            where = locate(texts, start, start + len(name))
            if where is not None:
                fix = (HeadingLink(where, heading_id),)
                marks.append(Mark(where, fix=fix, text=(Shown(name),), subject=name))
    if not named:
        return
    doc.warn(
        Check.SECTION_NAMED_IN_ITALICS,
        f"{plural(len(named), 'section')} named in italics rather than linked; "
        f"link {'it' if len(named) == 1 else 'each'} to its heading in the doc, "
        "without the italics:{}",
        Listed(*((Shown(name),) for name in named)),
        each=(
            "this names a section in italics rather than linking it; "
            "link it to its heading in the doc, without the italics:{}",
            (Listed(),),
        ),
        marks=marks,
    )


def _italic_heading_id(run: Inline) -> str:
    return run.italic_heading_id if isinstance(run, Text) else ""


def _href(run: Inline) -> str | None:
    return run.href if isinstance(run, Text) else None


def _bare(text: str) -> list[tuple[int, str]]:
    """The URLs in `text`, without the punctuation of the sentence around them,
    each with where in `text` it starts.

    A `)` is the URL's own while it closes a `(` inside it, as the DOIs' do.
    """
    found: list[tuple[int, str]] = []
    for match in BARE_URL.finditer(text):
        url = match.group().rstrip(TRAILING)
        while url.endswith(")") and url.count(")") > url.count("("):
            url = url[:-1].rstrip(TRAILING)
        found.append((match.start(), url))
    return found


def _untagged(url: str) -> str:
    """`url` without the tracking parameters `_tag` names, and otherwise as it is."""
    base, question, rest = url.partition("?")
    if not question:
        return url
    query, hash_, fragment = rest.partition("#")
    kept = [part for part in query.split("&") if not any(part.startswith(t) for t in TRACKING)]
    return f"{base}{'?' if kept else ''}{'&'.join(kept)}{hash_}{fragment}"


def _tag(source: str) -> str:
    """The tracking parameters on `source`, for saying which to take off."""
    query = source.partition("?")[2].partition("#")[0]
    return "&".join(
        part for part in query.split("&") if any(part.startswith(tag) for tag in TRACKING)
    )


DESCRIPTION_LIMIT = 70
"""How much of a caption is enough to tell one picture from another."""


def _describe(block: Figure) -> str:
    """What the publication says this picture is, for telling it from the others.

    The caption, because that is what a reader is told the picture is.
    Its alt text where there is no caption,
    which is what a reader who cannot see it is told instead.
    """
    description = plain_text(block.caption).strip() or block.image.alt.strip()
    if not description:
        return ""
    if len(description) > DESCRIPTION_LIMIT:
        description = description[:DESCRIPTION_LIMIT].rstrip() + "..."
    return f": {description}"


def _check_review(doc: Document) -> None:
    """Nothing is published with the editing still going on in it.

    A build resolves suggestions away and never sees comments,
    so what publishes from a document under review looks finished
    and is a snapshot of an argument nobody has finished having.

    Both counts are this tab's: the document these publications live in has eight
    tabs and 46 comments open across them, against three on the one that
    publishes, so a count for the file would be a number nobody could act on.
    """
    # A preview with them accepted is a build asked to show them,
    # and says nothing about them that the person asking does not know.
    if doc.open_suggestions and not doc.suggestions_accepted:
        doc.warn(
            Check.OPEN_SUGGESTIONS,
            f"{plural(doc.open_suggestions, 'suggestion')} still open on this tab; "
            "the build publishes the document without them, as it reads today",
        )
    if doc.open_comments:
        doc.warn(
            Check.OPEN_COMMENTS,
            f"{plural(doc.open_comments, 'comment thread')} still open on this tab",
        )


def plural(count: int, thing: str) -> str:
    return f"{count} {thing}" if count == 1 else f"{count} {thing}s"
