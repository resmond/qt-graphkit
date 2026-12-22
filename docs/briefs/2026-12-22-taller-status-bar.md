---
id: brief-2026-12-22-taller-status-bar
kind: brief
track: T2
status: in-progress
read_first:
  - src/qt_graphkit/widgets/card.py
  - src/qt_graphkit/widgets/receding.py
  - src/qt_graphkit/widgets/overlays.py
  - src/qt_graphkit/widgets/mwidget.py
  - ../qt-graphkit-app/src/qt_graphkit_app/appearance.py
---
# Brief: let the host make the status bar taller; what sits in and over it follows

**Asked by:** qt-graphkit-app (the owner, 2026-12-22). **Acting repository:** qt-graphkit. **Goes first:**
the app's side waits on it.

## Why

The owner, 2026-12-22, on the window's bottom bar: its text is too small, its contrast too low, it needs
empty space below it so reaching for it does not bring up the taskbar, and messages at its bottom left
need twice the text size. The app has these on its side, uncommitted in qt-graphkit-app's working tree:
`appearance.status_bar_qss` (the desk's colours, messages at 2x the panel text, the bar's controls at 1.3x),
`STATUS_MARGINS` (14 px below), and a `StatusStrut` item that holds the bar open to its message font.

That passing messages later become a stack of message bubbles was also agreed, as a separate piece of work
(graphkit-core first). It is not part of this brief.

## What stops it

Seen offscreen with the app's change in place:

1. **The talk card resets the bar's height.** `MWidgetCard.place` (`card.py`, `bar.setMinimumHeight(chip.height()
   + 4)`) sets the status bar's minimum height on every placement. An explicit minimum overrides the bar's
   own `minimumSizeHint`, so the bar stays at 32 px whatever the host puts in it, and the larger messages are
   cut off.
2. **What stands over the bar does not follow its height.** With the bar forced to its real height (77 px),
   the talk chip (`receding.Chip`) and the graph view's `MessageBubble` (`overlays.py`) were drawn where the
   old bar was, overlapping the new one. Check whether they move on a later layout pass, or only on a resize
   of the window.
3. **The bottom bar's buttons keep their small text.** The `MWidgetBar` behind the app's bottom bar (Talk
   panel, Quick note, Console) has its own style sheet, which wins over the font the status bar gives what
   sits in it. The zoom controls (the app's) do follow.

## The task

1. The card makes room for its chip without lowering the bar: `max(chip.height() + 4,
   bar.minimumSizeHint().height())`, or a strut of the chip's height, as fits how the chip is placed.
2. The chip and the message bubble place themselves again when the status bar's geometry changes (an event
   filter on the bar, as the room helpers already find it), not only when the window or view is resized.
3. An `MWidgetBar` in a status bar takes its text size from what its host sets (the inherited font, or a size
   the host passes), keeping its own colours and spacing.
4. Tests (offscreen): a status bar holding a taller item stays that tall after the card places its chip; the
   chip sits inside the bar after the bar grows; the bar's buttons take a larger font given by the host.

## Done when

- The tests pass and qt-graphkit-app's status bar change, committed on its side, shows on screen with nothing
  overlapping: the bar at full height, the chip inside it, the bottom bar's buttons at the larger size.
- Reported back to the qt-graphkit-app session that finishes the styling.

## Built 2026-12-22

- **The bar's height:** `MWidgetCard._make_room` sets a minimum only while the bar's own content is lower than the
  chip needs, and keeps a larger one the host set. The chip stands in the bar's contents rectangle, so clear of the
  host's margins.
- **Following it:** `overlays.StatusBarWatch` says when the bar's size, place or content changed; the cards, the
  capture bar and a `MessageBubble` over a main window place themselves again. The graph view's own bubble already
  followed, one layout pass later.
- **The buttons:** `MWidgetBar` has no style sheet of its own. Its buttons lost the host's font whenever the bar was
  drawn again (Qt hands a style sheet's font only to the children there at the time); the bar now gives it to them.
- **Tests:** `tests/test_status_bar.py`. The app's `status-bar-wip` branch (3ed381b), run offscreen from a copy at 100%
  and 150% text: the bar at its full height (62 and 83 px), the chip inside it, the buttons at the larger size.

Left: the app commits its side, and the owner's look at it on the screen. The chip's own text does not grow with the
bar: the talk panel's font sets it.

## Not in this brief

The message bubble stack (its own briefs, graphkit-core first). The app's colours, sizes and margins (the app's).

## Note

`brief-2026-12-21-talk-chip-click-and-readable-card` (in progress) also changes `card.py` and the chip; finish
or pause that one first, or fold this into it.
