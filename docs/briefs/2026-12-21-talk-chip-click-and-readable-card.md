---
id: brief-2026-12-21-talk-chip-click-and-readable-card
kind: brief
track: T2
status: done
closed_by: qt-graphkit@6453554
read_first:
  - src/qt_graphkit/widgets/card.py
  - src/qt_graphkit/widgets/receding.py
  - src/qt_graphkit/widgets/overlays.py
  - src/qt_graphkit/widgets/property_panel.py
  - src/qt_graphkit/widgets/mpanels.py
  - ../graphkit-core/src/graphkit_core/mwidget/design.py
  - ../graphkit-core/docs/briefs/2026-12-21-talk-panel-opens-when-asked.md
---
# Brief: open the talk panel by clicking its chip; make the floating card's grid readable

**Acting repository:** qt-graphkit. **Goes second:** part 1 needs `Presence.click()` from graphkit-core's
`brief-2026-12-21-talk-panel-opens-when-asked`. Part 2 does not, and may go first.

**Origin:** the owner, 2026-12-21, in a qt-graphkit-app session, with the app on the codegraph source:
- a quick note: "The grid's colors are white on white until data is selected";
- "we need to make the SnL panel only pop up when you click on something in the bottom window bar
  because it keeps popping up from the mouse swooshing by and this is not working."

## Part 1: clicking the talk chip opens the panel

Once graphkit-core's `TALK` no longer wakes on the pointer, the panel opens by key or guide only. The
chip (`receding.Chip`, at the right end of the status bar) already shows a pointing-hand cursor but
does nothing on click.

1. **A click on the card's label opens the card** (`MWidgetCard`, `card.py`): left button release on
   the chip calls a new `click()` that tells `self.presence.click()`, starts the look timer and
   draws, as `open()` does for the key (keyboard into the panel only if `open()` does so today for
   the key; a click need not take the keyboard: follow what `focus_in` is for).
2. If graphkit-core built toggle (second click rests it), wire that; otherwise open only.
3. The chip's tooltip says it: "Click to open" (with the existing words).

**Tests** (`tests/test_receding.py` or `test_unfolding_card.py`, offscreen):
- A pointer moved next to the resting chip (the card's `cursor` stubbed) leaves it resting.
- A click on the chip opens the panel; with the pointer on the panel it stays open past
  `recedes_after`; with the pointer away it rests again.

**Built 2026-12-22**, with the toggle. The label used to hide while the panel was open, which left
nothing to click a second time: it now stays, and the panel stands above it (below it, at the top),
also at the place the person dragged it to. Dragged while open, it stays under the hand. A click
leaves the keyboard where it was; a double click opens the panel only. Tooltip: "Click to open" /
"Click to close". Tests in `tests/test_receding.py`. Left: the owner's look in the app.

## Part 2: the floating card's grid is readable

**Reproduced** in qt-graphkit-app (light theme, demo and codegraph sources): the node properties grid
(`PropertyPanel`, a `QTableWidget` in the graph widget's `FloatingCard`) draws text `#eef1f5` on base
`#efefef`, headers too; only a selected row is readable.

**Cause:** the graph widget sits in a desk panel (`QFrame#mpanel`), whose content style
(`design.content_qss`, applied in `mpanels.py` `_style`) sets `QFrame#mpanel QWidget { color: <panel
scheme text> }` and its item-view and header colours for every widget inside, while the floating
card paints itself with the app palette (`QFrame#floating-card { background: palette(window) }`). The
panel's tone and the app palette disagree, so the card's content gets the panel's light text on the
card's light ground.

**To build:** the card's content follows the card. In `FloatingCard`'s own style sheet (nearer than
the panel's, so it wins), give its widgets the palette's colours: text `palette(window-text)` /
`palette(text)`, item views `background: palette(base)`, headers `palette(button)` /
`palette(button-text)`, selection `palette(highlight)` / `palette(highlighted-text)`. Keep it in
design tokens where `design.py` has them (styling ratchet, D69: no new hard-coded colours; the
ratchet test `tests/test_styling_ratchet.py` must not go up). Check the other overlays with item
views (the message bubble and the action buttons already use `palette(...)`).

**Tests:** render a `FloatingCard` holding a `PropertyPanel` with rows, inside a `QFrame#mpanel`
styled by `content_qss` for each tone (light and dark), offscreen; the grid's text colour and its
background differ by at least WCAG 3:1 contrast, for an unselected row and for the header.

**Built 2026-12-22.** The cause in the app is a little different from the above: the graph panel
is *plain* (chrome only, no `content_qss`), and the app turns on
`AA_UseStyleSheetPropagationInWidgetStyles`, so the panel frame's `color` (its tone's text)
reached the card's widgets like a palette, while their ground stayed the app's. Fixed as proposed:
`FloatingCard`'s own sheet gives its widgets, item views and headers the palette's colours (no
literals; the ratchet holds). Test: `tests/test_card_readable.py` (each tone, light and dark app
palette, plain and content-styled panel; grid row, header and the card's title at 3:1).

## Not here

The app's bottom-bar item, the presence rule (graphkit-core). Other floating cards' looks beyond
readable text.

## Done when

Both parts' tests pass with `uv run lint-imports`, `ruff check`, `ruff format --check` and `pytest`;
and the owner, in the app on the codegraph source, reads the properties grid without selecting a row,
and finds the talk panel no longer opens as the pointer passes the bottom of the window.

## Tried by the owner (2026-12-22)
Part 1: one click on the chip opened the talk panel, a second click closed it (part 2, the readable card, was 885e32b).
