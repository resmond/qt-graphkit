# Cascades: what a panel's rows are built from, and editing it in place

A panel that shows rows can have them built from a few rules, which a person changes on the panel itself. This page is for
someone who uses such a panel, and for someone who hosts one. The terms are in the [glossary](glossary.md).

The first panel made this way is the **outline panel**: a draft of an axis as rows (`graphkit_core.outline`,
`qt_graphkit.widgets.outline_panel`; in qt-graphkit-app, Source > Open a draft outline).

## For who uses it

- **Turn on *Design anchors* in the panel's ⋯.** An @ stands beside each fold mark, and one in the panel's head. Until they are
  off, the panel does nothing by itself: a change to its file is shown afterwards.
- **An @ on a row opens the clause for the rows under that row; the one in the head, the clause for the rows off the root.** The
  clause card opens beside the panel. The rows it takes have a blue ground, and those that only have something from it a fainter one.
- **Choose, and watch the panel: it is the preview.** At the top of the card is the clause: which rows, then what it says about
  each slot. Click one of these to see its choices.
- **A choice with a blue edge comes from above** and says from which tier. A filled one is made here. Click it again to give it back.
- **Accept** keeps what you see. **Cancel**, or Esc in the card, keeps nothing. Esc in the panel turns design anchors off.

Two kinds of choice behave differently. Where a part holds **one** thing (the delimiter), a choice in a lower tier takes the place
of the one above. Where it holds **several** (where the standing mark stands), it is added.

Choosing a sequence (A, B, C or 1, 2, 3) changes only ids that follow the position. A row that keeps its id keeps the one it was
given when it was made, as it is.

## How it runs

- A **template** says what may be chosen. It has slots (mini-id, signs, clicks), a slot has parts, and a part has a palette of
  choices. The one for rows is `graphkit_core/cascade/templates/row.yaml`. Its first preset is what a panel is drawn from until
  something else is accepted.
- An **instance** is one panel's cascade of one template: an ordered set of **clauses**.
- A clause says which rows it takes (`match`), what it sets, what it adds, which clause it stands under, and who wrote it. A clause
  under another is for the rows under the rows that one took.
- The **traversal** visits each row once, a row always after its parent, depth first or breadth first. What a clause says holds for
  all below. Of two clauses that take the same row, the later one wins.
- Every choice, and so every piece of a row, can say which clause it came from and who wrote that.

```python
from graphkit_core.cascade.clauses import from_preset
from graphkit_core.cascade.template import load_template
from graphkit_core.cascade.working import Member, work_out

template = load_template("row")
cascade = from_preset(template, "usual")
worked = work_out(template, cascade, [Member("a"), Member("b", 1), Member("c", 1)])
```

## For who hosts it

`OutlinePanel(file)` is the whole panel. `OutlinePanel.options` goes into `MPanels.extras`, which puts the option into the panel's ⋯.
`around` is the widget the clause card must not cover: on the desk, the panel's frame. Give all panels of a window the same `Table`,
so that one clause is open at a time. `OutlineRows` paints a `RowsState` and nothing else, and tells `pressed(key, piece, shift, ctrl)`.

Four things are behind a small interface each, and can be replaced without touching the rest:

| What | The interface | Built in |
|---|---|---|
| Which rows a clause takes | `cascade.matching.Matching`: `takes(match, facts)` | all; those with rows under them; those with none |
| Where the choices are kept | `cascade.store.Store`: `read(template, instance)`, `write(template, instance, cascade)` | `BesideFile` (`<name>.cascades.yaml` beside the draft), `InMemory` |
| Pausing the panel's activity | `cascade.pausing.Pausing`: `pause()`, which says whether it is paused now, and `resume()` | the panel stops looking at its file |
| Who wrote a clause | `Clause.by`: rule, script, agent or hand | what is edited in the card is by the hand |

- **A host that cannot pause something says so:** `pause()` returns False. Design anchors then stay off and the person is told to try
  again later. Do not answer True and go on updating.
- **Choices are stored by their ids,** never by their place in a palette, so a palette may be put in another order.
- **Esc goes to what has the keyboard.** The card takes it when it opens and gives it back to the rows when it closes. Other cards keep
  their own Esc. While a guide script leads, Esc in the window is the script's Pause.
- **Where no side of the panel has room for the card,** no clause is opened, and the panel says why.

## What a guide can point at

In qt-graphkit-app (`outline_host.py`): `outline:<row>` by its words, its mini-id or its key; `outline:<row>/fold` and the other
pieces (`id`, `standing`, `hint`, `count`, `box`, `anchor`); `+shift` or `+ctrl` behind it for a press with that key held;
`outline.anchors`, `outline.root-anchor`, `outline.definitions`, `outline.fold-all`; and `clause:card`, `clause:<slot>`,
`clause:<part>=<choice>`, `clause:accept`, `clause:cancel`. Two are the person's alone to press: a standing mark, which writes to the
draft, and Accept.

`examples/outline/scripts/design-anchors.toml` there goes through all of this.
