# The speaking box, its lines and labels, and the options

For someone who writes a guide script that uses them, and for someone who hosts them in a window. The
terms are in the [glossary](glossary.md) under "Live reviews"; how a script is written and rehearsed is in
qt-graphkit-app's `docs/live-reviews.md`; sequences and the presenter's window are in
[sequences.md](sequences.md).

## What it is

While a guide script leads, the **speaking box** goes along from step to step. It stands near what it
speaks of, points at it with a line of its own, and shows the voice's words as they are said. Beside it
stand **labels** for what else the step refers to, and the **options** fold out of it. The rest of the
window is dimmed by a **veil**. The **scriptpath** can stand in the main window too.

An agent that guides by itself does not have this: it keeps its loose pointer and the older placing of
the box. That code is fenced in `widgets/guide.py` and is the first thing named to retire.

## What a script says

| In a step | What it does |
|---|---|
| `target` | What the box speaks of. Its line goes there. A target of 15% of the window or more is framed, and the box stands in a quiet zone |
| `scope = ["card:view-card"]` | Targets that belong to what is explained. The box covers none of them; the panel that holds the target is in scope by itself |
| `also = [{ target, says, kind, tick }]` | Up to three more targets, each with a label. `kind`: `together` (with the main target), `instead` (several equal ones, numbered; the step has no `target`) or `standing` (it stays from step to step until it is ticked; two at most in a script) |
| `dim = 0.3` | How strongly the rest is dimmed, 0 to 0.6. A step that refers to nothing in the window dims nothing |
| `options = ["pace"]` | The open picks that a step is about (`pace`, `across`, `down`). The box's menu marks them; nothing folds out by itself |
| `options = [{ kind = "answer", says = "Yes" }, { kind = "answer", says = "No" }]` | Answers that the step offers to its `question`. They fold out of the box by themselves, where the box takes the answer. They may stand beside picks in the same list |
| `select = { of = ["node:a", "node:b", "node:c"], count = 2 }` | The question asks the person to select so many of these nodes. They are lit, each one that is selected gets a letter in a circle, and the answer refers to them by letter. Next goes on once so many are selected |
| `spoken`, `spoken_question` | The voice's words. They glide in the box; the question stands in the presenter's window while that is open |
| `<first>...</first>` in `text`, `spoken`, `spoken_more` | What is said on the first pass only. On a repeat it is left out, and the box offers **Explain again** |

A script that offers a pick which is not open is refused when it is read, with the file, the step and the
reason. So is one that names a kind of entry which is not built ("more about this", a jump), one that
offers an answer at a step without a question, and one with two answers that say the same.

## What the person can do with it

- **Shrink it** with the dash at its top right, to its **small form**: a face, a few bars that move with
  the voice, and a plus that opens it again. It still points.
- **Tick a label** that has a check box: "got it". Label and line go. Nothing waits for a tick.
- **Say what folds out**, in the menu of the box (**⋯**: beside its name, in its small form, or in its
  last row where no voice speaks): each pick that is still open, marked where the step is about it, and
  "Show quiet zones". What is chosen folds out of the box and stays from step to step, until it is chosen
  again or settled. An option says what it does: "0.75 inch above or below", "33% quicker" than the pace
  it began with.
- **Answer the question in the box**, where no presenter's window is open and the host keeps answers:
  under the question is one line that is not in use until it is clicked, then three. The line below the
  typed one stays empty, and the Clear button stands in it. While an answer is typed the box is twice as
  wide, it stays where it is, and the script waits: the voice stops and nothing goes on by itself. Enter
  keeps the answer: the box is emptied, one line again at its own width, and says "Saved". A click takes
  it up for another note, empty and without that word; the last note is the answer that counts, and every
  note is kept. Clear only empties what is typed.
- **See that a typed answer is not kept yet:** while the answer box holds words that are not kept, the
  button that goes on reads **Save**. A click on it keeps them and goes on to the next step, as Enter
  does (the owner, 2027-01-02; before that both stayed at the step). At a step that waits for something
  else, such as a press in the window, the answer is kept and the step stays: the answer box says
  "Saved", and the button reads as before. Emptying the answer box makes the button read **Next** again. The button is as wide for either word, so nothing moves under the hand. Every other way of
  going on (the scriptpath, the space bar, the script by itself) keeps what was typed, as before.
- **Click an answer that the step offers.** They fold out of the box with the question, by themselves,
  under the words "Your answer" and above any pick that is adjusted. One click keeps an answer, as if
  it had been typed and kept with Enter, and the script goes on at once; where the step waits for
  something else it is only kept, and marked. The one that counts is marked when the person comes back
  to the step. They are offered only where the box takes the answer itself: while the presenter's
  window has the question, none are.
- **Say more with the pencil.** Beside the answers stands a round pencil button. Turned on, the answer
  that is clicked next is kept and marked, the answer box is put in use, empty, and the step stays.
  What is typed and kept then is kept with the answer ("No: the letters are too small"); going on
  without typing leaves the answer alone. The pencil is off again at each question. What is typed into
  the answer box without clicking an answer is the whole answer, as before.
- **Fold the options away** and out again with the box's Options button. In the options: a pick counts at
  once and moves nothing under the hand; **Show me** shows it (the box goes away and comes back);
  **Compare the last two** shows the pick before and then this one; **Settled** makes room for the next
  question.
- **Select the nodes a question asks for.** The nodes to select from are lit and the rest is dimmed. A
  click on one selects it and puts the next letter on it, in a circle; a click on it again takes it
  back, and the others keep their letters. Each selected node also has a label close against the box,
  with a line to it: its letter, a bracket and its name ("a) Shapes"), and a cross that takes it back.
  No more are taken than are asked for. The answer typed in
  the answer box refers to the nodes by their letters ("a hides b"), and is kept with which letter
  stood for which node. Next goes on once as many are selected as are asked for; before that it says
  what is asked.
- **Explain again**, a button in the box at a step that left something out: on a repeat pass a script
  leaves out what it marks for the first pass only, and this says the step once more in all its words.
  The step keeps them for the rest of the walkthrough. The small form has no room for the button.
- **Ctrl + right-click on the box** folds out its own settings, in place of what is adjusted, and away
  again.
- **Drag it** by any free place in it. Its labels, its options and all lines go with it, and it stays
  where it was put until the next step. **Dragging is carried over as built: it has not been reviewed
  yet.**

## Where it stands, and its lines

The rules have no toolkit; they are graphkit-core's `speaking_box` package, and they ask a map of the
window (`screen_map`) that the display measures anew at each step.

- **Its lines are calm while it moves.** The lines of the step before go at once when it sets out, only
  the target is lit on the way, and its line comes out to the target once the box stands, as it will
  stay (the last two elevenths of the time: two ninths of the time the box travels). A box that is small on its way has its line when it opens. "Line
  first" goes as "Glides" does: what made it differ is what made the line restless.
- **It stands at one of the four corners around its target,** so far to the side and so far above or
  below: two distances (1.5 and 0.75 inch to begin with). It takes the corner that faces away from the
  window's edges; straight beside or above only where no corner has room.
- **It covers nothing in scope.** Where it is crowded, its line gets longer.
- **It stays where it is** while that is nearly as good as the best place, and while the person reads.
- **Its line leaves at the cleanest of eight places:** the four corners and the middle of each side. It
  meets its target at a side sooner than at the top or bottom, runs along neither edge, and goes around
  a box that lies in its way if it can.
- **How a line ends** is a person's setting: a bracket (to begin with), an arrow, a ball, or as it fits
  the target. A bracket above or below lies along the whole width; a row, or something very wide, has a
  short one where the line comes to it.
- **It travels with its line ahead:** the line goes first and the box follows, at a pace of 0.45 times
  the time of the first reviews.

## Labels and the veil

- A label stands close against the box, on the side of its own target, and has its place **before** the
  options. Its line follows the same rule as the box's. No line crosses another or runs over a label,
  where that can be helped.
- Which labels are ticked is kept by graphkit-core (`speaking_box.referred.Ticks`): a tick is no gate, it
  stays over a pause, and a label that stands apart stays until it is ticked.
- The veil has the window's own ground, with an opening for the target, the panel it is in, what is in
  scope, and each label's target that is not ticked. Clicks go through it. It lifts while the guide is
  paused.

## The options

One widget (`widgets.options.Options`) for two owners: the speaking box and the scriptpath.

- **It draws entries.** Four kinds are defined as data (`graphkit_core.options.entries`): a setting; an
  offered answer to the step's question, with room for a comment; "more about this"; a jump to a
  document, a view or another script. **Settings and offered answers are built.** Each kind has a
  drawer of its own, so nothing else changes when the next kind is built.
- **Offered answers stand first, in one row,** all at once: they are not asked in rounds, are no
  setting of the person's, and nothing of them is remembered from step to step. The widget says that
  one was clicked (`answered`), or the pencil beside them (`refining`); what that means is its owner's
  (`SpeakingBox.choose`, `refine`), who also says what stands on each, which one is chosen and whether
  the pencil is on. The chosen one has the colour of what it folds out of, and is as large as the
  others. A script does not say which answer takes a comment: that is the person's.
- **It stands below the box,** at its left end or at its right end; beside the box where below is
  outside the window, on a label or a line, or over more than a little of what is there, and there not
  higher than the box if it can help it; above the box only at the last, where below and beside would
  lie on a line or on something that is meant (`graphkit_core.options.fold`). Answers and picks alike.
- **Rounds.** A spread that is a scale offers its last pick in the middle and one option to either
  side. After "Show me" the next round is around the pick. Two spreads are asked at a time; "Settled"
  brings in the next one.
- **Each pick of the live reviews has one of three ends:**

  | End | Picks | Where |
  |---|---|---|
  | Open | pace; distance to the side; distance above or below | offered in rounds, when a step names it |
  | A person's setting | how the box moves; where a line ends; what the small form shows; the look (calmer, rich, stronger) | the box's settings: Ctrl + right-click on the box |
  | A person's setting | what the scriptpath does while it is in the way; the same look | the scriptpath's options: Ctrl + right-click on it |
  | Fixed | where a line leaves; the bracket's width; the small form's size; the blur behind a see-through panel | a named constant beside its rule |

  The look is one value for the box, its lines and the card in both windows.

## The scriptpath in the main window

The same card as in the presenter's window, for as long as a script runs, once the person or the script
asks for it (`scriptpath.show`).

- **It folds to a narrow bar** and begins folded: icon, "step 3 [12]", Prev, Next, Done. The mouse
  resting on the bar opens it, but not on one of its buttons; it folds when the mouse has left. A click
  on free ground pins it open; its icon folds it. Done leaves the script, which can be taken up again.
- **In the way, it lets what lies under it show through,** blurred, and clicks go through too. The mouse
  resting on it brings it back.
- **One set of mouse moves for what floats:** drag moves it, Ctrl + wheel scales it, Alt + wheel changes
  how much shows through, Ctrl + right-click opens its options.

## For a host

```python
display = GuideDisplay(window)  # the guide over a window, with its targets
choices = Choices(settings.ALL, kept_picks)  # graphkit_core.options, speaking_box.settings
choices.watch(lambda name: keep(choices.kept()))  # the picks are the host's to keep
display.offer(choices)
display.box_options.describes = options_description  # from a spec file, kind "fold-out"
panel = PathPanel(display, scriptpath_description, register, options=options_description)
panel.find = lambda: the_running_script  # a Track, or None
panel.restore(kept_place)  # Floating.to_json() of last time
```

- **The scriptpath and the options are described components** (D88 to D90). Each has a spec with a
  `describes` block: its levels, what it opens on, after how long it goes back, what it does in the way,
  the verbs it takes and the events it tells of. The kinds are `floating panel` and `fold-out`
  (`graphkit_core.mwidget.kinds`). qt-graphkit-app's are `mwidgets/scriptpath.yaml` and
  `mwidgets/options.yaml`.
- **One door.** `panel.op({"op": "show", "to": "strip", "by": "script"})`, and `place`, `zoom`,
  `show through`, `reset`; `options.op({"op": "show", "to": "open"})`. Each says who it is by. A
  script's ask counts as the person's. What the person set is theirs until they ask again: an agent's
  ask on it is refused, nothing moves, and one quiet line offers to allow it.
- **One channel** (`widgets.channel`). The scriptpath tells that it was asked for, its level (opened,
  closed), what the person changed by hand (moved, resized, changed), and `stopped` when they are done
  with the script. A host keeps `panel.floats.to_json()` on the first and leaves the script on the last.
- **Nothing here keeps a timer or an animation.** Travel, unfolding, fading and looking again are asked
  of `widgets.arranger`, in the lengths of `design.LENGTHS_MS`. They stand still under a pressed mouse,
  and with "reduced motion" nothing glides, unfolds or fades.
- **What goes along with a script knows the display by a small interface** (`widgets.scene.Scene`):
  where a named target is, the room and its map, the graph, what must be kept clear, the text size,
  whether things glide.
- **A host that keeps answers** says so to the box (`box.takes_notes = True`) and is told what to keep:
  `box.noted(text)` for a typed note, `box.chose(chosen, comment)` for an offered answer and the comment
  typed to it. Before the question goes it asks `box.keep_typed()`, and for the question that comes it
  says what is kept and which offered answer that chose: `box.show_note(text, chosen)`. A stand-in for
  the person answers through the display: `display.offered()` and `display.answer_offered("Yes")`.

## Where it is

| Unit | Rules (graphkit-core) | Drawing (qt-graphkit) |
|---|---|---|
| Scriptpath in both windows | `floating`, `see_through` | `widgets/scriptpath.py` (the card), `path_panel.py`, `path_bar.py` |
| Screen map | `screen_map` | measured by `GuideDisplay.measure` |
| Speaking box | `speaking_box/stand`, `lines`, `travel`, `forms`, `settings` | `widgets/speaking_box.py` (the box), `box_leader.py`, `pointing.py` |
| Its answer box, and offered answers | `speaking_box/notes`, `offers`; `sequence/answers` | `widgets/script_notes.py`, `speaking_box.py`, `referred.py`, `options.py` |
| What a step refers to | `speaking_box/referred` | `widgets/referred.py` |
| Options | `options/rounds`, `fold`, `showing`, `entries` | `widgets/options.py` |

## Limits

- The map is of one window. No line goes from one window to another.
- A target that lies under a card is not noticed. Of more than 1,500 nodes none is looked at.
- Only four ways of getting lost are noticed by a script's detours.
- For up to 0.4 s after the scriptpath changes what it does in the way, what lies behind it is not
  blurred yet.
