# Rendered pages: when the simple widget is enough

A *rendered page* is HTML made from data by a script and a template, as opposed to Markdown, which
is a text format. This is the reference for one recurring question: can a feature live in Qt's own
page widget, or does it need a bigger component? Look here before promising a feature; add a row
when a new question is answered, with how it was checked.

Nothing here is decided policy; decisions are in `decisions.md`.

## The levels

| Level | Component | What it adds | What it costs |
|---|---|---|---|
| **1. Simple page** | `QTextBrowser` (in PySide6-Essentials) | A formatted page with events | Nothing new to install |
| **2. Assisted page** | The same, with our Python around it | Hover, scroll position, highlights, glides: everything below marked 2 | A little code in the widget |
| **3. Web page** | `QWebEngineView` (in PySide6-Addons), or a web view in a host that has one | Scripts, modern layout, animation, any web component | A 175 MB wheel on Linux (6.11.3), separate browser processes, messages both ways are asynchronous |

Editing is a separate question (a code editor component), not a fourth level of this table.

## What can a page tell us, and we tell it?

Checked: *docs* = Qt 6 documentation; *tested* = run on PySide6 6.11.3 with a 300-line C++ page,
events simulated, no real mouse.

| Question | Level | How | Checked |
|---|---|---|---|
| Click on something we defined, get our id back | 1 | `<a href="ev:line:1603">`, `setOpenLinks(False)`, `anchorClicked(url)`; the id is any text | docs, tested |
| Enter and leave a link | 1 | `highlighted(url)`; an empty url means left | tested |
| Tooltip on a link | 1 | the `title` attribute | tested |
| Which line is the pointer over, link or not | 2 | `-qt-user-state: 1603` on the line's paragraph, mouse tracking, `cursorForPosition(p).block().userState()` | tested |
| Pointer left the page | 2 | `leaveEvent` | tested |
| Pointer *rests* on a line | 2 | a timer restarted by each change of line; `mouseMoveEvent` needs mouse tracking | tested, in use |
| They scrolled; which lines are in view | 2 | the scroll bar's `valueChanged`, then the line at the top and bottom edge | tested |
| Which lines are selected | 2 | the text cursor's start and end blocks | tested |
| Go to a place | 1 | `<a name="L1754">`, `scrollToAnchor("L1754")` | docs, tested: 0.2 ms |
| Glide to a place | 2 | an animation from 0 to 1 that works out the end again at each step, as the page may change on the way | tested, in use |
| Was that scroll theirs or ours? | 2 | wheel, press and key events on the page and its scroll bars are theirs; the scroll bar's `valueChanged` cannot tell | tested, in use |
| Put a line at a chosen height in the view | 2 | `cursorRect` of the line's block gives its place exactly; scroll by the difference | tested |
| Point at a line, or a word, and stay on it | 2 | a small widget over the viewport, transparent to the mouse, placed from `cursorRect` on every `valueChanged`; hide it when the line is out of view | tested, seen in a picture (word: its box only) |
| Zoom | 2 | a larger size in the document's default font, then place the line again; not `zoomIn`, which loses the fixed-width font | tested, seen in a picture |
| Shade whole lines without making the page again | 2 | `setExtraSelections` with `FullWidthSelection` and a cursor *without* a selection; each line a paragraph, not a table row (see the limits) | docs, tested, seen in a picture: 0.4 ms |
| Move, resize or raise the window | 1 | ordinary widget calls; Wayland desktops do not let a program place its own top-level windows, so a panel inside the main window is safer | tested for a panel only |

## What needs level 3

| Feature | Why, and what to try first |
|---|---|
| Scripts in the page | Level 1 has no JavaScript. First ask whether Python can do it from an event. |
| A look that changes on hover, from the page's own style | `:hover` is not supported (docs). Level 2 can shade the line instead. |
| Buttons, text boxes, check boxes in the page | There are no form tags in the supported subset (docs). Use a link drawn as a button; put a real text box beside the page or over it. |
| Parts that fold or move by themselves | Level 2 can make the page again. Smooth movement inside the page is level 3. |
| Flexible or grid layout, rounded corners, shadows | Not in the supported CSS (docs). Tables do most layouts; `float` works for tables and images only. |
| Web components (diagram and chart libraries, Monaco) | They need a browser. A picture made beforehand may do. |

## Limits to design around

- **Length.** Making a 4,142-line coloured page with line numbers took about a second. In the
  evidence window, from a 4,142-line file: a function of 110 lines 9 to 13 ms, 300 lines 16 to
  25 ms, and the first one 150 ms with making the window and colouring the file. Show a part, load
  more when asked. Colour the whole file once, though, or a comment that opened above the part is
  missed.
- **Shading in a table fails silently.** With each code line a table row, full-width shading drew
  nothing, and a selected range shaded only the text. With each line a paragraph (number and code
  together) the whole line is shaded, the number stays clickable, and a note can be a paragraph of
  its own below. So: lines are paragraphs. Judge shading by a picture; the calls raise no error.
- **Copying** takes the notes along with the code. Offer "Copy code", from the data and not the page.
- **Room for a pointer.** Leave an empty margin left of the line numbers, or it covers them.
- **A page that does not wrap does not wrap anything.** Code should run on to the right, but then a
  note does too: break a note's lines when making the page, for the width there is, and again after
  a resize or a zoom.
- **Making the page again loses things**: the selection, the scroll place, and any kept text blocks
  (using an old one gives "Position out of range"). Forget the blocks before `setHtml`, and put
  the line at the top and the selection back after it.
- **Copying again:** Ctrl+C on a selection is `createMimeDataFromSelection`; make it from the data
  too. Positions in the page count UTF-16 units, not characters.
- **A long word is cut off in a label.** A `QLabel` breaks only between words, so a long piece of
  code in a callout ran past its edge. Put zero-width breaks after punctuation, and take them out
  again when the text is read back.
- **Nothing in a file may act.** Escape every character, and show control characters and changes
  of reading direction as a mark: they can make a line look like another one.
- **Too many events.** Moving and scrolling fire constantly (a 400 ms glide gave 25). Wait until they
  settle before telling anyone.
- **Our glide looks like their scroll.** Both fire the same signal: go by the person's own events.
- **Privacy.** Where a person looks is about them. Tell an agent only what it asks for or what is in
  view now, keep no log of it, and show when it is on.

## The rule

Start at level 1. Level 2 is ordinary work. Level 3 is a decision of its own: say which feature
needs it, what was tried below it, and who pays (download, start-up time, hosts without it).

To keep the way up open, ids, shading and notes are data in graphkit-core and the page is made from
them: events are named the same at each level (`ev:<kind>:<id>`), so only the widget changes.

Sources: Qt 6 documentation, "Supported HTML Subset", `QTextBrowser`, `QTextEdit`, `QWebChannel`,
"Qt WebEngine Overview"; package sizes from PyPI.
