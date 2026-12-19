# 0042. Grouped menu and messages in an info bar

- Status: accepted
- Date: 2026-12-19

## Context

The LibreCharts menu had grown to 49 entries in one flat list, and several commands were reachable
only from the sidebar or a context menu. Nearly every message, also "Chart format copied", was a
modal box that had to be clicked away.

## Decision

**Menu**

- Two levels: *Edit chart data*, then the submenus *Insert chart*, *Elements*, *Data*, *Format*,
  *Annotations*, *Arrange*, *Agenda* and *Document*. Commands that need a single series, label or
  annotation stay in the context menu and the sidebar. Command URLs did not change.
- LibreOffice sorts the nodes of a configuration set by the length of their name and then
  alphabetically. All node names on one level of `Addons.xcu` therefore have the same length
  (`m01`, `m03_01`); a test checks it. Names such as `t1`, `t1b`, `t2` put the toolbar in the wrong
  order.
- A submenu has no command URL, so the build cannot find its title by command. `ADDON_GROUPS` in
  `core/messages.py` maps its node name to a message key.

**Messages**

- `ui.show_info` shows one LibreCharts info bar per window; the next message replaces it. Success
  messages (`done=True`) go away after 6 seconds, hints and errors stay until they are closed.
- A modal box remains for questions and for reports of several lines. It is also the fallback when
  no info bar can be created, which is the case for about a second after a document is opened: a
  message must never get lost. Without a visible window the message is printed.
- Pick mode, *Move labels*, changed links and the simulation keep info bars of their own.

## Consequences

- A new menu entry needs a name as long as its neighbours'; a new submenu needs an `ADDON_GROUPS`
  entry.
- Info bars that must appear while a document is being opened go through `ui.when_ready`, which
  retries on the main thread.
