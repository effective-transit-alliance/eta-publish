"""How a publication is written, as distinct from what it says.

`parse.py` warns about what it could not read and `checks.py` about what a
publication has not got. These read prose that parsed cleanly and is complete,
and say it is spelled against the house style: the same sentence,
set the way every other publication sets it.

Each is a fix in the document rather than in the build,
so each is a warning on the document like the others,
and none of them rewrites anything on the way out.
Spelling the publications alike is the writer's, so the build says where to look
rather than quietly making the publications agree.
"""

import re
from bisect import bisect_left
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from typing import Literal

from .check_names import Check
from .nodes import (
    SPACE,
    Document,
    FootnoteRef,
    Highlighted,
    Inline,
    Location,
    Mark,
    Replace,
    Shown,
    Text,
    locate,
    plain_text,
    utf16_length,
)
from .parse import clipped, labelled

CONTEXT = 30
"""How much of the line to show on either side of what is being warned about.

Enough to find the sentence in a document of several thousand words,
and not so much that a warning about two spaces is a paragraph.
"""


def _before(text: str, start: int) -> str:
    """What runs up to `start`, with enough of it to be found by eye."""
    lead = "..." if start > CONTEXT else ""
    return lead + text[max(0, start - CONTEXT) : start]


def _after(text: str, end: int) -> str:
    """What follows `end`, with enough of it to be found by eye."""
    trail = "..." if end + CONTEXT < len(text) else ""
    return text[end : end + CONTEXT] + trail


def _excerpt(text: str, start: int, end: int) -> str:
    """`text[start:end]` with enough either side of it to be found by eye."""
    return f"{_before(text, start)}{text[start:end]}{_after(text, end)}"


def _around(text: str, start: int, end: int) -> str:
    """`text[start:end]` with the whole of each word it touches.

    What a finding is about where it is itself too little to tell one from another,
    such as a gap or an apostrophe.
    """
    first = start
    while first and not text[first - 1].isspace():
        first -= 1
    last = end
    while last < len(text) and not text[last].isspace():
        last += 1
    return text[first:last]


PREFIX = "style: "
"""What every warning here opens with.

A document's warnings are one list, and the rest of that list is something
the build could not do: a missing field, an unnamed image, a line nothing
read. These are things it did, correctly, that somebody may still want to
write differently, and a reader sorting the list by what to fix first
should be able to tell the two apart without reading to the end of the line.
"""


def _warn(
    doc: Document,
    check: Check,
    template: str,
    *values: Shown | Highlighted,
    marks: Iterable[Mark | None] = (),
) -> None:
    """Warn about how something is written, said as one of these rather than
    as one of the document's other warnings."""
    doc.warn(check, PREFIX + template, *values, marks=marks)


def _kind(char: str) -> str:
    """What a character is part of a piece as: a number, a word, or nothing but itself."""
    if char.isdigit():
        return "number"
    return "word" if char.isalpha() else ""


def _pieces(text: str) -> list[str]:
    """`text` in pieces to compare by: each run of digits, each run of letters,
    and every other character alone.

    A number is one piece however many digits it has and a word is one however
    many letters, so what two spellings share is a whole number or a whole word,
    never half of one: `feet` and `ft` share nothing, though both end in `t`.
    """
    pieces: list[str] = []
    for char in text:
        if pieces and _kind(char) and _kind(char) == _kind(pieces[-1][0]):
            pieces[-1] += char
        else:
            pieces.append(char)
    return pieces


def _edits(old: str, new: str) -> list[tuple[int, int, str]]:
    """What of `old` becoming `new` is changed, one edit for each stretch:
    where it starts and ends in `old`, and what is put there.

    The pieces of the two, compared by `SequenceMatcher`, which takes the longest
    run of pieces they share and then does the same either side of it. That is not
    always the fewest edits, but these are a handful of pieces, where it is,
    and what it leaves is whole numbers and words and the spaces between them.
    A stretch with nothing of `old` in it is an insertion, where `start == end`.
    Nothing at all where `new` is `old`.
    """
    before = _pieces(old)
    after = _pieces(new)
    at = [0]
    for piece in before:
        at.append(at[-1] + len(piece))
    return [
        (at[i1], at[i2], "".join(after[j1:j2]))
        for tag, i1, i2, j1, j2 in SequenceMatcher(
            None, before, after, autojunk=False
        ).get_opcodes()
        if tag != "equal"
    ]


@dataclass(frozen=True)
class Prose:
    """One run of the document's own words: what it says, and the inlines it is read from.

    Every check reads `text` and says where in it a finding is,
    and the inlines are how that is mapped back to where it is in the document.
    """

    text: str
    inlines: list[Inline] = field(default_factory=list)
    """What `text` is read from, or none where it is not from the document."""

    at: int = 0
    """Where `text` starts in `plain_text(inlines)`."""

    def mark(
        self, start: int, end: int, subject: str, replacement: str | None = None
    ) -> Mark | None:
        """A mark on `text[start:end]`, with `replacement` in its place as the fix.

        `None` where the run has no location to put one at.

        A suggestion is only for what changes: the numbers and words the finding
        and its replacement share are left out of it, one `Replace` for each stretch
        between them. `137 feet` for `137 ft` replaces `feet` alone, and the number
        keeps whatever the document set it in, and a dash spaced on both sides
        loses just the two spaces, as two edits, and keeps the dash.
        The mark runs from the start of the first of them to the end of the last,
        and each is exactly what it replaces,
        so what is under it is what Docs strikes through.

        Each of them has to be typed text. `plain_text` leaves out a Shift+Enter,
        a footnote reference, and a picture, so a stretch with one inside runs over it
        in the document, and a smart chip shows its name but is one unit, so a stretch
        touching one is the whole chip: a replacement over either would delete what
        the text does not say is there. What is left alone, between the edits,
        is never deleted, so one there is no reason to withhold the suggestion.

        Otherwise, and where there is no `replacement` because the check does not
        know what to write, it is a comment on the whole finding.

        `subject` is what the finding is about, which is what its key is made of:
        the whole text being fixed, with whitespace run together and clipped
        like a quoted line, whatever part of it is replaced.
        """
        whole = locate(self.inlines, self.at + start, self.at + end)
        if whole is None:
            return None
        subject = clipped(" ".join(subject.split()))
        if replacement is not None:
            fix = self._fix(start, end, replacement)
            if fix:
                return Mark(fix[0].location.through(fix[-1].location), fix, subject=subject)
        return Mark(whole, subject=subject)

    def moved_back(self, start: int, end: int, moved: str, subject: str) -> Mark | None:
        """A mark on `text[start:end]`, struck out, with `moved` put back in front of
        whatever sits at `start` without being text, such as a footnote reference.

        The point before it is the end of the character before `start`,
        so the insertion lands on that side of what is between them.
        A comment on the whole finding where either half is not typed text,
        as `mark` makes one. Nothing is inserted where `moved` is empty.
        """
        whole = locate(self.inlines, self.at + start, self.at + end)
        if whole is None:
            return None
        subject = clipped(" ".join(subject.split()))
        before = self._where(start, start, start - 1)
        struck = self._where(start, end, start)
        if before is None or struck is None:
            return Mark(whole, subject=subject)
        moves = (Replace(before, moved),) if moved else ()
        fix = (*moves, Replace(struck, ""))
        return Mark(before.through(struck), fix, subject=subject)

    def _fix(self, start: int, end: int, replacement: str) -> tuple[Replace, ...]:
        """The edits that make `text[start:end]` the `replacement`, or none
        where there is a stretch of them that is not typed text, or none to make."""
        fix: list[Replace] = []
        for first, last, new in _edits(self.text[start:end], replacement):
            where = self._where(start + first, start + last, start)
            if where is None:
                return ()
            fix.append(Replace(where, new))
        return tuple(fix)

    def _where(self, first: int, last: int, start: int) -> Location | None:
        """Where `text[first:last]` is, if all of it is typed text, or `None`.

        An empty stretch is an insertion, a point between two characters of
        the finding, which starts at `start`: after the one before it, or before the first
        one where it is at the very start. It is the neighbour that has to be typed,
        and the point is its edge, so it is in the run it is beside and on the
        side of a Shift+Enter that the finding's own characters are.
        """
        if first < last:
            where = locate(self.inlines, self.at + first, self.at + last)
            return where if where is not None and self._typed(first, last) else None
        after = first == start
        neighbour = (first, first + 1) if after else (first - 1, first)
        beside = locate(self.inlines, self.at + neighbour[0], self.at + neighbour[1])
        if beside is None or not self._typed(*neighbour):
            return None
        point = beside.start if after else beside.end
        return replace(beside, start=point, end=point)

    def _typed(self, start: int, end: int) -> bool:
        """Whether `text[start:end]` is all text typed into the document, and nothing between."""
        start += self.at
        end += self.at
        offset = 0
        touched = False
        between = False
        for node in self.inlines:
            if not isinstance(node, Text):
                between = touched
                continue
            first, offset = offset, offset + len(node.text)
            if offset <= start or not node.text:
                continue
            if first >= end:
                break
            # Docs counts a chip as one unit, though its name is longer.
            if node.location is None or node.location.end - node.location.start != utf16_length(
                node.text
            ):
                return False
            if between:
                return False
            touched = True
        return touched


def _prose(doc: Document) -> Iterator[Prose]:
    """Every run of the document's own words, as one `Prose` each.

    Footnotes included. They carry the publication's own prose as often as they
    carry a citation, and a citation copied from where it was published is
    published here too, under this publication's name and in its house style.

    The header is read alongside the body rather than left out of this.
    `text_runs` walks the blocks, and the header was consumed before those
    existed, so a `Short:` or `SEO Description:` written against the style
    would otherwise be the one piece of prose nothing here reads,
    and it is the piece that publishes as what a search result shows.
    The subtitle is taken out of the blocks the same way, so it is read here too.

    A header value is read from the lines it was written on, not from `meta`,
    where a value wrapped onto a second line is the two joined with a space:
    the joined string has no one place in the document, and a line has.
    A finding that would run from the end of one line into the start of the next,
    such as a number and the unit after it, is not seen.
    """
    # Not `meta`, which for a board meeting holds a summary nobody wrote.
    for written in doc.header_lines.values():
        for number, line in enumerate(written.lines):
            yield _header_value(list(line), keyed=not number)
    yield Prose(plain_text(doc.subtitle), doc.subtitle)
    for run, _ in doc.text_runs():
        yield Prose(plain_text(run), run)


def _header_value(line: list[Inline], *, keyed: bool) -> Prose:
    """What a line of the header says, without its `Key:` and the spaces around the value.

    The same text `meta` holds for a value written on one line,
    read from the inlines so that where it starts in them is known.
    `keyed` is whether the line opens with its `Key:`:
    the first line of a value does, and one wrapped onto from it does not.
    """
    written = plain_text(line)
    start = labelled(line).mark_at + 1 if keyed else 0
    value = written[start:]
    return Prose(value.strip(), line, start + len(value) - len(value.lstrip()))


def style(doc: Document) -> None:
    """Warn about every line written against the house style."""
    for prose in _prose(doc):
        text = prose.text
        _check_spacing(doc, prose)
        _check_dash_spacing(doc, prose)
        _check_ranges(doc, prose)
        _check_dash_kinds(doc, prose)
        _check_double_hyphens(doc, prose)
        _check_oxford_commas(doc, prose)
        _check_apostrophes(doc, prose)
        _check_organization_name(doc, prose)
        _check_street_names(doc, prose)
        measurements = list(_measurements(text))
        _check_units(doc, prose, measurements)
        _check_hyphenated_units(doc, prose, measurements)
        _check_spelled_out_symbols(doc, prose)
        _check_footnotes_before_punctuation(doc, prose)


GAP = re.compile(r"(?<=\S)(?P<gap>  +)(?=\S)")
"""Two or more spaces with a word either side of them.

A word either side because a run at the start or the end of a line
is indentation or something left trailing, which is neither of the two
mistakes here and would be described wrongly by both.
"""

ENDS_A_SENTENCE = re.compile(r"""[.!?]["'”’)\]]*$""")
"""What comes before a gap that separates two sentences.

The terminator and whatever closes the quote or bracket around it.
The closers are `sentences.py`'s, because the two are answering the same
question about the same prose: `separately).  This` ends a sentence,
and the paren is not what the spaces come after.
"""


def _check_spacing(doc: Document, prose: Prose) -> None:
    """A gap of more than one space, described by what sits either side of it.

    Between sentences it is the typewriter habit, and mid-clause it is a
    slipped finger: the same characters, but one is how somebody was taught
    to type and the other is a typo, so they are not one warning.

    Neither is visible anywhere somebody would catch it.
    The doc shows one space either way, HTML collapses the run, and
    Squarespace never sees it, so nothing downstream publications either one
    and the Markdown archive keeps both forever.
    """
    text = prose.text
    for match in GAP.finditer(text):
        gap = match.group("gap")
        start, end = match.span("gap")
        drawn = Highlighted(_before(text, start), SPACE * len(gap), _after(text, end))
        # The gap, and the one space it should be, with the words either side
        # as its subject: spaces say nothing, and how many there are is no key.
        mark = prose.mark(start, end, _around(text, start, end), " ")
        if ENDS_A_SENTENCE.search(text[: match.start("gap")]):
            _warn(
                doc,
                Check.EXTRA_SPACE_AFTER_SENTENCE,
                f"a sentence should end with 1 space, not {len(gap)}: {{}}",
                drawn,
                marks=[mark],
            )
        else:
            _warn(
                doc,
                Check.EXTRA_SPACE_BETWEEN_WORDS,
                f"two words should be separated by 1 space, not {len(gap)}: {{}}",
                drawn,
                marks=[mark],
            )


DASHES = "—–"
"""The two dashes that set a phrase off, em and en.

Not the hyphen: `pipe-jacking` is one word and `10-15` is somebody
reaching for an en dash, which is a different thing to say about a line.
"""

SPACED_DASH = re.compile(rf"(?: +(?P<before>[{DASHES}]) *|(?P<after>[{DASHES}]) +)")
"""A dash with spaces on one side of it or both, taken as one match with them."""

DASH_NAMES = {"\u2014": "an em dash", "\u2013": "an en dash"}


def _check_dash_spacing(doc: Document, prose: Prose) -> None:
    """A dash with a space on either side of it, where the house style has none.

    The publications already write it closed up, in every one of the fourteen
    dashes SAS West and IBX have between them. A spaced one arrives by pasting
    from somewhere that sets them open, and the one paragraph set the other way
    is visible on the page next to the rest.
    """
    text = prose.text
    for match in SPACED_DASH.finditer(text):
        dash = match.group("before") or match.group("after")
        start, end = match.span()
        # The wrong dash altogether, which `_check_dash_kinds` says,
        # spaces included, so the fix it gives is the whole fix.
        if _wrong_dash(text, start, end, dash):
            continue
        # The spaces drawn, as for a gap: quoted as spaces, they are invisible.
        drawn = match.group().replace(" ", SPACE)
        _warn(
            doc,
            Check.SPACED_DASH,
            f"{DASH_NAMES[dash]} should not have spaces: {{}}",
            Highlighted(_before(text, start), drawn, _after(text, end)),
            # The dash and its spaces, closed up to the dash alone.
            marks=[prose.mark(start, end, _around(text, start, end), dash)],
        )


COMPASS = frozenset({"north", "south", "east", "west"})
"""Words an en dash joins as a pair, `north–south`, rather than a phrase set off.

The one connection between two lowercase words that transit writing makes
often enough to name: a line or a corridor's direction.
"""


def _dashes_between(text: str) -> Iterator[tuple[int, int, str]]:
    """Each dash with a word on either side of it, with the spaces around it.

    Yields where the dash and its spaces start and end, and the dash.
    Found with `str.find` rather than a regex, so that two dashes sharing the
    one word between them, `one – two – three`, are each found:
    a regex match takes the word after the first dash with it,
    and the next match starts after that word, past the second dash's word before.
    """
    dashes: list[int] = []
    for dash in DASHES:
        at = text.find(dash)
        while at >= 0:
            dashes.append(at)
            at = text.find(dash, at + 1)
    for at in sorted(dashes):
        start = at
        while start > 0 and text[start - 1] == " ":
            start -= 1
        end = at + 1
        while end < len(text) and text[end] == " ":
            end += 1
        if (
            start > 0
            and end < len(text)
            and not text[start - 1].isspace()
            and not text[end].isspace()
        ):
            yield start, end, text[at]


EM_DASH = "—"
EN_DASH = "–"


def _wrong_dash(text: str, start: int, end: int, dash: str) -> bool:
    """Whether `dash`, spanning `text[start:end]` with its spaces, is the wrong one.

    An em dash between two numbers is a range, which takes an en dash.
    An en dash with spaces around it, between anything but two numbers,
    is a phrase set off, which takes an em dash: the spaced en dash is how
    British and European typesetting sets the same thing.
    Closed up between two lowercase words, `platform–one of which`,
    it is the same mistake with the spaces taken out, since a lowercase
    connection, `cost–benefit`, is rare outside `COMPASS`.
    `New York–based`, `pre–Civil War`, and `Hoboken–Newark` all have
    a capital in a word on one side, so they are left alone.
    """
    # `_dashes_between` found a word on either side, right up against the spaces.
    numbers = text[start - 1].isdigit() and text[end].isdigit()
    if dash == EM_DASH:
        return numbers
    if numbers:
        return False
    if text[start:end] != dash:
        return True
    word_start = start
    while word_start > 0 and not text[word_start - 1].isspace():
        word_start -= 1
    word_end = end
    while word_end < len(text) and not text[word_end].isspace():
        word_end += 1
    before = text[word_start:start].strip("\"'“”‘’([*_")
    after = text[end:word_end].strip("\"'“”‘’)].,;:!?*_")
    return before.islower() and after.islower() and not {before.lower(), after.lower()} <= COMPASS


def _check_dash_kinds(doc: Document, prose: Prose) -> None:
    """An em dash where the house style has an en dash, or the other way around.

    The two are one key apart on most keyboards and look alike in the doc,
    and pasted text brings whichever dash the site it came from sets.
    """
    text = prose.text
    for start, end, dash in _dashes_between(text):
        if not _wrong_dash(text, start, end, dash):
            continue
        spaced = text[start:end] != dash
        spaces = ", with no spaces," if spaced else ","
        drawn = text[start:end].replace(" ", SPACE)
        highlighted = Highlighted(_before(text, start), drawn, _after(text, end))
        right = EN_DASH if dash == EM_DASH else EM_DASH
        # The dash and any spaces around it, as the right dash closed up,
        # with the words either side as its subject.
        marks = [prose.mark(start, end, _around(text, start, end), right)]
        if dash == EM_DASH:
            _warn(
                doc,
                Check.EM_DASH_IN_RANGE,
                f"a range should use an en dash, {{}}{spaces} not an em dash: {{}}",
                Shown(EN_DASH),
                highlighted,
                marks=marks,
            )
        else:
            _warn(
                doc,
                Check.EN_DASH_SETTING_OFF_PHRASE,
                f"a dash setting off a phrase should be an em dash, {{}}{spaces} "
                "not an en dash: {}",
                Shown(EM_DASH),
                highlighted,
                marks=marks,
            )


DOUBLE_HYPHEN = re.compile(r"(?<!-) *--(?!-) *")
"""Two hyphens standing in for a dash, as typed where no dash is to hand,
with whatever spaces were typed around them."""


def _check_double_hyphens(doc: Document, prose: Prose) -> None:
    """Two hyphens where the house style has an em dash.

    Spaced or closed up, it is set on the page as two hyphens rather than a dash.
    """
    text = prose.text
    for match in DOUBLE_HYPHEN.finditer(text):
        start, end = match.span()
        hyphens = text.index("--", start)
        # A URL, whose hyphens are part of an address.
        token_start = max(text.rfind(" ", 0, hyphens), text.rfind("\n", 0, hyphens)) + 1
        token_end = min(
            (i for i in (text.find(" ", hyphens), text.find("\n", hyphens)) if i >= 0),
            default=len(text),
        )
        if "/" in text[token_start:token_end]:
            continue
        # A command-line flag, `--offline`, which starts a word rather than joining two.
        if token_start == hyphens and text[hyphens + 2 : hyphens + 3].isalpha():
            continue
        _warn(
            doc,
            Check.DOUBLE_HYPHEN_DASH,
            "a dash should be an em dash, {}, with no spaces, not `--`: {}",
            Shown(EM_DASH),
            Highlighted(_before(text, start), match.group().replace(" ", SPACE), _after(text, end)),
            # The hyphens and their spaces, as an em dash closed up.
            marks=[prose.mark(start, end, _around(text, start, end), EM_DASH)],
        )


RANGE = re.compile(
    r"(?<![\w/.#=\-\u2013])\d+(?:[.,]\d+)?(?P<hyphen>-)\d+(?:[.,]\d+)?(?![\w/\-\u2013])"
)
"""Two numbers joined by a hyphen, which is a range and takes an en dash: `10–15`.

Not where the run goes on, as in a date, `2024-05-01`, or a phone number,
nor inside a URL or a code, which have letters, slashes, or dots at their edges.
"""


STREETS_AFTER = re.compile(r" (?:Sts|Avs)\b")
"""What follows the numbers in a station named for a span of streets, `47-50 Sts`."""


def _check_ranges(doc: Document, prose: Prose) -> None:
    """A hyphen between two numbers, where the house style has an en dash.

    Docs does not turn one into the other as it does a quote,
    and the two look alike enough to slip past anyone reading the doc.
    """
    text = prose.text
    for match in RANGE.finditer(text):
        start, end = match.span("hyphen")
        # A station named for the streets it spans, as the MTA writes it:
        # `47-50 Sts`, with a hyphen, in its own station names.
        if STREETS_AFTER.match(text, match.end()):
            continue
        # A URL or a DOI, whose numbers are an address rather than a range.
        token_start = max(text.rfind(" ", 0, start), text.rfind("\n", 0, start)) + 1
        token_end = min(
            (i for i in (text.find(" ", end), text.find("\n", end)) if i >= 0), default=len(text)
        )
        if "/" in text[token_start:token_end]:
            continue
        _warn(
            doc,
            Check.HYPHEN_IN_RANGE,
            "a range should use an en dash, {}, not a hyphen: {}",
            Shown("\u2013"),
            Highlighted(_before(text, start), "-", _after(text, end)),
            # The hyphen alone, with the whole range as what it is about.
            marks=[prose.mark(start, end, match.group(), "\u2013")],
        )


LIST_OF_THREE = re.compile(
    r"(?<![\w’'-])(?P<first>[\w’'-]+), (?P<middle>[\w’'-]+) (?P<conjunction>and|or) "
    r"(?P<last>[\w’'-]+)"
)
"""Three one-word items with no comma before the `and` or `or`: `lift, ramp or stairs`.

A regex rather than string methods because it is three words in a shape,
each of which `_check_oxford_commas` then needs by name.
One word each, since a comma before a longer phrase is as often
a clause ending, `With the increased frequency, frequent and reliable transfers`,
as a list starting, and only the words around it tell the two apart.
"""

OPENS_A_LIST = frozenset(
    {
        *("a", "an", "the", "this", "these", "those", "its", "their", "his", "her"),
        *("our", "your", "my", "any", "some", "no", "every", "each", "all", "both"),
        *("either", "neither", "more", "fewer", "less", "many", "few"),
    }
)
"""Words that come right before a list's first item, `an elevator, lift or ramp`."""

PREPOSITIONS = frozenset(
    {
        *("of", "with", "by", "for", "from", "like", "as", "in", "on", "at", "to"),
        *("into", "about", "than", "including", "between", "among", "without", "via"),
    }
)
"""Words that open a list too, `between Boston, Providence and New York`,
except as a sentence's first word, where they open a phrase the comma closes:
`In contrast, France and Italy`."""

ENDS_A_SENTENCE_BEFORE = "\".!?“‘'"
"""What sits right before a sentence's first word, after any space."""


Case = Literal["digit", "capital", "lowercase"]
"""Which of a digit, a capital, or a lowercase letter a word starts with."""


def _case(word: str) -> Case:
    """Which of a digit, a capital, or a lowercase letter `word` starts with."""
    if word[0].isdigit():
        return "digit"
    return "capital" if word[0].isupper() else "lowercase"


def _words_before(text: str, start: int) -> list[str]:
    """The two words before `text[start]`, nearest first, or fewer at the start.

    Walked back one character at a time rather than split from everything
    before `start`, which would read the whole line again for every list in it.
    """
    words: list[str] = []
    end = start
    while len(words) < 2:
        while end > 0 and text[end - 1].isspace():
            end -= 1
        if end == 0:
            break
        begin = end
        while begin > 0 and not text[begin - 1].isspace():
            begin -= 1
        words.append(text[begin:end])
        end = begin
    return words


def _quotes(text: str) -> list[int]:
    """Where each double quote in `text` is, in order, for `_quoted` to look up."""
    quotes: list[int] = []
    for mark in '"“”':
        quote = text.find(mark)
        while quote >= 0:
            quotes.append(quote)
            quote = text.find(mark, quote + 1)
    return sorted(quotes)


def _quoted(text: str, quotes: list[int], start: int) -> bool:
    """Whether `text[start]` is inside a double quote opened before it.

    The last double quote before it decides: `“` opens and `”` closes,
    and a straight `"` opens after a space, a bracket, or the start of the line,
    and closes anywhere else. Single quotes are left out,
    since one is as often an apostrophe.
    `quotes` is `_quotes(text)`, found once for the whole line
    rather than searched back for again before every list in it.
    """
    before = bisect_left(quotes, start)
    if before == 0:
        return False
    quote = quotes[before - 1]
    mark = text[quote]
    if mark == '"':
        return quote == 0 or text[quote - 1].isspace() or text[quote - 1] in "([{"
    return mark == "“"


def _check_oxford_commas(doc: Document, prose: Prose) -> None:
    """A list of three with no comma before its `and` or `or`.

    A comma before two words joined by `and` is a list only some of the time,
    so this warns only where the shape leaves little doubt.
    Each item is one word, and the three start alike: all lowercase,
    all capitals, or all digits, the first excused its capital
    at the start of a sentence. `for the MBTA, infill and high platforms`
    and `In contrast, France and Italy` are a phrase closed by the comma
    and two things joined, and the change of case says so.
    The first item comes at the start of a sentence or after a word that
    opens a list: `an elevator, lift or ramp`, but not
    `relative to manual operation, trains and stations can be smaller`.
    """
    text = prose.text
    quotes = _quotes(text)
    for match in LIST_OF_THREE.finditer(text):
        # A quotation is set as its source wrote it, house style or not.
        if _quoted(text, quotes, match.start()):
            continue
        words = _words_before(text, match.start())
        starts_sentence = not words or words[0][-1] in ENDS_A_SENTENCE_BEFORE
        previous = words[0].lower() if words else ""
        previous_starts = len(words) < 2 or words[1][-1] in ENDS_A_SENTENCE_BEFORE
        opened = (
            starts_sentence
            or previous in OPENS_A_LIST
            or (previous in PREPOSITIONS and not previous_starts)
        )
        if not opened:
            continue
        cases = {_case(match["middle"]), _case(match["last"])}
        if not (starts_sentence and _case(match["first"]) == "capital"):
            cases.add(_case(match["first"]))
        if len(cases) != 1:
            continue
        start, end = match.span()
        middle = match.end("middle")
        _warn(
            doc,
            Check.LIST_WITHOUT_OXFORD_COMMA,
            "a list of three should have a comma before {}: {}",
            Shown(match["conjunction"]),
            Highlighted(_before(text, start), match.group(), _after(text, end)),
            # A comma put in after the second item, with the whole list as its subject.
            marks=[
                prose.mark(start, end, match.group(), f"{text[start:middle]},{text[middle:end]}")
            ],
        )


STRAIGHT_APOSTROPHE = re.compile(r"(?<=\w)'(?=\w)")
"""A straight quote inside a word, which can only be an apostrophe.

Only inside one: `riders'` or `'90s` could as well be a quote opening or closing,
and warning about every quote would bury the apostrophes it is after.
"""


def _check_apostrophes(doc: Document, prose: Prose) -> None:
    """A straight `'` for an apostrophe, where the house style curls it: `’`.

    Docs curls it as it is typed, so a straight one arrives by pasting,
    and sits on the page beside the curled ones around it.
    """
    text = prose.text
    for match in STRAIGHT_APOSTROPHE.finditer(text):
        _warn(
            doc,
            Check.STRAIGHT_APOSTROPHE,
            "an apostrophe should be {}, not {}: {}",
            Shown("\u2019"),
            Shown("'"),
            Highlighted(_before(text, match.start()), match.group(), _after(text, match.end())),
            marks=[
                prose.mark(
                    match.start(),
                    match.end(),
                    _around(text, match.start(), match.end()),
                    "\u2019",
                )
            ],
        )


SPELLED_OUT = "the Effective Transit Alliance"
"""The name written out, which does take an article.

Only the initials go bare, so a line spelling the name out is already right
and this rule has nothing to say about it.
"""

ARTICLED = re.compile(r"\bthe[ \u00a0]+(?=ETA\b)", re.IGNORECASE)
"""An article before the initials, which is what is being warned about.

The initials themselves are left to the sentence: `ETA recommended` and
`ETA members` are how both publications write it, and the only thing wrong with
`the ETA` is the word in front. Case-insensitively, because a sentence
opening `The ETA` is the same mistake as one saying it mid-line.
"""


def _check_organization_name(doc: Document, prose: Prose) -> None:
    """`the ETA`, where the initials are written on their own.

    It is the name rather than a description of one, the way somebody writes
    `NASA said` and not `the NASA said`, and both publications already say
    `ETA recommended` and `ETA members` in the places they say it at all.
    Spelled out it does take the article, which is why this looks only at
    the initials.
    """
    text = prose.text
    for match in ARTICLED.finditer(text):
        _warn(
            doc,
            Check.ETA_WITH_ARTICLE,
            "{} is written {}; it is {} on its own, and {} spelled out: {}",
            Shown("ETA"),
            Shown(text[match.start() : match.end() + len("ETA")]),
            Shown("ETA"),
            Shown(SPELLED_OUT),
            Shown(_excerpt(text, match.start(), match.end() + len("ETA"))),
            # The article and the space after it, struck out; the initials stay.
            marks=[
                prose.mark(
                    match.start(),
                    match.end(),
                    text[match.start() : match.end() + len("ETA")],
                    "",
                )
            ],
        )


EDGES = "\"'“”‘’()[]{}.,;:!?…"
"""What a word is quoted, bracketed or punctuated with at either end.

Stripped before a word is looked up, so `Street.` at the end of a sentence
and `(88.5` inside a spec table are the words they are.
Only the ends: `72,000` and `1.6` are one word each,
and a hyphen is left alone because it joins two.
"""


def _words(text: str) -> list[tuple[str, int]]:
    """Each run of non-space characters, with where it starts.

    A style rule is about words next to each other: a number then its unit,
    a name then its kind of street. Scanning them once and looking each up
    says that directly, where a pattern has to describe what a word looks
    like and then be walked back for every word that looks like one and is not.
    """
    words: list[tuple[str, int]] = []
    position = 0
    for word in text.split():
        start = text.find(word, position)
        words.append((word, start))
        position = start + len(word)
    return words


def _bare(word: str) -> str:
    """`word` without whatever punctuation is around it."""
    return word.strip(EDGES)


def _at(word: str, start: int) -> int:
    """Where the word itself starts, past anything quoting it."""
    return start + len(word) - len(word.lstrip(EDGES))


def _number(word: str) -> str | None:
    """`word` as a number, or `None` where it is not one.

    Commas and points are part of it: `72,000` and `1.6` are each one number.
    """
    bare = _bare(word)
    return bare if bare.replace(",", "").replace(".", "").isdigit() else None


ORDINALS = ("st", "nd", "rd", "th")


def _counted(word: str) -> str | None:
    """A number with its ordinal ending taken off: `125th` is `125`."""
    for ending in ORDINALS:
        if word.endswith(ending) and _number(word[: -len(ending)]) is not None:
            return word[: -len(ending)]
    return None


TYPES = {
    "Street": "St",
    "Avenue": "Av",
    "Ave": "Av",
    "Boulevard": "Blvd",
    "Place": "Pl",
    "Road": "Rd",
    "Drive": "Dr",
    "Lane": "Ln",
    "Parkway": "Pkwy",
    "Turnpike": "Tpke",
    "Square": "Sq",
    "Expressway": "Expy",
    "Highway": "Hwy",
}
"""How the MTA writes each kind of street, and every spelling that is not it.

Its own signs, maps and announcements are where these come from:
`125 St`, `2 Av`, `Queens Blvd`, `Henry Hudson Pkwy`.
A publication is about the system, so it should name a station the way the system
names it, and the reader who goes looking for the sign finds the sign.

Singular only. There is no MTA spelling of `116th and 125th Streets`,
and a rule that invents one would be worse than the one it corrects.

No `Plaza`, which the MTA writes out: `Grand Army Plaza` is the station.
No `Court` either: the station is `Court Sq`, where the court is the name
and the square is the kind, so a rule abbreviating it would rename it.
No `Terrace` either, which is not a kind of street these publications name and
not one the system has a station on.
"""

WRITTEN = frozenset(TYPES.values())
"""The spellings that are already right, which nothing is warned about."""

NUMBERED = {
    "First": "1",
    "Second": "2",
    "Third": "3",
    "Fourth": "4",
    "Fifth": "5",
    "Sixth": "6",
    "Seventh": "7",
    "Eighth": "8",
    "Ninth": "9",
    "Tenth": "10",
    "Eleventh": "11",
    "Twelfth": "12",
}
"""The avenues whose number somebody writes as a word.

The MTA writes the digit: the station on Second Avenue is `2 Av`,
on every sign and in every announcement, so a spelled-out number is
corrected like an ordinal rather than left standing.
"""

PROJECTS = ("Second Avenue Subway", "Second Avenue Stubway")
"""Names of the line, which are not names of the street under it.

The Second Avenue Subway is the MTA's own name for the project, and these
publications say it constantly. The Second Avenue Stubway is what SAS West calls
it for having `only made it three stops`, a joke that is on the project's
name and works only while it keeps it.

The street is `2 Av` and the line along it is one of these,
so each full phrase is left exactly as it is written here,
and a phrase written any other way is corrected towards it
rather than towards the station.
"""


def _spellings() -> dict[str, str]:
    """Every way one of these names gets written, and the name it is.

    The avenue abbreviated, which is the mistake being corrected, and the
    line in lowercase, which is how SAS West writes `subway` twice.
    """
    spellings = {}
    for project in PROJECTS:
        street, _, line = project.rpartition(" ")
        for name in (street, street.replace("Avenue", "Ave")):
            for word in (line, line.lower()):
                spellings[f"{name} {word}"] = project
    return spellings


SPELLED = _spellings()

NOT_A_STREET = ("Rail Road",)
"""Phrases ending in what looks like a kind of street and is not one.

The Long Island Rail Road is a railroad, spelled as two words since 1876,
and `Long Island Rail Rd` is not a thing anybody has ever called it.
"""

COMMON_NOUN = "The"
"""What a name starts with when it is a phrase rather than a street.

`The Wrong Place to Scale Back` is a heading in SAS West, and `Place`,
`Square` and `Drive` are all ordinary words as well as kinds of street.
No street is `The` anything, so this is the one that can be told
apart by reading it.
"""

ELSEWHERE = frozenset({"Nanba Road", "Heping South Street", "Ball Square", "Jersey Avenue"})
"""Streets these publications name that are not in New York.

`Nanba Road` is in Shanghai, `Heping South Street` in Beijing,
`Ball Square` is a Green Line station outside Boston,
and `Jersey Avenue` a Hudson-Bergen Light Rail station in Jersey City, and none
is a street the MTA has a spelling for: restyling them to `Nanba Rd` would be
inventing a name nothing anywhere calls it.
Nothing in the text says which city a street is in,
so a publication naming another one adds it here.
"""

RAILROAD_STATIONS = frozenset({"Hunterspoint Avenue"})
"""Railroad stations whose names spell out the kind of street.

The MTA's `Av` and `St` are the subway's spellings. The Long Island Rail Road
spells its own stations out: its station is `Hunterspoint Avenue`, while the 7's
is `Hunters Point Av`, so restyling the railroad's would name neither.
"""


def _street_name(word: str) -> str | None:
    """`word` as the name of a street, or `None` where it names nothing.

    A number, written as digits or as the word for one, or a capitalized
    word. `Fordham Road` and `125th Street` are named; `the Road` is not.
    """
    if _number(word) is not None or _counted(word) is not None or word in NUMBERED:
        return word
    return word if word[:1].isupper() and word[1:].islower() else None


def _ends_a_phrase(word: str) -> bool:
    """Whether the punctuation after `word` closes what it was part of.

    `Ruling Grade: The Wrong Place` is a heading whose name does not run back
    past the colon, which is what keeps `The` at the front of the phrase that
    is then recognized as no street at all.
    """
    return word.rstrip(EDGES) != word


def _named(words: list[tuple[str, int]], kind: int) -> int:
    """Where the name ending at `kind` starts.

    The run of capitalized words and numbers leading up to the kind of street,
    stopping at whatever punctuation ends a phrase:
    `Henry Hudson Parkway` is named for two of them.
    """
    first = kind
    while (
        first
        and _street_name(_bare(words[first - 1][0])) is not None
        and not _ends_a_phrase(words[first - 1][0])
    ):
        first -= 1
    return first


def _check_street_names(doc: Document, prose: Prose) -> None:
    """A station or a street named some way other than the MTA's.

    The publications are about what the MTA builds, and a reader who goes looking
    for `125th Street` on a map finds `125 St`, which is the sign on the
    platform, the name in the app, and what the announcement says.
    """
    text = prose.text
    words = _words(text)
    for i, (word, _) in enumerate(words):
        kind = _bare(word)
        if kind not in TYPES or not i:
            continue
        last = _street_name(_bare(words[i - 1][0]))
        if last is None:
            continue
        first = _named(words, i)
        phrase = " ".join(_bare(word) for word, _ in words[first : i + 1])
        if (
            phrase in ELSEWHERE
            or phrase in RAILROAD_STATIONS
            or phrase.startswith(f"{COMMON_NOUN} ")
            or phrase.endswith(NOT_A_STREET)
        ):
            continue
        # A spelled-out number or a digit ends the name whatever led up to it:
        # the street in `The Second Avenue Subway` is `Second Avenue`.
        counted = last in NUMBERED or _number(last) is not None or _counted(last) is not None
        name = last if counted else " ".join(_bare(word) for word, _ in words[first:i])
        start = _at(*words[i - 1 if counted else first])
        written = f"{name} {kind}"
        named = _named_project(text, start)
        stop = _at(*words[i]) + len(kind)
        if named is not None:
            # The whole phrase, so the warning is about the name the project
            # has rather than about the two words of it that are a street.
            written, correct = named
            stop = start + len(written)
        else:
            correct = _mta(name, kind)
        if correct == written:
            continue
        # Every warning suggests its fix, a street named in words too,
        # though it may be part of another agency's station, as `Newark Broad Street` is
        # in the saved `level-boarding` draft: a person rejects the suggestion there.
        # The fix replaces the whole of what is marked,
        # so it is right however the words there are spaced or punctuated.
        _warn(
            doc,
            Check.STATION_OR_STREET_NAME,
            "{} should be {}: {}",
            Shown(written),
            Shown(correct),
            Highlighted(_before(text, start), written, _after(text, start + len(written))),
            marks=[prose.mark(start, stop, written, correct)],
        )


def _named_project(text: str, start: int) -> tuple[str, str] | None:
    """The line named at `start`, as it is written there and as it is called."""
    for written, project in SPELLED.items():
        if text.startswith(written, start):
            return written, project
    return None


def _mta(name: str, kind: str) -> str:
    """`name` and `kind` written the way the MTA writes them.

    A number is a digit whether it was written as one or not,
    and it carries no ordinal suffix: `125th Street` and `Second Avenue`
    are `125 St` and `2 Av`.
    """
    return f"{NUMBERED.get(name) or _counted(name) or name} {TYPES[kind]}"


UNITS = {
    "feet": "ft",
    "foot": "ft",
    "inches": "in",
    "inch": "in",
    "meters": "m",
    "meter": "m",
    "metres": "m",
    "metre": "m",
    "kilometers": "km",
    "kilometer": "km",
    "kilometres": "km",
    "kilometre": "km",
    "miles per hour": "mph",
    "minutes": "min",
    "minute": "min",
    "seconds": "sec",
    "second": "sec",
    "pounds": "lb",
    "pound": "lb",
    "lbs": "lb",
    "kilograms": "kg",
    "kilogram": "kg",
    "millimeters": "mm",
    "millimeter": "mm",
    "millimetres": "mm",
    "millimetre": "mm",
    "centimeters": "cm",
    "centimeter": "cm",
    "centimetres": "cm",
    "centimetre": "cm",
    "tonnes": "t",
    "tonne": "t",
    "decibels": "dB",
    "decibel": "dB",
    "hertz": "Hz",
    "volts": "V",
    "volt": "V",
    "kilovolts": "kV",
    "kilovolt": "kV",
    "kilowatts": "kW",
    "kilowatt": "kW",
    "megawatts": "MW",
    "megawatt": "MW",
    "kilometers per hour": "km/h",
    "kilometres per hour": "km/h",
    "kmh": "km/h",
    "kph": "km/h",
    "trains per hour": "tph",
}
"""How a unit is written after a number, and every spelling that is not it.

A symbol has no plural, which is why `lbs` is in here beside `pounds`:
`3 lb` is how the unit is written however many of them there are.

`kmh` and `kph` are in here for the same reason as `lbs`: they are the
spellings somebody reaches for, and neither is the symbol.
The symbol is `km/h`, which is the two units it is made of.

The ones the publications already write as symbols are in here too, from the
other side: `750 V`, `232 t`, `83 dB`, `2.9 mm`, `33 tph`. Each is written
right today, and the spelled-out form is what the check is for.

`mile` is not, and is the one length these publications spell out:
`two miles` is a distance a reader pictures,
where `137 ft` and `1.2 km` are measurements a reader compares.
"""


TIME_UNITS = frozenset({"minutes", "minute", "seconds", "second"})
"""Units that may be written out as well as abbreviated: the times.

`3 min` and `3 minutes` are both how these publications write a headway,
and a time is read in a sentence rather than compared down a column,
so neither spelling is wrong. The symbols are still read as units.
"""

SYMBOLS = frozenset(UNITS.values())
"""The symbols themselves, for a measurement that is already spelled right."""

LONGEST_UNIT = max(len(unit.split()) for unit in UNITS)
"""How many words a unit can be: `miles per hour` is the long one."""


def _unit(words: list[tuple[str, int]], first: int) -> tuple[str, int] | None:
    """The unit the words from `first` spell, and where it ends.

    The longest reading wins, so `miles per hour` is the unit it is
    rather than the `miles` at the front of it.
    """
    for length in range(LONGEST_UNIT, 0, -1):
        taken = words[first : first + length]
        if len(taken) < length:
            continue
        unit = " ".join(_bare(word) for word, _ in taken)
        if unit in UNITS or unit in SYMBOLS:
            word, at = taken[-1]
            return unit, _at(word, at) + len(_bare(word))
    return None


type Measurement = tuple[int, int, str, str, str]
"""Where a measurement starts and ends, then its amount, gap, and unit."""


def _measurements(text: str) -> Iterator[Measurement]:
    """Every number written next to a unit: where it is, and its three pieces.

    The gap says which of the two rules has something to say about it,
    a space or the hyphen of `a 600-foot train`,
    and the unit is yielded as written, symbol or word,
    because the hyphen is worth saying either way.
    """
    words = _words(text)
    for i, (word, at) in enumerate(words):
        yield from _hyphenated(word, at)
        amount = _trailing_number(_bare(word))
        if amount is None:
            continue
        found = _unit(words, i + 1)
        if found is None:
            continue
        unit, end = found
        start = _at(word, at) + len(_bare(word)) - len(amount)
        yield start, end, amount, " ", unit


def _trailing_number(word: str) -> str | None:
    """The number `word` ends with, which is the one a unit after it counts.

    `6-8 minutes` is a range, and the eight is what the minutes are:
    the publications write four of these.
    """
    return _number(word.rpartition("-")[2])


def _hyphenated(word: str, at: int) -> Iterator[tuple[int, int, str, str, str]]:
    """Each number joined to a unit inside one word: `600-foot`, `1.5-2-min`."""
    parts = _bare(word).split("-")
    offset = _at(word, at)
    for first, second in zip(parts, parts[1:], strict=False):
        amount = _number(first)
        if amount is not None and (second in UNITS or second in SYMBOLS):
            yield offset, offset + len(first) + 1 + len(second), amount, "-", second
        offset += len(first) + 1


def _defines(text: str, end: int, symbol: str) -> bool:
    """Whether the symbol follows in brackets, which is a unit being introduced.

    SAS West writes `30 trains per hour (tph)` once and `33 tph` after it,
    which is how an abbreviation is handed to a reader.
    Spelling it out there is the point rather than the mistake.
    """
    return text.startswith(f" ({symbol})", end)


def _check_units(doc: Document, prose: Prose, measurements: list[Measurement]) -> None:
    """A measurement whose unit is spelled out where the symbol is the style.

    These publications are full of them, and they are read against each other:
    `137 ft`, `140 ft`, `969 ft` down a column is a comparison,
    where the same numbers spelled out is a paragraph to read twice.

    The house's own, unlike the station names: the MTA writes `125 St` on its
    signs, and how a publication abbreviates a kilogram is nothing to do with it.

    A hyphenated one, `600-foot`, is left to `_check_hyphenated_units`,
    which says the whole of what to write, `600 ft`:
    said here too, it would be `600-ft`, which that warning says is wrong.
    """
    text = prose.text
    for start, end, amount, gap, unit in measurements:
        symbol = UNITS.get(unit)
        if gap == "-" or symbol is None or unit in TIME_UNITS or _defines(text, end, symbol):
            continue
        _warn(
            doc,
            Check.UNIT_NOT_ABBREVIATED,
            "{} should be {}: {}",
            Shown(text[start:end]),
            Shown(f"{amount}{gap}{symbol}"),
            Highlighted(_before(text, start), text[start:end], _after(text, end)),
            marks=[prose.mark(start, end, text[start:end], f"{amount}{gap}{symbol}")],
        )


def _check_hyphenated_units(doc: Document, prose: Prose, measurements: list[Measurement]) -> None:
    """A measurement hyphenated into the phrase it modifies.

    The hyphen is right, as English: `a 600 ft cavern` is one adjective.
    It is dropped all the same, so that a measurement is written one way
    wherever it appears and a search for `600 ft` finds every one of them
    rather than the ones that happened not to be describing anything.

    What it says to write is the whole measurement, `600 ft`,
    spelled out unit and all. A unit spelled out is otherwise the other warning's to
    make, but here it's this one's alone, rather than leaving somebody to write
    `600 foot` and be told about it on the next build.
    """
    text = prose.text
    for start, end, amount, gap, unit in measurements:
        if gap != "-":
            continue
        corrected = f"{amount} {unit if unit in TIME_UNITS else UNITS.get(unit, unit)}"
        _warn(
            doc,
            Check.HYPHENATED_UNIT,
            "{} should be {}, with no hyphen: {}",
            Shown(text[start:end]),
            Shown(corrected),
            Highlighted(_before(text, start), text[start:end], _after(text, end)),
            marks=[prose.mark(start, end, text[start:end], corrected)],
        )


SCALES = ("thousand", "million", "billion", "trillion")
"""What sits between a sum and the word `dollars`, and never inside a percentage.

The amount is carried through to the symbol with it:
`7.7 billion dollars` is `$7.7 billion`, not `$7.7 billion dollars`.
"""

PERCENT = ("percent", "per cent")
MONEY = ("dollars", "dollar")

DATED = "in"
"""What says the number dates the dollars rather than counting them.

`in 2026 dollars` is the year a cost is inflated to, and the `in` says so
whatever the number is: `in 5 dollars` is the year 5, not five dollars.
That is what makes it the clearer half of the test:
it holds for years no rule about four digits would recognize.
"""

YEARS = range(1900, 2100)
"""Numbers that date the dollars rather than counting them.

Beside `DATED` rather than instead of it, for `2026 dollars` written with no
`in` in front. Either way `$2026` is nothing.
A year is only a year here where no scale follows it:
`2026 million dollars` would be a sum of money written strangely.
"""


def _spelled_out_symbol(words: list[tuple[str, int]], first: int) -> tuple[str, str, int] | None:
    """The scale and the word for a symbol that follow `first`, and where they end."""
    scale = ""
    at = first
    if at < len(words) and _bare(words[at][0]).lower() in SCALES:
        scale = f" {_bare(words[at][0]).lower()}"
        at += 1
    for length in (2, 1):
        taken = words[at : at + length]
        if len(taken) < length:
            continue
        word = " ".join(_bare(w).lower() for w, _ in taken)
        if word in PERCENT or word in MONEY:
            last, where = taken[-1]
            return scale, word, _at(last, where) + len(_bare(last))
    return None


def _check_spelled_out_symbols(doc: Document, prose: Prose) -> None:
    """A percentage or a sum of money written as a word.

    These publications are an argument about costs, and the costs are read against
    each other: `$7.7 billion`, `$4.5 billion per mile`, `92%` are what a
    reader compares at a glance, where the same numbers in words are prose to
    work through. The symbol is also what every figure in them already uses.
    """
    text = prose.text
    words = _words(text)
    for i, (word, at) in enumerate(words):
        amount = _number(word)
        if amount is None:
            continue
        found = _spelled_out_symbol(words, i + 1)
        if found is None:
            continue
        scale, said, end = found
        money = said in MONEY
        dated = (i and _bare(words[i - 1][0]).lower() == DATED) or _is_year(amount)
        if money and not scale and dated:
            continue
        start = _at(word, at)
        corrected = f"${amount}{scale}" if money else f"{amount}%"
        _warn(
            doc,
            Check.SYMBOL_SPELLED_OUT,
            "{} should be {}: {}",
            Shown(text[start:end]),
            Shown(corrected),
            Highlighted(_before(text, start), text[start:end], _after(text, end)),
            marks=[prose.mark(start, end, text[start:end], corrected)],
        )


def _is_year(amount: str) -> bool:
    """Whether a number reads as a year rather than as a quantity."""
    return amount.isdigit() and int(amount) in YEARS


FOOTNOTE_FOLLOWS = '.,;:?!”’"'
"""What a footnote reference goes after, not before.

The punctuation that ends a clause or a sentence, and the quote closing around it:
the reference is to the whole clause, so it comes after the mark that ends it.
Not a dash, which a reference goes before, nor a closing parenthesis,
which a reference to what is inside it goes before.
Not the straight `'`, which is as often an apostrophe as a quote.
"""


def _check_footnotes_before_punctuation(doc: Document, prose: Prose) -> None:
    """A footnote reference set before the punctuation it should follow.

    `plain_text` leaves a reference out, so in `text` the punctuation follows
    the word it ends, and where the reference was is found from the inlines.
    The fix moves the punctuation in front of the reference rather than the reference
    after it, since a suggestion can only insert and delete text.
    """
    text = prose.text
    offset = 0
    refs: list[FootnoteRef] = []
    for node in prose.inlines:
        if isinstance(node, FootnoteRef):
            refs.append(node)
            continue
        if not isinstance(node, Text) or not node.text:
            continue
        start = offset - prose.at
        offset += len(node.text)
        if not refs:
            continue
        numbers = "".join(f"[{ref.number}]" for ref in refs)
        refs = []
        if not 0 < start < len(text):
            continue
        end = start
        while end < len(text) and text[end] in FOOTNOTE_FOLLOWS:
            end += 1
        # A quote mark with a word straight after it is an apostrophe, or opens a quote.
        if end == start or (end < len(text) and text[end].isalnum()):
            continue
        after = text[start:end]
        # `etc.[1].`: the sentence already ends with the abbreviation's period.
        moved = after[1:] if after.startswith(".") and text[start - 1] == "." else after
        _warn(
            doc,
            Check.FOOTNOTE_BEFORE_PUNCTUATION,
            "a footnote should come after the punctuation beside it: {}",
            Highlighted(_before(text, start), numbers + after, _after(text, end)),
            marks=[prose.moved_back(start, end, moved, _around(text, start, end))],
        )
