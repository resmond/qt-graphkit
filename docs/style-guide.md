# Style guide

How the app's own surfaces look: panels, cards, bars, buttons, labels, menus and popups. Agreed with the owner on 2026-12-24 (D79).
The graph itself (nodes, edges, their colours and shapes) is not covered here and stays as it is.

The values live in one place, `graphkit_core.mwidget.design`; this page says how they are used. When the two differ, that is a
mistake to mend, not a choice. The sweep of 2026-12-24 (D79) applied it to every panel and card.

![A panel and a card in this style (a mock-up)](pictures/style-panel-and-card.png)

## The idea

**The graph comes first.** Whatever surrounds the work is quieter than the work. Strength is spent on two things only: what a thing is
called, and what can be pressed.

## Colour

1. **One table.** Every surface takes its colours from `design.COLOURS`, through a role's name, never from the desktop's palette and
   never as a number in a widget. The app gives Qt a palette made from the same table, for what no style sheet reaches.
2. **Dark is the main look.** Design and judge in dark first. Light is kept in step: the same roles, the same rules, checked each time.
3. **Warm gray, little colour.** Surfaces are set apart by a slightly different shade, not by strong lines. A line is thin and faint.
4. **Blue means chosen:** a soft blue fill, a blue edge, light blue text. A thin blue edge alone means the keyboard is there.
5. **Amber means "look here"**, and nothing else is amber. No headings, no decoration.
6. **Green and red** keep their meaning: added or well, removed or wrong. Colour is never the only sign; a letter, mark or word says it too.
7. **All panels have the same shade.** Attention is shown by the title's strength and the edge, not by a panel that turns light or dark.

| Role | Use | Dark | Light |
| --- | --- | --- | --- |
| `window` | the ground behind panels, the bars | `#131312` | `#f0efed` |
| `surface` | panels and cards | `#1c1c1b` | `#fcfcfb` |
| `surface-raised` | menus, folded headers, controls that are not available | `#262625` | `#f5f4f2` |
| `input` | text fields, lists to type in | `#242423` | `#ffffff` |
| `design-surface` (new) | the ground of what is open in design mode: the clause card | `#1f2739` | `#edf3fe` |
| `border` / `border-strong` | faint line / line of a group | `#2d2d2b` / `#41403e` | `#e4e3e0` / `#d0cfcb` |
| `control-edge` (new) | the edge of a tick box or a round choice | `#7c7b77` | `#878682` |
| `title` / `text` / `text-dim` | labels / normal / quiet | `#f2f1ee` / `#d9d8d5` / `#9a9995` | `#1a1a19` / `#2a2a29` / `#6b6a67` |
| `faded` | not available | `#6a6966` | `#a9a8a4` |
| `hover` / `pressed` | flat things under the pointer / held down | `#292928` / `#333331` | `#f1f0ee` / `#e6e5e2` |
| `accent` / `accent-soft` / `accent-text` | chosen: edge / fill / text | `#6d9bf1` / `#25324d` / `#a9c4f8` | `#2f6bd8` / `#e3ebfb` / `#1f56b8` |
| `mark` | look here | `#e0a43a` | `#946000` |

## Labels, and what belongs to them

> **Staged** 1 file
>
> &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;README.md

1. **Strong, then soft.** A label is bold and bright. After it comes a quiet fact: smaller, normal weight, `text-dim`. "**Graph** 4 nodes",
   "**Selected nodes** none".
2. **The fact is true and useful, or it is left out.** It follows what it describes. It is not a second name.
3. **A label stands at the left edge,** with space above it. No band, no line, no colour behind it. A header that folds may keep the faint
   raised ground, so that it is seen as something to click.
4. **What belongs to a label is stepped in under it,** by one step, the same everywhere.
5. **Buttons are stepped in from both sides equally,** so the column stays symmetric under its label.
6. **Names on the left, values in one column on the right.** The lists, tick boxes and fields of a section start at the same place. The
   name has normal weight and no colon.
7. **A setting is not a label.** Something that can be switched on and off is stepped in like any other setting, with its box in the
   values' column. Clicking the name works as well as clicking the box.

## Buttons

![Resting, pointer over it, pressed, keyboard focus, chosen, not available](pictures/style-button-states.png)

**What you can press looks raised.** A dark outline, a thin light line along the top edge, a fill from lighter to darker.

| State | Look |
| --- | --- |
| Resting | raised |
| Pointer over it | raised and clearly lighter |
| Pressed | dark and sunk in, quieter text |
| Keyboard focus | raised, with a blue edge |
| Chosen | flat, soft blue, blue edge |
| Not available | flat, faint edge, faded text |

| Part of the button | Dark | Light |
| --- | --- | --- |
| outline | `#0c0c0b` | `#c3c2be` |
| light top line | `#5e5d5a` | `#ffffff` |
| fill, top to bottom | `#434240` to `#343331` | `#fdfdfc` to `#eeedea` |
| lower edge | `#2b2a29` | `#e0dfdb` |

- Drop-down lists are buttons too, with a small arrow and no box around it.
- **Flat on purpose:** the small signs in title bars and the column of panel buttons. They show a ground under the pointer, and blue
  when their panel is open.
- A button names the deed ("Save this view"), not "OK" or "Yes".

## Panels, cards and bars

1. **Title bars are plain:** the panel's own shade, no line beneath, the title in bold, quiet signs on the right. A small coloured mark on
   the left says which kind of panel it is.
2. **Cards look like panels** and follow the same table. They float over the graph, so they stay few and small.
3. **A group in the bottom bar** has a thin rounded box around it.

## Icons

One family of outline icons, one size and one line width, in the text's colour: quiet at rest, blue when chosen. No icon comes from the
desktop's theme. The candidate is Lucide (ISC licence); its licence text goes with the files.

## Text sizes

One base size, 100% in the Layout card; every kind of text is a fixed step from it (`design.TYPE`, D84).

| Text | Step |
| --- | --- |
| the bars at the top and bottom, and their messages | 1.3 |
| titles of panels | 1.15 |
| body | 1 |
| code | 0.95 |
| small print | 0.85 |

A card's text is a little larger than body and grows with the card when it is pulled by its title.

## Words and reading

1. **Every text can be read:** a contrast of at least 4.5 to 1 against its ground, the quiet text too. Faded text of something not
   available is the only exception.
2. **The edge of a control you can use** has at least 3 to 1, unless its shape is clear without it. An empty tick box is clearly a tick box.
3. **A tool tip gives the name and the key.**
4. **An empty panel says what to do** to fill it.

## Checking a change

- Colours, sizes, margins and corners come from `design`; the styling ratchet (`tests/test_styling_ratchet.py`) counts what does not.
- Look at a picture of it in dark and in light, and in both densities.
- See every state of a new control, not only the resting one.
