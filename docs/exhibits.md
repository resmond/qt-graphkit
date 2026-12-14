# Exhibits: view, point and comment, without changing the thing

An exploration for the near term, written 2026-12-12. The first use, code with comments and guided
review, is built (decision D41; the name *exhibit* is a working name). Everything else here is a
proposal to try, not a decision. What each widget can do is in `rendered-pages.md`; decisions are in
`decisions.md`.

## What is built, and what it taught

| Part | Built as |
|---|---|
| Code | `graphkit_core.exhibit`, drawn by `qt_graphkit.widgets.evidence` |
| Places | `lines=1757-1759` and `lines=1758;text=word`. The word is the first one like it on the line |
| Verbs | `exhibit_show`, `_look`, `_read`, `_shade`, `_comments`, `_comment`, `_close`. `describe` became part of `show` and `look`; `point` is the guide's own (`guide_point` with `code:lines=1758`), so there is one pointer and one set of rules for it |
| What comes back | asked for with `exhibit_look`, not sent: an agent that asks gets the state as of now |
| Comments | as below, one file of events for each commented file; moved or detached, never guessed |
| Modes | *Comment* only, for every exhibit. The others wait for an editor |
| Proposed change | `graphkit_core.exhibit.change*` and `graphkit_core.review`, drawn by `qt_graphkit.widgets.change`; judged in qt-graphkit-app's Review panel (D45, provisional) |
| Guided review | in qt-graphkit-app's Lenses panel: claim and its rule, code, doubt with similar earlier verdicts, verdict |

- **Numbers help in conversation.** An exhibit keeps its number while the app runs, also when it is closed and
  shown again, so "exhibit 2" does not change its meaning.
- **The claim has to stay in view.** At first the code window opened over the panel with the claim.
  Until the person places it, it now stands beside that panel.
- **The last claim's code must go** when the next claim is picked, unless it is pinned or a comment
  is being written there. Otherwise one claim is read beside another's code.
- **A button must say what it accepts.** After the doubt, "Accept" could mean the claim or the doubt.
  The buttons now name the claim, which stands in one line above them (D44).
- **A claim needs its rule, and the person their own memory.** The first real review accepted a kind
  of claim that had been rejected twice. The rule is now on the page, and verdicts on similar
  claims come before the decision, not after it (D44).
- **A change is code too.** A diff is drawn as one flat list of rows, so clicking, commenting, finding
  and pointing work as they do for code. People see a file, a side and a line, never a row (D45).
- **One colour, one meaning.** Red and green mean removed and added. Evidence and doubt are a bar in
  the margin and a word, so that they can stand on a changed line; what the person clicked is
  outlined. Even the code's own colours avoid red and green there.
- **The change is first seen with nobody's opinion in it.** Evidence and doubt are marked from their own
  steps on.
- **An answer that says "nothing" needs no evidence line.** Counting that as missing evidence would
  have raised doubt about right answers.

## The strategy

An **exhibit** is something put in front of a person and an agent so that both can look at it, point
at it and comment on it, while the thing itself is never changed. As in a court: it has a number, a
known origin, and nobody writes on the original.

It is the *low* half of a high/low pair:

| | Exhibit (low) | Editor (high) |
|---|---|---|
| For | looking, pointing, commenting | changing the thing itself |
| Saves | comments, kept apart from it | the content |
| Built from | data, a template or a stock widget | a full editing component |
| Agents | may show, point and comment | only with the person's approval |

**Exhibit first:** start with an exhibit; go to an editor when changing the thing is the purpose. Both
take the same content, places and comments, so going up keeps where you were.

## Kinds

One pattern, one adapter per kind. *Tested* means: address to place on screen, click back to address,
and go there were run on PySide6 6.11.3, hidden, with simulated events.

| Kind | Widget | Smallest things to point at | State |
|---|---|---|---|
| Code, configuration, log | rendered page | line, range of lines, word | built (code) |
| Grid (table, spreadsheet, query result) | `QTableView` | cell, row, column, rectangle | tested: 100,000 rows shown in 17 ms, go to a cell in 3 ms |
| Picture (PNG, screenshot) | `QGraphicsView` | pixel, rectangle | tested |
| Vector drawing (SVG) | `QSvgRenderer` in a `QGraphicsView` | an element by its `id`, rectangle | id to place tested; click to id needs our own search through the boxes |
| Graph | the graph view we have | node, edge | exists: the guide already points at nodes |
| Document (work item, note, rendered Markdown) | rendered page | heading, paragraph, quoted text | as code |
| Comparison (before and after) | rendered page, one column | line on either side, word, file | built for a proposed change (provisional); side by side not tried |
| PDF | `QtPdf`, in PySide6-Addons | page, rectangle | not tried; a larger install |
| 3D model | the host's own (FreeCAD) | face, edge, vertex | not tried; the host must do it |
| Sound, recorded voice, a trail | a time line | a moment, a span | not tried |

## One grammar

### Places

A place is an exhibit and an address in it. Use what standards say where they fit:

| Address | Means | From |
|---|---|---|
| `lines=1757-1759` | lines, counted from 1 as people see them | ours. RFC 5147 (`line=1756,1759`) counts from 0; convert on export |
| `lines=1758;text=touchedObjs` | a word on a line | W3C text quote selector |
| `cell=4,1-6,2`, `row=5-7`, `col=2` | cells, counted from 1 | RFC 7111 |
| `xywh=160,120,320,240` | a rectangle in pixels | W3C Media Fragments |
| `id=pocket` | a named element of a drawing | SVG |
| `src/a.h;new=49`, `src/a.h;old=49-50` | lines of a file after and before a change; the path alone is the file | ours |
| `node=...` | a node of a graph | ours |

### What an agent (or a script) can do

The same few verbs for every kind, so a model learns them once. A kind that cannot do one says so.

| Verb | Does | Effect |
|---|---|---|
| `show` | open an exhibit at a place | view |
| `describe` | what it is, its parts, its origin, what it can do | read |
| `read` | the content at a place, as data | read |
| `look` | which part is in view, what is selected, where the person rests the pointer | read |
| `point` | glide there; the one pointer of the guided display | view |
| `shade` | give places a role (evidence, doubt, focus), not a colour | view |
| `comment`, `comments` | add one; list them by state, place or author | write, read |
| `close` | put it away | view |

### What comes back

`clicked`, `selected`, `rested` (the pointer stayed), `moved` (a new part is in view, after it
settles), `commented`. Each carries a place, and says who did it: the person, or our own movement.

### Fitting MCP

- An exhibit can be an MCP **resource** (a URI, a type, annotations); changes can be subscribed to.
  The verbs are tools; read-only ones say so with `readOnlyHint`. That is a hint: our own rules on
  effects decide.
- **MCP Apps** is an extension in which a tool brings an HTML page that the host shows in a sandbox
  and that talks back. A rendered page is nearly that already. Worth a trial: the same exhibit inside
  a chat or VS Code, without the app. Host support varies.

## Modes

Who may do what is set per exhibit, shown on it, and changed only by the person.

| Mode | A person may | An agent may |
|---|---|---|
| **Look** | look, select, copy | show, point, shade |
| **Comment** | also comment | also comment, marked as the agent's |
| **Suggest** | also write a proposed change, kept beside the thing | the same |
| **Edit** | change it, in an editor | change it, each write approved |

## Comments

A comment is saved, belongs to a place, and is not a *mark* (a temporary number on the screen) or a
*verdict* (a decision on a claim). Turning a mark into a comment is one click.

- **What it holds:** the place, the text at that place, its fingerprint, the exhibit's revision, the
  author (person or agent, and which), the time, what it is for, its state, replies.
- **What it is for** (from the W3C's motivations): comment, question, request for a change, doubt,
  praise.
- **States:** open, answered, resolved, dropped. An agent may answer; only the person resolves their
  own. Nothing is deleted silently.
- **When the thing changes:** look for the same text near the old place. Found: move the comment and say so.
  Not found: keep it, marked as detached. Never guess quietly.
- **How comments are worked through:** one at a time while talking, or as a batch ("go through my open
  comments"), each ending in exactly one of: an answer; an instruction for the next build; a work item; a
  decision draft; a gap in the graph; a note for an upstream report, which a person writes; or dropped, with
  the reason.

## Policies

- **Origin:** every exhibit says what it is, where it came from, at which revision, made by what and
  when, with a fingerprint. Without an origin it can be shown, but not used as evidence for a verdict.
- **The original is never changed** through an exhibit, and comments are never written into it.
- **Content is not instructions.** Text in an exhibit (a code comment, a cell, a web clip) is data to an
  agent, even when it is phrased as an order.
- **Nothing is fetched** by showing an exhibit: no remote pictures, styles or scripts.
- **Private until shared,** as with materials. Comments may be more private than the thing they are
  about, and are exported only on purpose.
- **Attention is personal.** Where someone looks is told only as of now, never logged, with a visible sign,
  and can be turned off.
- **Verdicts stay a person's,** by click.
- **Fair review:** claim, then the thing, then the doubt, so that agreement among models does not stop
  someone from looking; now and then, check a claim that nobody doubts.
- **Not by colour or sound alone:** a shade also has a word, a spoken line also has text.
- **Size:** show a part, say that it is a part, load more when asked.
- **Licence:** say when something is upstream's, and under which terms, before it is exported.

## More that fits

- **Linked exhibits:** pick a row and its line of code and its graph node light up too ("brushing
  and linking" in the literature).
- **Follow me, either way:** the person follows the agent's view, or the agent the person's, and
  anyone who scrolls by hand has left until they press Back.
- **An exhibit list:** what was shown in this session, numbered, to go back to.
- **Replay:** showing, pointing and speaking with their times are nearly a recorded tour, which is
  what help scripts and decks need.
- **The same exhibit elsewhere:** a page in VS Code, a browser, a slide or a report.

## Questions to try

1. Does one set of verbs hold for a second, quite different kind? Try the grid next: no new verbs allowed.
2. Can a small local model use the verbs without help? Count its mistakes.
3. Do comments find their line again across real revisions of a file? Measure on a file's history.
   (Tested so far on small made-up changes only.)
4. Is MCP Apps a shorter way to VS Code than our own web view?
5. Which kind is worth an editor first?

## Order proposed

1. Code, with comments and guided review (built; to be used for real next).
2. Grid, to test the grammar. Query results are there already.
3. Picture and vector drawing: window pictures with marks are the first use.
4. Linked exhibits. Then the editor, for the kind that asks for it most.

## Established terms and sources

Pointing to share a reference is *deixis*; comments kept outside the content are *stand-off
annotation*. W3C Web Annotation Data Model (Recommendation, 2017); W3C Media Fragments (2012); RFC 7111
(CSV fragments, informational, 2014); RFC 5147 (text fragments, 2008); Model Context Protocol
(resources, tool annotations; MCP Apps extension), read 2026-12-12.
