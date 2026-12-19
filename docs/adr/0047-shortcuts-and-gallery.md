# 0047. Default shortcuts and a chart gallery

- Status: accepted
- Date: 2026-12-19
- Builds on: [0031](0031-translations-and-platforms.md), [0037](0037-chart-templates.md),
  [0042](0042-menu-and-messages.md)

## Context

No command had a key. The 16 chart kinds and the user's templates were spread over a long submenu, a
grid of icons and a separate list, none of which says when to use which chart.

## Decision

**Shortcuts**

- `extension/Accelerators.xcu` gives six commands a Ctrl+Shift key, in Impress only: insert chart (I),
  edit data (D), copy format (T), apply format (A), same scale (H), update all links (L).
- A key must be free, globally and in Impress, in every UI language we ship. Checked in the
  `Accelerators.xcu` of LibreOffice 25.8, 26.8 and master, which lists all languages. Ctrl+Shift+H
  is taken in Hungarian only. Repeat the check before a release and when a language is added: with
  the extension installed, our value hides LibreOffice's.
- Only the `en-US` value is set; other UI languages fall back to it. A key the user assigns wins.
- Not used: Ctrl+Alt (AltGr), Ctrl+Shift+E and U (Linux input methods), function keys.
- `core/shortcuts.py` holds the same table for the sidebar's tooltips; a test compares both.

**Gallery**

- `InsertChart` opens one dialog with every chart kind and template: search, preview, and one
  sentence on when to use it. `InsertChart?kind=gantt` inserts without the dialog.
- `core/gallery.py` is the content and the search: every word must start a word in title, keywords or
  hint, without case and accents; matches in the title come first. Keywords are messages, so
  translators can add their own. The English title always matches.
- Variants (100 %, doughnut) are keywords, not entries: the sidebar switches them.
- Previews are drawn by `scripts/make_previews.py` from `layout_chart` and the sample data, with grey
  bars for texts, and are committed. At run time, plain Python would be too slow.
- The gallery is the first entry of the submenu, the toolbar and the sidebar. The ten insert buttons
  of the toolbar stay for one release; then decide.

## Consequences

- A new chart kind needs a hint, keywords and a preview; `tests/core/test_gallery.py` checks them. A
  changed layout or sample needs `make_previews.py` again, which no test notices.
- To check by hand: the dialog with the keyboard only, in light, dark and high contrast, with no and
  with 50 templates; the keys on a German and an English keyboard, also while a text is edited.
