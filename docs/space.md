# Space: who gets how much of the window, and when

An exploration, written 2026-12-12 after a code view opened far too small to read while the rest of
the window kept its size. **Steps 1 and 2 of the order below are built (D43)**, behind a setting that
is off; the rest is not decided.

## The problem

Each panel decides its own size, so a panel that matters now cannot get room from those that do not.
What is needed: something comes into focus, asks for the room it needs to work, the others give way in
an orderly manner, and it all goes back afterwards.

## Words

| Word | Means | Why not another |
|---|---|---|
| **form** | One way a panel can show itself, from full to a strip to hidden, with what it can do in that form | The graph already draws nodes in forms (dot, name, card, expanded): the same idea |
| **bid** | What a panel asks for in one form: the least size that works, the size it would like, and how useful that form is | "Claim" already means a statement under review |
| **grant** | The place and size it gets | |
| **interest** | How much a panel matters now: 1 for the focus, less for what is tied to it, little for the rest | The graph's interest tiers: focus, context, background |

## The computation

1. **Something changes:** the focus, the window's size, a panel opened or closed.
2. **Interest** is worked out from the focus and from ties ("the code belongs to the picked claim").
3. **Bids go up.** Each panel offers a short list of forms. A row or column adds up its children's bids
   and offers the sums to its own parent.
4. **Choice at the top.** Find the best set of forms that fits: the focus first, then the rest.
5. **Grants come down.** Each row or column shares out what is left over, most interesting first.
6. **A grant can start the next round, inside:** a panel given more room chooses a richer form for its own
   parts by the same steps. Information flows up and down once per change, never in circles: a panel may not
   answer a grant with a new bid.

## A first trial

A model of five panels, 288 combinations of forms, three window sizes and three focuses: about 1 ms for
each decision in plain Python, so trying every combination is enough at this size. With the code in focus:

| Window | Code gets | What gave way |
|---|---|---|
| 3440 x 1380 | 43 % | nobody; everything stayed full, with less slack |
| 1920 x 1000 | 52 % | the graph became a small map |
| 1280 x 700 | 70 % | the lens panel became a list; graph and properties strips |

What it got wrong, and so what it taught:

- **A plain sum of usefulness lets the bystanders outvote the focus.** On the small window, browsing the
  graph left the graph a small map, because three full side panels were worth more together. So the focus
  gets its least useful size *first*, then the rest share.
- **A title took a whole column.** Small forms need their own place (a strip along an edge, a shelf).

## Rules to start from

- **Focus is an act, not a hover:** a click, a key, an opened panel, or the agent's pointer arriving in a
  guided display. A pointer passing over changes nothing, or the window would never be still.
- **The person's hand wins.** A size or form set by hand is kept until they let go of it (Pin).
- **Nothing under the pointer moves** while it is being used, and no text box being typed in.
- **Change costs something:** of two nearly equal answers, the one nearer to now wins.
- **Back again:** when the focus ends, the earlier arrangement returns.
- **Movement is short and shows where things went;** it can be turned off.
- **Forms are few:** full, partial, strip, hidden. Each says what it can do, so that an agent can ask for a
  form that can do what it is about to explain.
- **Never below the least useful size:** then a smaller form, not an unreadable one. The measure for text is
  what can be read: for code, about 100 characters by 25 lines at the person's text size.

## What others have done

| Idea | From | For us |
|---|---|---|
| Interest is importance minus distance from the focus | Furnas, generalized fisheye views, 1986 | the interest number; the graph view uses it already |
| Limits go down, sizes go up, the parent places | Flutter's layout rule, one pass each way | the order of the steps. Here, choices go up where Flutter passes one size |
| Choose widgets and layout together, as the least effort that fits the device | SUPPLE, Gajos and Weld, 2004 | bids with a usefulness; search with limits if the number of panels grows |
| Least and preferred sizes, stretch | Qt's own layouts | the sizes inside a form. Qt has no choice between forms |
| Rules on the size a component was given, not the whole screen | container queries in CSS | step 6 |

The last row and the one on Qt are from general knowledge, not looked up for this note.

## Where it goes

Rules and arithmetic in graphkit-core, with no UI: panels, forms, bids and interest in, grants out, tested
with window sizes as examples. The view component only applies grants and animates. The rules for one
window (the tree, the ties, the forms) are data, so a host can bring its own.

**Who is in the sum at all** is decided before it (D47): one *stage* at a time. With a review or a member's
code on the stage the graph has left the view, so it bids for nothing: the panel beside the code gets a
wider full form and the code gets all the rest. `review_plan(..., graph=False)` is that plan.

**Small forms need their own place,** and not every panel bids. A *tool* such as the talk panel rests as one
line in the status bar and opens over the others (D48). It never takes room from them, so a pointer coming
near it can change it without breaking "focus is an act".

## Order proposed

1. The core function with the two lessons built in, and the table above as its tests. *Done
   2026-12-12: `graphkit_core.space`*
2. Lenses, code and graph only, switched on by a setting. *Done 2026-12-12, to be tried*
3. The other panels; then the nodes' own forms by the same steps.

## What step 2 does at the three sizes

In the app, with Lenses and the code window open, at the default panel text (140 %). Characters and
lines are what the code page shows.

| Window | Code in focus | Graph in focus |
|---|---|---|
| 3440 x 1380 | 120 by 54; Lenses full, the graph beside them | all full; the code 100 by 54 |
| 1920 x 1000 | 120 by 35; Lenses full, the graph covered | Lenses full, the code a strip |
| 1280 x 700 | 99 by 19, all the room there is; Lenses a strip | Lenses and the code strips |

On the small window the code's own controls take the height that 25 lines would need at that text size.

## Open questions

1. One arrangement for all work, or a saved one per activity (browsing, guided review)?
2. Does the graph stay the ground under floating panels, or become a panel among others? *(Step 2
   keeps it the ground, with a size it must have free when it has the focus. Since D47 it is the ground
   only while it has the stage.)*
3. Two monitors: one budget each, with a panel sent across?
