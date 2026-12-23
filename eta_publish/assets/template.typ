// ETA publication house style.
//
// The emitted `.typ` is a document body that imports this,
// so a change to how publications look is a change to one file rather than to every publication.

// No image in the body is taller than this:
// the publications are illustrated at whatever size someone dropped the picture in at,
// and a tall one filled the page on its own.
// The title picture is not capped here: it is sized to the page it has, below.
#let max_image_height = 5.7in

// An image at the width it is given, unless that makes it too tall,
// in which case the height is what is set and the width follows from it.
// `layout` supplies the width to measure against, which differs between
// a figure in the body and one in the title block.
#let capped_image(path, ..args) = layout(size => {
  let full = image(path, width: size.width, ..args)
  if measure(full).height <= max_image_height {
    full
  } else {
    align(center, image(path, height: max_image_height, ..args))
  }
})

// The notice above a video with a `Warning:` line, as the page draws it:
// bold, after a ⚠, on a tint of amber with a bar of it down the left.
#let warning_amber = rgb("#d97706")
#let video_warning(body) = block(
  width: 100%,
  inset: (x: .75em, y: .5em),
  radius: .25em,
  fill: warning_amber.transparentize(82%),
  stroke: (left: .3em + warning_amber),
  strong[⚠ #body],
)

// A subway route's bullet, as real text: a circle, or a diamond for an express route.
// It is as tall as the letters beside it, and is drawn past that,
// so a line with one in it is no taller than the others.
#let route_bullet(letters, color, text_color, express: false) = box(
  width: if express { 1.45em } else { 1.25em },
  height: .7em,
  {
    let shape = if express {
      polygon(fill: color, (0em, .725em), (.725em, 0em), (1.45em, .725em), (.725em, 1.45em))
    } else {
      circle(radius: .625em, fill: color)
    }
    place(center + horizon, shape)
    let size = if letters.len() > 1 { .5em } else { .85em }
    place(center + horizon, text(
      size: size,
      weight: "bold",
      style: "normal",
      fill: text_color,
      top-edge: "cap-height",
      bottom-edge: "baseline",
      letters,
    ))
  },
)

#let publication(
  // Plain text, for the PDF's metadata, which holds nothing else.
  title: "",
  // The same words with the document's formatting, for the title page.
  headline: none,
  // What is set small above the headline, at the left and at the right.
  overline: none,
  dateline: none,
  contributors: (),
  contributors_note: none,
  hero: none,
  // The standfirst: the document's `Subtitle`-styled paragraph.
  subtitle: none,
  // What a reader of a draft has to be told before reading it.
  // Empty for a live publication, which is the state a reader assumes.
  phase: "",
  // What the build has to say about this publication, on a page of its own in
  // front of everything, because it is read by whoever is about to publish.
  // A publication with nothing wrong with it has no such page,
  // so what publishes still opens on its cover.
  warnings: (),
  body,
) = {
  set document(title: title)
  set page(
    paper: "us-letter",
    margin: (x: 1.4in, y: 1.2in),
    // Footnotes land at the bottom of the page they are cited on,
    // which is the whole reason these publications are typeset
    // rather than printed from the web page.
    footer: context {
      set align(center)
      set text(size: 9pt, fill: luma(40%))
      counter(page).display("1")
    },
  )
  set text(font: ("Yaldevi", "Libertinus Serif", "Georgia"), size: 11pt, lang: "en")
  set par(justify: true, leading: 0.65em, spacing: 1.2em)
  show link: set text(fill: rgb("#1a4d7a"))

  set heading(numbering: none)
  show heading.where(level: 1): it => {
    set text(size: 15pt, weight: "bold")
    block(above: 1.8em, below: 0.8em, it)
  }
  show heading.where(level: 2): it => {
    set text(size: 12.5pt, weight: "bold")
    block(above: 1.4em, below: 0.6em, it)
  }
  show heading.where(level: 3): it => {
    set text(size: 11pt, weight: "bold", style: "italic")
    block(above: 1.2em, below: 0.5em, it)
  }

  set footnote.entry(separator: line(length: 35%, stroke: 0.5pt + luma(60%)))
  show footnote.entry: set text(size: 8.5pt)
  // Flush left with a space after the number, the way a note is usually set.
  // Typst's own entry indents only its first line, by `indent`,
  // so each note read as a paragraph rather than a note,
  // and puts nothing between the number and the note.
  show footnote.entry: it => {
    let loc = it.note.location()
    let number = numbering(it.note.numbering, ..counter(footnote).at(loc))
    // Still the link back to the reference that the default makes it, but not
    // colored as one, which it was not before either.
    par(first-line-indent: 0em)[#link(loc, text(fill: black, super(number)))~#it.note.body]
  }

  show figure.caption: set text(size: 9pt, fill: luma(35%))
  // Ranged left, as the page sets it.
  // Typst centres a caption by default, which reads as a title under the
  // picture rather than as the sentence about it that it is.
  // A chart's table keeps Typst's centering, since what is over it is a title.
  show figure.caption: it => block(
    width: 100%,
    align(if it.kind == "chart-data" { center } else { left }, it),
  )
  show figure: set block(above: 1.6em, below: 1.6em)
  // A titled table is a figure, for its caption, and otherwise set as a table is:
  // ranged left, and run on over a page break rather than pushed whole to the next page.
  show figure.where(kind: table): set align(start)
  show figure.where(kind: table): set block(breakable: true)
  // The table a chart is drawn from is centered, as the chart above it is.
  show figure.where(kind: "chart-data"): set block(breakable: true)

  if warnings.len() > 0 {
    // Not in the outline: the contents list what the publication contains,
    // and this page is the build talking about it rather than part of it.
    heading(level: 1, outlined: false, [Warnings])
    [Each of these is something to fix in the document before it is published.]
    list(..warnings)
    pagebreak()
  }

  // The title page: a title and a picture, and nothing else on it.
  // The picture is with the title rather than after the contents,
  // because the document puts it under the headline.
  //
  // Its height is whatever the title leaves, rather than a number tuned to one
  // publication: a `block(height: 1fr)` is the rest of the page, `layout` inside one
  // is told how much that came to, and a headline that runs to three lines
  // takes its space out of the picture instead of pushing it onto the next page.
  block(height: 100%, width: 100%, stack(
    dir: ttb,
    block(width: 100%)[
      #set align(left)
      // Justified, a headline's few words to a line are spread far apart.
      #set par(justify: false)
      // Filled rather than outlined, and labelled: this says the publication is a
      // draft, and a reader who misses it reads a draft as published.
      #if phase != "" [
        #block(
          fill: rgb("#c0202a"),
          radius: 2pt,
          inset: (x: 7pt, y: 5pt),
          below: 0.9em,
          text(size: 13pt, weight: "bold", fill: white)[Phase: #phase],
        )
      ]
      #if overline != none [
        #block(
          width: 100%,
          stroke: (bottom: 0.5pt + luma(60%)),
          inset: (bottom: 5pt),
          below: 16pt,
          text(size: 16pt, grid(
            columns: (1fr, auto),
            column-gutter: 1em,
            overline.at(0), strong(overline.at(1)),
          )),
        )
      ]
      #text(size: 21pt, weight: "bold")[#if headline != none { headline } else { title }]
      #if subtitle != none [
        #v(0.6em)
        #text(size: 11.5pt, fill: luma(35%), style: "italic")[#subtitle]
      ]
      #if dateline not in (none, "") [
        #v(0.6em)
        #text(size: 10pt, fill: luma(35%))[#dateline]
      ]
    ],
    // Space, not a rule, between the masthead and the picture, as the page has it.
    // A figure's own spacing above it is dropped at the top of a block,
    // so without this the dateline sat flush against the top of the picture.
    v(1.6em),
    if hero != none {
      block(height: 1fr, width: 100%, layout(size => {
        let placed = block(width: size.width, hero)
        let height = measure(placed).height
        if height <= size.height or height == 0pt {
          placed
        } else {
          // Caption and all: shrinking only the picture
          // would leave the caption at a size the rest of the publication does not use.
          let factor = size.height / height * 100%
          scale(placed, x: factor, y: factor, origin: top + center, reflow: true)
        }
      }))
    },
  ))

  // A page each for the cover and the contents, whatever their length:
  // a publication that opened mid-outline read as though it had already started.
  // Explicit rather than `weak`: the break is wanted even when the page is short.
  pagebreak()

  // The publication is too long to find a section by turning pages.
  // Typst builds this from the headings, so it cannot disagree with them.
  outline(title: [Table of Contents], depth: 3, indent: auto)

  pagebreak()

  body

  // Credited at the end, not under the title:
  // nine names above the first paragraph read as a masthead rather than a credit.
  if contributors.len() > 0 {
    heading(level: 1, [Contributors])
    if contributors_note != none [#contributors_note]
    // Two columns, read down the first and then the second,
    // as the web page and the site's own publications lay the names out.
    // Split by hand: Typst's `columns` fills the first to the foot of the page
    // before starting the second, rather than balancing the two.
    let half = calc.ceil(contributors.len() / 2)
    grid(
      columns: (1fr, 1fr),
      list(..contributors.slice(0, half)),
      list(..contributors.slice(half)),
    )
  }

}
