---
id: brief-2026-12-22-popups-in-panels-check
kind: brief
track: T2
status: in-progress
read_first:
  - src/qt_graphkit/widgets/mpanels.py
  - src/qt_graphkit/widgets/overlays.py
  - tests/test_card_readable.py
  - ../graphkit-core/docs/briefs/2026-12-22-popups-in-panels-read.md
  - ../qt-graphkit-app/tests/test_popups_readable.py
---
# Brief: popups opened inside panels read, checked in qt-graphkit

**Asked by:** qt-graphkit-app (the owner, 2026-12-22). **Acting repository:** qt-graphkit. **Goes second,** after
graphkit-core's `brief-2026-12-22-popups-in-panels-read` (the popup rules in `design.py`).

## Why

Menus, message boxes and input dialogs opened from a widget inside a desk panel take the panel's text colour on
the application's ground: white on white in qt-graphkit-app's light theme (the chat box's paste menu, the approval
question, New work item's title). The cause and the rules are in graphkit-core's brief. qt-graphkit sets the
panel's sheet (`Panel`, `mpanels.py`) and draws the floating card, the talk card and the quick-note card.

## The task

1. **The panel's sheet carries the popup rules** in every case: with content styling and plain (`dv.plain`), as
   graphkit-core's brief says they ride (with `chrome_qss`, or a `popup_qss` to append here).
2. **The same for qt-graphkit's own cards** that are not desk panels, if they set a text colour that reaches popups
   (the floating card already has its own content sheet, 885e32b; check the talk card and the quick-note card).
3. **A test** beside `test_card_readable.py`, for every scheme and both app palettes: a context menu of a text
   box, a message box and an input dialog, each parented to a widget inside a `QFrame#mpanel`, read at least
   WCAG 4.5:1 (measure the message and the label, not only the buttons: the panel styles buttons, so they read
   while the text does not).

## Done when

- The test passes, and qt-graphkit-app's `tests/test_popups_readable.py` light-theme expected failures pass (the
  app then drops its `IN_PANEL` mark).

## Not in this brief

The rules themselves (graphkit-core). The status bar and the talk chip's placement
(`brief-2026-12-22-taller-status-bar`).
