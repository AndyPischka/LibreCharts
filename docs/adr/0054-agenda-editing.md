# 0054. Agenda: subchapters, links and an editor

- Status: accepted
- Date: 2026-12-23
- Amends: [0022](0022-agenda.md)

## Context

The agenda of ADR 0022 had one level, rewrote the look of its lists on every command, gave a
divider to the wrong chapter in some edits and could only be edited by typing on the main slide.
Its page numbers were plain text that went stale until the next command.

## Decision

- **Two levels.** A line that starts with a tab, or is numbered `N.M`, is a subchapter. A divider
  lists the subchapters of its own chapter only. The stored agenda is `"v": 2` (a `level` per
  chapter); version 1 is still read. *Start chapter here* takes the entry listed after the
  previous divider's one, subchapter or not (amended 2026-12-27: it passed over subchapters, which
  left no way to place their dividers from the slide). Who wants no divider for a subchapter
  places the next chapter's from the sidebar or the dialog.
- **Renames are not guessed blindly.** A new title takes over a chapter only if it stands between
  the same kept chapters or reads much like its title.
- **What the user made stays.** The main list's formatting is the template: a command rewrites only
  numbers where it can, and dividers take its font and colour. A divider with other shapes or
  speaker notes becomes a normal slide instead of being removed. Long lists shrink by LibreOffice's
  autofit.
- **Page numbers are links** (a URL text field `#<page name>`), flush with the right edge of the
  list. Only the number is a link: a link on the whole line would override the highlight colours and
  make titles uneditable; invisible click areas are lost in PPTX.
- **Refresh on save.** A document event listener (`OnSave`, `OnSaveAs`, `OnCopyTo`, all sent before
  writing) renumbers and relinks the lists whose lines still match a stored chapter. It changes no
  slides and adds no undo step.
- **An editor dialog besides typing on the slide** (*Edit agenda...*). It edits a pure draft
  (`core/agendadraft.py`), knows chapters by id, and applies everything as one undo step through
  `org.librecharts:EditAgenda?edit=<JSON>`, which tests and macros use without the dialog.
- **A divider can go before any content slide.** The draft keeps only which slide each new divider
  goes before (by its number now); all positions are computed from that, so reordering chapters
  keeps dividers before one slide in the order of the list. LibreCharts cannot move slides, so
  "moving" a divider removes it and inserts a new one.
- **Navigation**: a double-click on a chapter in the dialog applies and goes to its divider; the
  sidebar's chapter list goes there on picking (`org.librecharts:ShowChapter?id=`).
- **Sidebar**: one list of chapters with two buttons (*Go to divider*, *Place divider here*). The
  Add-on menu is static, so it offers no submenu of chapters.
- **Deck specification**: a top-level `agenda` with the template slide the main slide follows and,
  per chapter, the template slide its divider goes before.

Left out: a time plan, two columns, and switches for page numbers and links.

## Consequences

- LibreOffice may show the linked numbers in its link colour. After a PPTX round trip they are real
  slide jumps in PowerPoint; *Update agenda* writes the lists again.
- The dialog's appearance and clicks are checked by hand: a headless `execute()` returns at once.
  Its logic is tested in `core/` and by driving `agendadialog.Session` in LibreOffice.
