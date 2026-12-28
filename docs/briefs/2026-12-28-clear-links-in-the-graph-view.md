---
id: brief-2026-12-28-clear-links-in-the-graph-view
kind: brief
track: T2
status: done
closed_by: qt-graphkit@250053d
read_first:
  - CLAUDE.md
  - docs/decisions.md
  - ../graphkit-core/docs/briefs/2026-12-28-layout-segments.md
  - ../graphkit-core/src/graphkit_core/segments/flow.py
  - ../graphkit-core/src/graphkit_core/segments/form.py
  - ../graphkit-core/src/graphkit_core/perspective/settings.py
  - src/qt_graphkit/view/lines.py
  - src/qt_graphkit/view/sync.py
  - tests/test_lines.py
---
# Brief: clear links in the graph view

**Acting repository:** qt-graphkit. **After** graphkit-core's `brief-2026-12-28-layout-segments` (done). In `docs/decisions.md` read D91,
D55 (our own lines) and D65 (lines between outlines). One small addition to graphkit-core comes first (step 1).

## Why
In the layered layout a link that skips a layer runs behind whatever stands there, so one node can seem to lead to another it has
nothing to do with. graphkit-core's `flow(..., clear=True)` now gives each such link a course through the gaps between nodes, wrapped
layers and links going back included. Nothing draws it yet.

## Decided by the owner, 2026-12-28
- **Clear links are on request.** Without it a graph looks as it does today.
- **Links run through the gaps between nodes,** not through lanes kept free for them. Many links in one gap lie close together; that
  is known and accepted for now.

## Settled by the owner, 2026-12-28 (the two questions below)
- **Straight pieces with slightly rounded corners.**
- **A view setting for now,** off by default. No switch on the app's View card yet.

## Settle with the owner before writing
1. **How a link looks at the points it passes.** Straight pieces with the corners slightly rounded (suggested), or plain straight
   pieces. Today's long curve is not among them: it would leave the gap and run behind nodes again.
2. **Where one asks for it.** Suggested for this brief: a view setting, off by default, which scripts and the backstage window's
   settings can turn on. A switch on the app's View card would be a small brief of its own, after the owner has seen it.

## What was found while writing this (qt-graphkit 1c2eac7, NodeGraphQt 0.6.44)
- **Nothing in NodeGraphQt has to change.** Every connection is already our `GraphkitLine`, made by `GraphkitViewer`
  (`view/lines.py`), and it overrides `draw_path`. A link through points is one more way of drawing there.
- **One place calls the layout:** `ViewSync._layered` (`view/sync.py`), used by `ViewSync.layout`, sometimes twice in a row.
- **Ports need not stand in the middle of a side.** A course is reckoned from the middle; in a trial on 400 random graphs, links that
  started and ended at any other height on the same sides still ran behind nothing, as long as the end pieces are straight.
- **A line stands for every edge between its two ports,** and two nodes can be joined by several port pairs. `flow` counts a link
  between two items once, so such lines share a course and would lie on each other between their ends.

## The task
1. **graphkit-core, a change and commit of its own:** `ViewSettings` gains `clear_links` (off) under `[layout]`, with its text, read and
   written like the others. The present settings are all numbers with bounds: see how the parser and the backstage tuning take a yes or
   no. An old settings file still loads.
2. **Take the courses.** With the setting on, `_layered` asks `flow` with the same nodes, edges, sizes, gaps and aspect as now, the text
   viewers' extra nodes included, and keeps each course with the places it belongs to. With it off, or with a placer, a perspective that
   arranges, or a pose, nothing changes. `Shape` starts at (0, 0) with its courses, so nodes may stand up to a gap further down or right.
3. **Draw them.** A `GraphkitLine` that has a course runs from its port, or from the outline's right side (D65), through the points,
   to the other's left side.
   - A course says "leaves right, enters left". A type whose ports stand on the top and bottom, or an outline with a fixed `entry` or
     `exit` on another side, is drawn as today.
   - The arrow and the label find their place on the new path. NodeGraphQt puts its arrow in the middle of a path, which is now often
     in a gap beside other links; if that reads badly, show the owner before moving it.
   - Lines that share a course are set slightly apart, or the closing note says that they are not.
4. **Let go of a course when its places no longer hold:** a person moves one of its two nodes, a node changes size, a placer takes
   over. The line is then drawn as today until the next layout. While nodes glide, lines are drawn as today and take their courses as
   the glide ends.
5. **The record:** the next free decision in `docs/decisions.md` (D92 when this was written), experimental.

## Done when
1. **Off is today:** with the setting off every node's place and every line's path is what it was, shown by a test.
2. **On hides nothing:** in a hidden window, on a graph with links that skip layers, one that goes back and a layer that wraps, no line's
   drawn path crosses the inside of a node it does not belong to. Checked on the path that is drawn, rounded corners included.
3. Tests show that a course is let go of when its node is moved, and that a glide ends with the courses in place.
4. Hover, selection, picking and the label work on such a line.
5. Turning it on for a graph of 1,000 nodes adds no wait a person notices; say what was measured.
6. The checks in `CLAUDE.md` pass here and in graphkit-core, and qt-graphkit-app's tests pass unchanged against both.
7. **The owner has seen it** on a real graph, on and off. Pictures of both go with the closing note.
8. The brief is marked done with `closed_by`, and the note says whether a switch on the app's View card is worth a brief.

## Not in this brief
- Making links in one gap easier to tell apart (bundling, colour, more room), and counting crossings between links.
- Links in arrangements, poses, nests and the authoring view.
- A setting for the look of corners, and stepped links with right angles.
- Routing a link anew while a person drags a node.

## Closing note, 2026-12-28
Done: graphkit-core 7c3fbc0 (the setting), qt-graphkit 848f383 and 250053d. Decision D92. Pictures: `docs/pictures/clear-links-*.png`.
- **Seen by the owner** in the app on the imports between this package's modules, on and off. Asked for: the arrow at the end of the line.
- **Speed.** A layout at 1,000 nodes and 2,000 links takes 0.45 to 0.6 s with it on. A person can notice that; the owner accepts it.
- **Lines that share a course** run up to 5 to either side of it, less where the gap is full.
- **Other than asked:** a node put back exactly where it was takes its lines' ways up again at once, without a new layout.
- **Still weak:** in a busy graph many lines fill one gap and are hard to tell apart.
- **A switch on the View card** is worth a small brief if clear links are turned on and off often; the owner has not said yet.
