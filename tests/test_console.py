"""What the log looks like, on a terminal and off one.

Two audiences and two answers.
On a terminal a build is being watched by somebody who is going to go and fix
what it names, and the layout is for reading.
Off one it is a file about to be searched, and the layout is one warning per
line with nothing in it that is not a word.
"""

import io
import re
import threading
import time
from pathlib import Path

import pytest
from rich.console import Console, RenderableType

from eta_publish import console as log
from eta_publish.check_names import Check
from eta_publish.nodes import Cut, Highlighted, Listed, Notice, Quoted, Shown

KEYS = "https://archive.org/account/s3.php"

WARNING = Notice(
    Check.HEADER_FIELD_MISSING,
    (
        "the ",
        Shown("Header"),
        " section has no ",
        Shown("Short:"),
        " line",
    ),
)


def rendered(renderable: RenderableType | None, console: Console) -> str:
    """What that console was given to write."""
    log.write(renderable, console)
    file = console.file
    assert isinstance(file, io.StringIO)
    return file.getvalue()


def _visible(line: str) -> str:
    """`line` with the colour and the links taken back out, for asserting about
    its words. A hyperlink is an escape around the text rather than in it, so
    what is left is what a reader sees either way."""
    words = re.sub(r"\x1b\]8;[^\x1b]*\x1b\\", "", line)
    return re.sub(r"\x1b\[[0-9;]*m", "", words)


def plain() -> Console:
    """A console writing where nothing is watching, at the width one gets."""
    return Console(file=io.StringIO(), highlight=False, width=log.UNWRAPPED)


def terminal(width: int = 60) -> Console:
    """A console that believes it is a terminal, narrow enough to have to wrap."""
    return Console(
        file=io.StringIO(), highlight=False, force_terminal=True, no_color=False, width=width
    )


def test_a_warning_off_a_terminal_is_one_line() -> None:
    """A log is read with `rg`, and half a warning does not match a search for it."""
    written = rendered(log.notice(WARNING, plain()), plain())
    assert written == "  ! the `Header` section has no `Short:` line\n"


def test_the_shown_values_are_coloured_rather_than_quoted_on_a_terminal() -> None:
    """Both at once is one mark too many for a value already picked out in cyan."""
    console = terminal()
    written = rendered(log.notice(WARNING, console), console)
    assert "`" not in written
    assert "\x1b" in written


def test_a_warning_too_long_for_the_terminal_hangs_under_itself() -> None:
    """The continuation is indented past the `!`, so a warning that takes three
    lines still reads as one warning rather than as three."""
    console = terminal(40)
    long = Notice(
        Check.UNHANDLED_ELEMENT, ("a warning long enough that it cannot fit on one line at all",)
    )
    lines = rendered(log.notice(long, console), console).splitlines()
    assert len(lines) > 1
    assert _visible(lines[0]).startswith("  ! a warning")
    assert _visible(lines[1]).startswith("    ")


def test_what_a_warning_sets_apart_is_indented_under_it() -> None:
    """A list of seventeen images at the left margin reads as seventeen warnings."""
    listed = Notice(
        Check.IMAGE_UNNAMED, ("unnamed images:", Listed((Shown("img-1"),), (Shown("img-2"),)))
    )
    lines = rendered(log.notice(listed, plain()), plain()).splitlines()
    assert lines == [
        "  ! unnamed images:",
        "      • `img-1`",
        "      • `img-2`",
    ]


def test_a_quoted_value_is_given_its_own_lines() -> None:
    """Long enough to run into the sentence, which is why it was set apart."""
    quoted = Notice(Check.SEO_DESCRIPTION_TOO_LONG, ("too long:", Quoted("kept ", Cut("cut"))))
    lines = rendered(log.notice(quoted, plain()), plain()).splitlines()
    assert lines == ["  ! too long:", "      kept ~~cut~~"]


def test_the_cut_part_keeps_its_marks_on_a_terminal_too() -> None:
    """Struck-through text is not drawn by every terminal,
    and a warning about where a sentence stops cannot rely on one that does."""
    console = terminal(200)
    quoted = Notice(Check.SEO_DESCRIPTION_TOO_LONG, ("too long:", Quoted("kept ", Cut("cut"))))
    assert "~~cut~~" in _visible(rendered(log.notice(quoted, console), console))


def test_a_failure_says_its_reason_where_it_says_the_name() -> None:
    """A name without its reason is a failure to go and look for."""
    written = rendered(log.failed("A publication", "the tab is named ``"), plain())
    assert written.splitlines() == ["✗ A publication", "  the tab is named ``"]


def test_a_value_in_a_failures_reason_is_shown_as_a_warnings_is() -> None:
    """Off a terminal the backticks are all that marks it, and on one the color is."""
    reason = "`site/` differs, the tab is named ``"
    assert rendered(log.failed("A", reason, plain()), plain()) == f"✗ A\n  {reason}\n"
    console = terminal(200)
    written = rendered(log.failed("A", reason, console), console)
    assert "\x1b[36msite/\x1b[0m" in written
    assert "the tab is named ``" in _visible(written)


def test_failures_are_annotations_in_github_actions(monkeypatch: pytest.MonkeyPatch) -> None:
    """A command is one line, so a reason of several is escaped onto it."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    said = [("A publication", "100% wrong:\nno picture"), ("Another", "gone")]
    written = rendered(log.failures(said, plain()), plain())
    assert [line.rstrip() for line in written.splitlines()] == [
        log.RULE,
        "FAILED: 2 errors. Nothing else above failed the run.",
        log.RULE,
        "✗ A publication",
        "  100% wrong:",
        "  no picture",
        "✗ Another",
        "  gone",
        "::error::A publication: 100%25 wrong:%0Ano picture",
        "::error::Another: gone",
    ]


@pytest.mark.parametrize(
    ("warnings", "expected"),
    [
        ([WARNING, WARNING], "✓ reports/a · A publication · 2 warnings"),
        ([WARNING], "✓ reports/a · A publication · 1 warning"),
        ([], "✓ reports/a · A publication"),
    ],
)
def test_a_publication_that_built_is_counted_by_its_warnings(
    warnings: list[Notice], expected: str
) -> None:
    """With nothing to fix the heading says nothing about warnings."""
    written = rendered(log.built("A publication", "reports/a", warnings, plain()), plain())
    assert written.startswith(f"{expected}\n")


def test_what_squarespace_is_given_by_hand_is_under_the_heading() -> None:
    """A field the document leaves blank is not a line to paste."""
    paste = [("SEO title", "The Headline"), ("SEO description", "")]
    assert (
        rendered(log.built("A publication", "reports/a", [], plain(), paste), plain())
        == "✓ reports/a · A publication\n  SEO title: The Headline\n"
    )


@pytest.mark.parametrize(
    ("built", "failed", "warnings", "expected"),
    [
        (3, 0, 27, "3 built · 27 warnings"),
        (3, 0, 0, "3 built"),
        (2, 1, 1, "2 built · 1 warning · 1 failed"),
    ],
)
def test_the_summary_counts_only_what_is_there(
    built: int, failed: int, warnings: int, expected: str
) -> None:
    """`0 failed` after every successful build teaches people to skip the line
    that says a build failed."""
    assert rendered(log.summary(built, failed, warnings), plain()) == f"{expected}\n"


def test_a_note_is_marked_apart_from_a_warning() -> None:
    """A missing `typst` is not something to go and fix in a document,
    and a reader scanning for what needs attention should be able to tell."""
    assert rendered(log.note("typst is not installed"), plain()) == "· typst is not installed\n"
    assert rendered(log.warning("biome lint failed"), plain()) == "! biome lint failed\n"


def test_the_publication_a_note_is_about_is_marked_as_the_value_it_is() -> None:
    """`added` marks the same name, read off the same list, the same way: a name
    inside a sentence runs into the words around it unless it is picked out."""
    with log.about("IBX Automation"):
        written = rendered(log.note("looking up 3 sources in the archive"), plain())
    assert written == "· `IBX Automation`: looking up 3 sources in the archive\n"
    # Outside a build one document is the only one there is: naming it says nothing.
    assert rendered(log.note("nothing to archive"), plain()) == "· nothing to archive\n"


def test_a_note_colours_its_values_on_a_terminal() -> None:
    """A command in a note is a value to go and use, marked the way the values
    in a warning are, and marked once rather than in colour and quotes both.
    Off a terminal the backticks are the only thing saying where a command
    stops, so they stay."""
    plain_log = rendered(log.note("install it with {}", Shown("mise use -g typst")), plain())
    assert plain_log == "· install it with `mise use -g typst`\n"
    console = terminal(width=log.UNWRAPPED)
    said = log.note("install it with {}", Shown("mise use -g typst"), console=console)
    written = rendered(said, console)
    assert "`" not in written
    assert _visible(written) == "· install it with mise use -g typst\n"
    # The value is the colour a value is, not a dim version of it.
    assert "\x1b[36m" in written


def test_a_note_says_a_whole_message_with_no_values() -> None:
    """The text of somebody else's exception is one value and no template,
    and a brace in it is a brace: nothing here formats a string."""
    written = rendered(log.warning("{}", "typst compile failed: a { b"), plain())
    assert written == "! typst compile failed: a { b\n"


def test_a_url_on_a_terminal_is_underlined_and_made_a_link() -> None:
    """Underlined rather than coloured, because what a reader does with a URL is
    open it rather than go and find it, and told to the terminal as a link so it
    can be clicked instead of retyped.
    Off a terminal a URL is already the thing it names, and a log searched for
    one holds exactly what was written."""
    plain_log = rendered(log.note("set them from {}", log.Linked(KEYS)), plain())
    assert plain_log == f"· set them from {KEYS}\n"
    console = terminal(width=log.UNWRAPPED)
    written = rendered(log.note("set them from {}", log.Linked(KEYS), console=console), console)
    assert "\x1b[4m" in written
    assert f"{KEYS}\x1b\\" in written
    assert _visible(written) == f"· set them from {KEYS}\n"


def test_a_short_url_loses_its_scheme_and_www_only_where_it_is_a_link() -> None:
    """On a terminal the text is only a label for the link, so the prefix is dropped
    and the whole URL is still what a click opens.
    Off one the text is all there is, so it stays whole to be searched and pasted."""
    url = "https://www.etany.org/reports/ibx-automation?a=1#top"
    plain_log = rendered(log.note("see {}", log.Linked(url, short=True)), plain())
    assert plain_log == f"· see {url}\n"
    console = terminal(width=log.UNWRAPPED)
    written = rendered(log.note("see {}", log.Linked(url, short=True), console=console), console)
    assert _visible(written) == "· see etany.org/reports/ibx-automation?a=1#top\n"
    assert f"{url}\x1b\\" in written


def test_what_was_added_is_read_back() -> None:
    """Both values were read off the document rather than typed,
    so reading them back is the only way anybody sees what they are."""
    written = rendered(
        log.added(Path("publications.toml"), "IBX Automation", "Draft 2", plain()), plain()
    )
    assert written == "✓ publications.toml: added `IBX Automation`, tab `Draft 2`\n"


def test_a_title_is_a_title_and_not_markup() -> None:
    """`rich` reads square brackets as styles and colons as emoji,
    and a document is named by whoever named it rather than by this."""
    written = rendered(log.built("A [bold]Draft[/] :construction:", "b/x", [], plain()), plain())
    assert "A [bold]Draft[/] :construction:" in written


GAPPED = Notice(
    Check.EXTRA_SPACE_AFTER_SENTENCE,
    (Highlighted("It is deep.", "\u00b7\u00b7", "It is expensive."),),
)


def test_the_marked_part_is_drawn_on_a_terminal_too() -> None:
    """The highlight says which characters, and the dots say what they are:
    a highlighted space is a space, and it is spaces that are being warned about."""
    console = terminal(width=log.UNWRAPPED)
    written = _visible(rendered(log.notice(GAPPED, console), console))
    assert "It is deep.\u00b7\u00b7It is expensive." in written


def test_a_marked_value_is_one_quoted_value_off_a_terminal() -> None:
    """Nothing in a file can carry a highlight,
    and three backticked pieces of one excerpt read as three values."""
    assert "`It is deep.\u00b7\u00b7It is expensive.`" in rendered(
        log.notice(GAPPED, plain()), plain()
    )


def _written(console: Console) -> str:
    """Everything that console was given, with the colour taken back out."""
    file = console.file
    assert isinstance(file, io.StringIO)
    return _visible(file.getvalue())


def test_every_publication_shares_the_one_bar() -> None:
    """Two displays cannot both have the bottom of the screen,
    and a second one opening its own is what pushes the first one around."""
    console = terminal()
    with log.progress("checking the archive", 2, console):
        first = log._BAR
        assert first is not None
        with log.progress("checking the archive", 3, console):
            assert log._BAR is first
            assert len(first.tasks) == 2
        assert len(first.tasks) == 1
    assert log._BAR is None


def test_a_long_job_says_where_it_is_in_a_file() -> None:
    """A redirected log has no in place to redraw,
    so it gets a line at every tenth instead of a hundred and nine of them."""
    console = plain()
    with log.progress("checking the archive", 20, console) as along:
        for _ in range(20):
            along()
    lines = _written(console).splitlines()
    assert lines[0] == "· checking the archive: 2 of 20"
    assert lines[-1] == "· checking the archive: 20 of 20"
    assert len(lines) == 10


def test_a_bar_leaves_nothing_behind_to_read() -> None:
    """A build that says nothing for two minutes is one somebody kills,
    and the line after the bar says the same thing in the past tense."""
    console = terminal()
    with log.progress("checking the archive", 2, console) as along:
        along()
        along()
    written = _written(console)
    assert "checking the archive" in written
    assert "checking the archive" not in written.splitlines()[-1]


def test_the_clock_keeps_moving_while_nothing_finishes(monkeypatch: pytest.MonkeyPatch) -> None:
    """The elapsed time is the half of the row that says a slow answer is
    still an answer, and a row that redraws only when something completes
    stops for exactly as long as the thing worth watching takes.

    On a clock and a tick both twenty times faster,
    so the seconds the row shows pass without the suite waiting for them.
    Waited on until a second time is drawn, not for a fixed six ticks:
    on a machine busy with the suite's other workers,
    the redrawing thread can sleep through all six, and a clock that moves late still moves.
    """
    monkeypatch.setattr(log, "TICK", log.TICK / 20)
    console = terminal()
    console.get_time = lambda: time.monotonic() * 20
    deadline = time.monotonic() + 5
    with log.progress("checking the archive", 3, console) as along:
        along()
        while len(drawn := set(re.findall(r"\d+:\d\d:\d\d", _written(console)))) < 2:
            if time.monotonic() > deadline:
                break
            time.sleep(log.TICK.total_seconds())
    assert len(drawn) > 1


def test_the_clock_is_not_something_a_build_waits_on() -> None:
    """A build that is stopping has better things to join than a timer."""
    console = terminal()
    with log.progress("checking the archive", 1, console):
        ticking = [t for t in threading.enumerate() if t.name == log.TICKER]
        assert ticking and all(t.daemon for t in ticking)


def test_a_source_being_waited_on_has_a_line_saying_what_it_waits_on() -> None:
    """Which one is holding the build up, and what for, rather than only how many are left."""
    console = terminal(width=100)
    with log.progress("checking the archive", 2, console), log.watching(console) as rows:
        rows.show("https://data.ny.gov/d/kcjb-nf3e", "index")
        drawn = _written(console)
    assert "index · data.ny.gov/d/kcjb-nf3e" in drawn


def test_off_a_terminal_only_a_slow_source_is_said(monkeypatch: pytest.MonkeyPatch) -> None:
    """A log has no line to redraw, so it hears about a source once, and only if it was slow."""
    console = plain()
    now = iter([0.0, 0.0, 30.0])
    monkeypatch.setattr(log.time, "monotonic", lambda: next(now))
    with log.watching(console) as rows:
        rows.show("https://a.example/1", "replay")
        rows.show("https://a.example/1", "capture pending")
        rows.drop("https://a.example/1")
    assert "https://a.example/1" in _written(console)
    assert "took 30s, last capture pending" in _written(console)
