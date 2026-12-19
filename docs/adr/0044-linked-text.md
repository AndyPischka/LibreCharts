# 0044. Linked text

- Status: accepted
- Date: 2026-12-19
- Extends: [0020](0020-data-links.md)

## Context

Data links (ADR 0020) feed charts only. Headlines and text boxes repeat numbers from the same
workbook ("Revenue: 12.3 Mio. EUR") and were updated by hand. M33 links an ordinary text shape to a
single cell.

## Decision

- **Whole text, one cell.** A link owns the whole text of a shape; an update overwrites manual
  edits. Cells inside a longer sentence and table cells are left for later. The target is an address
  (`B2`) or a named range of one cell.
- **As the source shows it.** The text is the cell's displayed string, number format included. An
  empty cell or an error value is reported and leaves the text unchanged: the first would make the
  shape vanish, the second would reach the audience.
- **Anchor and storage** follow the charts (ADR 0004): the shape is named `librecharts-text:<id>`,
  a document property of that name holds the `Link` of ADR 0020, the last text and the shape's former
  name, which it gets back with *Remove link*. Copies get a link of their own. Shapes in groups are
  found too; texts on master slides and inside LibreCharts groups cannot be linked.
- **Placeholders in PPTX.** LibreOffice writes neither the name nor the title or description of title
  and outline placeholders to PPTX; after reloading they are called `PlaceHolder 1` and so on. Such a
  placeholder is recognised by the text of the last update, and only if that is unambiguous.
- **One update for everything.** *Update all links*, the info bar, update on opening, the audit and
  `poe deck update` treat texts like charts. Each source is opened once, and charts and texts change
  in one undo step (`undo.grouped`).
- **Formatting** of the first character is kept. Writing over a text drops it, so the new text is
  inserted behind the first character, which is then removed.
- **Undo** restores the old text from plain values (`lo/richtext.py`), because LibreOffice does not
  record text written through the API. An undo step never keeps a shape: the undo list can hold it
  longer than the document lives, and LibreOffice aborts when it is released then. Shapes are found
  again by their place on the slide. The formatting of the replaced text stays on the shape and cannot
  be reset, so undo sets what it would change directly, to the value the old text had: the text looks
  the same, but those attributes no longer follow a style.

## Alternatives considered

- **A user-defined attribute on the shape** instead of a name and a property: lost in PPTX.
- **LibreCharts' own number format** for the text: the source's format is the least surprise.
- **A copy of the shape as undo backup** (`copyText`): simpler, but a shape outside the document has
  the lifetime problem described above.

## Consequences

- A linked shape loses its own name in the Navigator until the link is removed.
- A linked placeholder is not recognised in a PPTX if its text was edited by hand after the last
  update, or if another placeholder shows the same text.
- Undoing the link of an empty placeholder shows LibreCharts' own prompt until the presentation is
  opened again: LibreOffice does not tell its prompt.
