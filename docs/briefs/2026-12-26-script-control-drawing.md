---
id: brief-2026-12-26-script-control-drawing
kind: brief
track: T2
status: open
read_first:
  - CLAUDE.md
  - ~/src/drafts/sketch/promotion-script-control.md
  - ../graphkit-core/docs/briefs/2026-12-26-script-control-rules.md
  - src/qt_graphkit/widgets/guide.py
  - docs/style-guide.md
---
# Brief: the script control - how it is drawn

**Acting repository:** qt-graphkit. **After** graphkit-core's `brief-2026-12-26-script-control-rules`; **before**
qt-graphkit-app's `brief-2026-12-26-script-control-in-the-bar`.

## The task
1. **A `ScriptControl` widget** that a host seats where it likes: the place in words; Restart, Go back, Pause or Carry on,
   Repeat, Skip this one, Leave script, as icons of the app's one family with tooltips and accessible names; Show narrative;
   settings; the pace. It draws what the core says and calls the core's moves. With less room it says less, in the core's
   short words; every move stays.
2. **The narrative** is the guide's callout. `GuideDisplay` learns a second place for it: above the control, wide and low;
   beside the pointer stays as it is. Its size is the callout's own setting, not a value changed in the module.
3. **The way on** is at the callout's bottom right. With the narrative off the callout has that one button and no text, and
   Space still reads the rest aloud.
4. **A quick fade** (150 ms in the draft) when the words change. A press during it is not lost.
5. **The settings** (at the bottom or following the pointer, a blinking pointer) open above the control, by themselves when
   a script leads and there is no voice, once per run.
6. **The line for why** after a skip: above the narrative, so that nothing moves when it goes. Clicks and keys in it are the
   guide's own and pause nothing.
7. **The marker** at the top stays for an agent that guides without a script, and for a host that seats no control.
8. `docs/sequences.md` says how a host uses it; the decision is recorded with the core's.

## Done when
- Tests in a hidden window, in both schemes: each move; a step that waits; paused; no voice; narrative off; a skip with and
  without a reason; left and taken up again; and that **the widget can be made while the window is already shown** (the
  draft crashed there).
- Pictures beside the draft's (`placing-2-0-settings`, `-2-0-follows`, `-2-0-paused`, `-3-why`, `-4-button`, `-5-narrow`).
- `test_guide.py` and `test_talk_panel.py` pass for a host without the control.

## Not in this brief
Where the control stands in the app, and the squashing start button: that waits for the pointer's palette.
