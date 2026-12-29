# Sequences: a start, steps, an end, and one place where you are

**Provisional**, written 2026-12-12 with a first prototype (D49, proposed). Nothing here is decided. It is
there to be tried, and to find out whether two quite different uses really share one thing.

## The idea

Many things here go step by step: a review, a guide script, the way back, a walk. A **sequence** is what
they have in common: a start, steps, some of them **key steps**, an end, and one **cursor**, "you are
here". The **sequence strip** draws it as a line, with four moves below:

    Guide    |---(v)           (3)---(4)---(5)      (7)---|
    Person         \--- (v) ---/            \---(6)--/
            Start  Open  Pick  ...
            [Start] (Previous)      Step 3 of 7      (Next) [End]

- **The line says what distance means.** *Order*: nothing but before and after, so the steps stand evenly.
  *Clock*: distance is time, and then every step must have its time. The core refuses to place steps on a
  clock line without times, so even steps can never pass for a measurement. Only order is used so far.
- **Across the line are lanes: who acts.** One lane needs no name and is not drawn as one.
- **Done means that it happened,** not that it lies before the cursor. Steps can be skipped, and a review can
  change its order midway.
- **Signs, not only colours:** a number (ahead), a tick (done), a filled disc (here). A test's failed step
  is a square with a cross and the word. Red and green stay for removed and added (D45).
- **Little room:** when labels would shrink to a few letters, only the present step keeps its label.

It is not the line of stages, which says where one has been (D47), nor the trace strip, which says how a
node came to be shown (D35). Both stay as they are.

## One cursor

The cursor is in the core (`graphkit_core.sequence.track.Cursor`). A window moves it, and every window that
shows it is told. Moving to where it already is tells nobody, so two windows cannot keep each other busy.
A review's own walk *is* such a cursor; there is no second one to keep in step.

## Use 1: the presenter's window

A window of its own for the second screen. It shows the review of the main window: the strip, the present step
large with what there is to say, what comes next, the words of the voice (about to be said, being said, said,
or on the screen only), the time, and what was last pressed in the main window. The strip stands in a card of its own there, the
`ScriptpathControl` (D97), which another host can use as well.

- Its moves move the review, and the other way round. They are the person's, so they pause an agent that is
  guiding, as a press in the main window does.
- It has no button for a verdict. It says that one is awaited, and which one came.
- It is private: a window apart, in no picture of the main window, with nothing in it that an agent can point
  at or read. What was pressed is shown and not kept.
- Nothing of it exists until it is opened.

## Use 2: a guide script

A TOML file of steps: what the guide presses to get there, what it points at, the words for the eye and the ear,
what it waits for, and what should be true afterwards (`graphkit_core.sequence.script` has the format). The same
strip shows it. **Presented**, a person goes through it. **Tested**, a hidden run does each step and
checks what is expected; the strip then says passed, failed or not checked.

- A script moves the window only through the guide (D39), so each rule holds: the person accepts the start,
  Stop ends it, what saves is the person's. A step that tries to press more is refused when it comes to it.
- A step says in `press` how to get to where it points, so it can be entered from anywhere, also backwards.
  What an earlier step did is not undone.
- In a test a stand-in plays the person, also for the verdict. It is in the test's own program, refuses any
  window that is not a play-pen, and the app has no way to it.

**In the app** (2026-12-13) a script runs over the source that is open. The source's entry names a folder
(`scripts = "~/work/scripts"`), and the Journey menu and the presenter's window list what is in it. Picking one
in the Journey menu asks whether to start; a presenter's window is not needed, and closing it ends nothing.

- **Leaving it.** *Leave the script*, or the guide's Stop, at any step. The person goes on by hand, or an agent
  asks with `guide_start`, as ever; `guide_targets` tells it which script was left and at which step.
- **Taking it up again.** *Go on with the script* begins at the step for what is in view now, or where it was left
  if it has none for that. The person's own press is the consent, so it does not ask a second time.
- **The review moved by hand.** The script follows to its step for that place. It knows a step's place from what the
  step presses (`review.step:Change`), else from what it expects. With several steps for one place it goes to the
  first, unless it is at one of them already. If it has none, a callout says so and offers the way back or to leave;
  one may look around meanwhile.
- **An agent beside it.** The person accepted the script, not the agent. While the script leads, an agent on the
  editor link may read where it is and look; `guide_start`, `guide_point`, `guide_press`, `guide_ask`,
  `guide_answer`, `guide_mark` and `guide_stop` are refused, and so is every other tool that changes the view.
- **The voice.** The voices of the settings speak, as for any guide. *Prepare the voice* makes the recordings of all
  lines ahead, and only on request; the menu says how many characters a voice that costs money would be sent. What
  is in the library is not made again. `script_check` has this computer's own voice only, and its hidden test none.
- **A step that cannot be shown** says so in a callout, with *Next* and *Leave the script*.

## What the two uses really share

**Shared, without bending:** the cursor; the line, its ends, done, here and ahead; the four moves, the click
and the keys; the notes (title, words, what comes next, what is awaited); the whole presenter's window.

**Shared only after bending:**

| Part | Review | Script |
|---|---|---|
| A move | is the cursor's: the window follows it | has to be carried out, may wait for the person's *Start*, and can fail. So "go" belongs to the sequence, and the cursor only records |
| The end | a verdict, after which one may still go through the steps | a real end: the guide stops. Two fields, `reached` and `ended`, for what looked like one |
| The start | an introduction with its own page | a question to the person in the main window |
| Next | always the next step | also *Begin* and *Finish* |

**Not shared at all:** lanes (a review has only the person's), results (only a test), an order that changes
(only a review).

So the strip and its cursor look like a component. The presenter's window does too, but it was made with only these
two in mind. The script runner is no part of it: it is a guide with a list. A third use that is neither should
decide, such as the commits behind a line, which would also be the first to need a clock.

## Not built

Branches that leave and rejoin; a standing strip; a drawn clock line (only its arithmetic); the voice as a lane of
its own (in both uses it says the words of a step and does not act by itself); findings in the presenter's window (a script can
walk through one in the main window: D50); recording a
script from a real guided display.

## Open

1. A Wayland desktop lets no program choose a place for its window. On a second screen the window can only open
   filling it. Not tried on a real second screen.
2. Should an agent be able to ask for the lead while a script runs? Now the person has to leave the script first.
