---
id: brief-2026-12-27-panels-and-cards-follow-the-patterns
kind: brief
track: T2
status: done
closed_by: qt-graphkit@1dbe5b9
read_first:
  - CLAUDE.md
  - ../graphkit-core/docs/briefs/2026-12-27-component-descriptions-and-arranging-engine.md
  - ~/src/drafts/requirements-shaping-tools/next-step/design-target-1.md
  - ~/src/drafts/requirements-shaping-tools/next-step/term-sheet-3.md
  - ~/src/drafts/requirements-shaping-tools/next-step/slice-1.md
  - ~/src/drafts/requirements-shaping-tools/next-step/components/README.md
  - ~/src/drafts/requirements-shaping-tools/next-step/components/inventory.yaml
  - src/qt_graphkit/widgets/mpanels.py
  - src/qt_graphkit/widgets/card.py
  - src/qt_graphkit/widgets/mwidget.py
  - src/qt_graphkit/widgets/room.py
  - src/qt_graphkit/widgets/bottom.py
---
# Brief: panels and cards follow the patterns

**Acting repository:** qt-graphkit. **Second of three.** It starts only when graphkit-core's
`brief-2026-12-27-component-descriptions-and-arranging-engine` is done, because that brief settles the words of the description.
qt-graphkit-app's `brief-2026-12-27-the-windows-rules-become-operations` comes after this one.

## Why
The owner decided on 2026-12-27 that cards and panels are one kind of component, described in their spec file, and that the
first cut of bringing components into line is all panels and cards. graphkit-core's brief gives the description, the values that
know who set them, and an engine with its first operations. This brief makes the widgets of that first cut use them.

The component scan (`read_first`: the inventory, its share "W1") found in these nine files:
- **Five sets of words** for how much shows: the card's label, peek, open, expanded; a section's open and folded; a panel's shown,
  hidden, shrunk and held; the room maker's hidden, strip, part, full, wide; the unfolding body's numbered levels.
- **Six ways of knowing the person's hand:** a signal, a flag, a comparison with where it opened, a callable asked of each control,
  a level the hand is at, the person's own layer in a store. None says who set a value.
- **The same rule several times:** nothing moves under a pressed mouse (three places); wait until the event at hand is over (eight
  zero-delay timers); kept inside the window (four clamps); a glide (twice, with two lengths and two curves).
- **No route for a script or an agent** to a card's level, zoom, corner or pin, though the desk's panels have one.

## What it covers
The nineteen records of the scan's first share: the panel desk, a desk panel and its sections, the dock-like handle, the text and
zoom buttons, the MWidget keeper, bars, the menu bar, cards (resting, spec-built, the talk panel's), the layout editor, the
bottom line's arranger, the room maker, the stage's ground and path line, the folding lists, and the unfolding card body.

## Before writing
1. **Read what graphkit-core's brief settled:** D88 in `docs/decisions.md`. It is done (graphkit-core `ce4714e`). In short: the
   block is `describes`, its keys joined with underscores; sizes are in characters wide by lines high; the engine picks each
   component's level and the desk places; `graphkit_core.components` holds the words, the values, the events and the engine.
   **D88 leaves three things to this brief:** the host tells the engine when an activity ends and when a pin is let go
   (`Engine.release`), until an event is agreed for each; and whether a level needs a least and wished size of its own.
   **Its first "left open" point is settled by the owner, 2026-12-27:** what follows from the person's own act may change what a
   script or an agent set, and still carries no hold of its own. So when an agent opened a panel and the person asks for another at
   its place, the agent's goes. Do this in graphkit-core first, with a test, and add it to D88.
2. **Go through with the owner what the person will see change.** Everything else is meant to look as it does now.
   - What the person set by hand is no longer changed by an agent or a script on the desk; what is refused is said.
   - Panels, cards and the room maker glide with one length and one curve, and all of them honour "reduced motion".
   - A script and an agent can reach a card's level, pin and place.
3. **Ask which pattern goes first.** The order below is a proposal; each step leaves every test passing.

## Settled with the owner, 2026-12-27
- **graphkit-core first:** done, `2a01bf3` (what follows from the person's own act may put away what an agent set).
- **A change refused because the person set it** moves nothing. One quiet line says why and offers a button to allow it; pressing it is
  the person's own act, so the change is then made.
- **One glide:** the desk's (`design.MOTION_MS`, 220 ms, slowing at the end), none with "reduced motion". A card glides only when
  something moves it aside; it opens and closes at once, as now.
- **The order:** pattern 1 with pattern 8, then 2, 3, 4, 5, 6 and 7.
- Told to the owner, with no objection: who set what is kept in memory only, as today (keeping it changes the saved layout's
  format); and the widgets supply what today's code says as defaults here, while the app's spec files get their `describes` blocks in
  the app's own brief.

## The task
One pattern at a time, for all the components above. Logic that leaves a widget goes to graphkit-core without a copy, with its
tests, as that repository's rules say.

1. **It declares itself.** What arranges a component is read from its description: the levels it can take, its least and wished
   size, where its bands end, what it opens on and after how long it goes back. The constants that say these today leave the widgets.
2. **One set of words for how much shows.** A widget takes and tells the sheet's levels through graphkit-core's one mapping. Its
   own words stay only where it draws.
3. **One door for verbs.** Cards, bars and the room maker take verbs as the desk's panels do: a person's click, a script and an
   agent ask in the same way, each saying who it is by. The second description of a panel in the dock-like handle goes, or
   becomes a view of the first.
4. **One channel for events,** each with who it was by and through what. It replaces the hooks the room maker and the folding
   lists reach the guide through, the callable the bottom line asks of each control, and callbacks a host assigns to a card.
   A press on a component's own close, float or shrink button is told as that, not as work in it.
5. **The hand is reported, not judged.** A drag, a resize, a fold or a pin by the person is an event; graphkit-core keeps who set
   what and what lets go of it. The six private ways go. One of them is stored and read nowhere (`UnfoldingBody.by_hand_before`).
6. **It does not arrange itself.** In these files: the guard against moving under a pressed mouse, the four clamps, the two
   glides, the receding timers, and the zero-delay timers that wait for the event at hand. Three arrangers can place one
   floating card today (the desk, the room maker, the bottom line or the card itself); one remains.
7. **It draws; the logic is in graphkit-core.** The scan names what is still in these widgets though a module exists for it: a
   card's placing; the path line's own shortening ladder; which part of a title is cut; the folding lists' timing of a pick;
   what counts as an act of focus for the room maker; the rule that an unfolding body is never smaller than it has been; the
   desk's routing of wheel and keys.
8. **Built on another, it says "as X, but".** The spec-built card and the talk panel's card are the resting card, but; the
   unfolding body is the card body, but. The description inherits and says the difference.
9. Record it as the next free decision in `docs/decisions.md`.

## Done when
- **The gathered behaviours of these files still hold.** The inventory cites them by id for each record; go through that list and
  say for each: holds, or changed on purpose (point 2 of "Before writing").
- **No timer or animation for arranging is made in these files** apart from drawing one that graphkit-core asked for; the scan
  counted fifteen.
- **No private flag for the person's hand remains** in these files.
- **A test drives a card by the same door** a person's click uses, as a script and as an agent, and the agreed order holds: what
  the person set is not changed, and that is said.
- **The existing tests pass,** with `lint-imports`, `ruff check` and `ruff format --check`; qt-graphkit-app's tests pass against
  this, with only the changes its own brief expects.

## Not in this brief
- What lies over the window (the guide's layers, bubbles, the action ring), code windows, the explorer, notes and the graph
  view: later cuts. Two rules of the design target wait for them: following a target, and standing clear on a free side.
- The app's window and its rules between panels: qt-graphkit-app's brief.
- Saying a state that needs content; lineage; the inside of the graph view.
