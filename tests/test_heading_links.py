"""Links Docs makes to a heading of the same document, which name it by an id and not a URL."""

from docs_json import cites, drafted, footnote, para, rich
from paths import HOST

from eta_publish.check_names import Check
from eta_publish.docs_json import JsonObject
from eta_publish.emit.html import HtmlEmitter
from eta_publish.emit.markdown import MarkdownEmitter
from eta_publish.emit.typst import TypstEmitter
from eta_publish.parse import parse


def heading(text: str, heading_id: str) -> JsonObject:
    made = para(text, "HEADING_2")
    made["paragraph"]["paragraphStyle"]["headingId"] = heading_id
    return made


def to(heading_id: str) -> JsonObject:
    return {"link": {"heading": {"id": heading_id, "tabId": "t.0"}}, "underline": True}


def test_a_link_to_a_heading_goes_to_its_section_whatever_its_text() -> None:
    """From above it, and from a footnote, and to the second of two headings that read alike."""
    document = drafted(
        [
            rich(
                "We ask to ",
                ("Deinterline ", to("h.dekalb")),
                ("DeKalb", {**to("h.dekalb"), "bold": True}),
                " and for ",
                ("more", {"link": {"headingId": "h.second"}, "underline": True}),
                ".",
                cites("fn.1"),
                " ",
            ),
            heading("Costs", "h.first"),
            para("Too high."),
            heading("Costs", "h.second"),
            para("Still too high."),
            heading("Deinterlining DeKalb", "h.dekalb"),
            para("Now."),
        ],
        footnotes={"fn.1": footnote("As ", ("before", to("h.first")), ".")},
    )
    doc = parse({**document, "tabId": "t.0"})
    assert [w for w in doc.warnings if w.check is Check.LINK_TO_NO_SECTION] == []
    second = [h.anchor for h in doc.headings()][1]
    html = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    dekalb = '<a href="#deinterlining-dekalb">'
    assert f"We ask to {dekalb}Deinterline </a>{dekalb}<strong>DeKalb</strong></a> and for " in html
    assert f'<a href="#{second}">more</a>' in html
    assert 'As <a href="#costs">before</a>.' in html
    markdown = MarkdownEmitter().emit(doc)
    assert "(<#deinterlining-dekalb>)" in markdown
    assert '<a id="deinterlining-dekalb"></a>Deinterlining DeKalb' in markdown
    assert '#link(label("deinterlining-dekalb"))' in TypstEmitter(site_url=HOST).emit(doc)


def test_a_link_into_the_document_that_is_not_to_its_heading_is_warned_about() -> None:
    document = drafted(
        [
            rich(
                ("Gone", to("h.deleted")),
                ", ",
                ("marked", {"link": {"bookmark": {"id": "b.1", "tabId": "t.0"}}}),
                ", and ",
                ("elsewhere", {"link": {"heading": {"id": "h.costs", "tabId": "t.1"}}}),
                ".",
            ),
            heading("Costs", "h.costs"),
        ]
    )
    doc = parse({**document, "tabId": "t.0"})
    said = [str(w) for w in doc.warnings if w.check is Check.LINK_TO_NO_SECTION]
    assert [text.partition(" links to a place")[0] for text in said] == [
        "`Gone`",
        "`marked`",
        "`elsewhere`",
    ]
    assert "Gone, marked, and elsewhere." in MarkdownEmitter().emit(doc)
