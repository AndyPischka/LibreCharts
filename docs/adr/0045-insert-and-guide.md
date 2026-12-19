# 0045. Where a new chart goes, and a data sheet that explains itself

- Status: accepted
- Date: 2026-12-19
- Amends: [0003](0003-calc-datasheet.md) (the data sheet opens by itself and is formatted)

## Context

Every new chart landed in the middle of the slide, on top of the previous one and in front of the
empty placeholder the layout had set aside for it. Changing the data, the next step in nearly every
case, took another command. The data sheet then showed bare cells: which row is a total or the start
of a floating bar was only written in the code.

## Decision

**Place** (`core/placement.py`, `lo/placement.py`)

- A new chart replaces an empty content placeholder: the selected one, else the largest. Without one
  it goes to the middle at 60 % of the slide, moved right and down while a chart already sits there.
- This holds for the menu, the toolbar, the sidebar, templates and the clipboard. The macro API and
  deck builds keep their behaviour, because scripts rely on it.
- The placeholder is removed with `.uno:Delete`, in one undo context with the chart.
  `page.remove()` is no option: Impress puts a new placeholder there itself, and the old one comes
  back without its height.
- Text editing ends first. A click into a placeholder starts it, and *Delete* would then remove a
  character. Placeholders of a master slide are never touched.

**Opening the data sheet**

- `Insert...Chart` and `InsertTemplate` open it, as in think-cell. A checkbox in the sidebar (setting
  `OpenDataOnInsert`) switches that off. It never happens for a hidden document or after *Insert from
  clipboard*, where the data is already there.
- It opens through `AsyncCallback`, after the command has finished.

**Guide** (`core/sheetguide.py`)

- Headings are bold with a light fill and frozen, name columns are wider, and an info bar says what
  the rows and columns mean. The guide follows the chart's state: floating bars have another hint
  than stacked ones.
- Formats go to whole rows and columns only. A formatted cell range below the data, or a cell note,
  extends the sheet's used area, and that decides what is read back as data.
- Closing the hint hides it for that kind of chart (setting `HiddenGuides`). LibreOffice does not
  tell when an info bar is closed, so the session looks whether it is still there: after an edit and
  before the window closes.
- Calc records formats and cells written through the API, also while its undo manager is locked. The
  undo list is cleared after filling the sheet: the first undo would otherwise empty it.

## Alternatives considered

- **Free space between arbitrary shapes**: hard to predict, and the layout already says where
  content belongs.
- **Cell notes or example rows** as guidance: both change the used area or the data.
- **A button "do not show again"** instead of noticing the closed bar: one more thing to read.

## Consequences

- Inserting now changes the focus to a Calc window; the changelog says how to switch that off.
- Tests with a visible presentation switch the setting off (`helpers.new_impress`).
- A hint closed by mistake only comes back through LibreOffice's expert configuration.
