"""The change window: a proposed change as a review page shows it (D45): one column, both line
numbers, signs, the changed words stronger. What git says, the page, the places and the comments are
``graphkit_core.exhibit.change*``; this draws them over ``evidence``'s window, whose page,
pointing, comments, find and zoom it shares.

- **Red and green mean removed and added, and nothing else here.** What the person clicked is
  outlined. Evidence and doubt are a bar in the margin, whole or broken, with their word at the end
  of the first line.
- A change is one exhibit, so there is one window, and a place in it is named by its file and side:
  ``change:src/a.h;new=49``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from graphkit_core.exhibit import Author, Checkouts, ExhibitError, Lines, PlaceError
from graphkit_core.exhibit.change import ChangeExhibit, ChangePlace
from graphkit_core.exhibit.change_desk import ChangeDesk
from graphkit_core.exhibit.change_page import (
    MARKS,
    STANDARD,
    change_column,
    change_page,
    look,
)
from graphkit_core.exhibit.model import DOUBT
from graphkit_core.exhibit.page import Colours
from graphkit_core.exhibit.places import line
from graphkit_core.exhibit.sources import editor_step
from graphkit_core.guide import Target

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.evidence import FOUND, CodePage, EvidenceWindow, EvidenceWindows, _escape

BAR = 4  # pixels: a mark in the margin


class ChangePage(CodePage):
    colour_set = STANDARD
    dark = False
    clicked: Lines | None = None

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.tags: dict[int, QtCore.QRectF] = {}  # where each mark's word was drawn last

    def column(self) -> int:
        return change_column(self.exhibit) if self.exhibit is not None else 16

    def colours_of(self, dark: bool) -> Colours:
        self.dark = dark
        return look(dark, self.colour_set).page

    def shade(self, dark, clicked=None, found=(), now=-1) -> None:
        """Only the words found: a line's colour says added or removed. What was clicked and the
        marks are drawn around it (``paintEvent``)."""
        self.dark, self.clicked = dark, clicked
        made = []
        for i, (n, start, end) in enumerate(found):
            if n not in self._blocks or (cursor := self._span(n, start, end)) is None:
                continue
            one = QtWidgets.QTextEdit.ExtraSelection()
            one.cursor = cursor
            if i == now:
                one.format.setBackground(QtGui.QColor(FOUND[dark]))
            else:
                one.format.setFontUnderline(True)
                one.format.setUnderlineColor(QtGui.QColor(FOUND[dark]))
            made.append(one)
        self.setExtraSelections(made)
        self.viewport().update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.exhibit is None:
            return
        p = QtGui.QPainter(self.viewport())
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if self.clicked is not None and (rect := self.place_rect(self.clicked)) is not None:
            p.setPen(QtGui.QPen(QtGui.QColor(look(self.dark).page.link), 1.5))
            p.drawRoundedRect(QtCore.QRectF(rect).adjusted(1, 0.5, -2, -0.5), 3, 3)
        for i, mark in enumerate(self.exhibit.marks):
            self._draw_mark(p, i, mark)
        p.end()

    def _code_ends(self, n: int) -> int:
        end = QtGui.QTextCursor(self._blocks[n])
        end.movePosition(QtGui.QTextCursor.MoveOperation.EndOfBlock)
        return self.cursorRect(end).right()

    def said_rect(self, n: int) -> QtCore.QRect | None:
        """With the words of the marks that stand after its code."""
        rect = super().said_rect(n)
        words = [m.word for m in self.exhibit.marks if m.rows[0] == n] if self.exhibit else []
        if rect is not None and words:
            metrics = QtGui.QFontMetrics(self.viewport().font())
            wide = 18 + sum(metrics.horizontalAdvance(w) + 20 for w in words)
            if self._code_ends(n) + wide <= self.viewport().width():
                rect.setRight(self._code_ends(n) + wide)
        return rect

    def _draw_mark(self, p: QtGui.QPainter, i: int, mark) -> None:
        colour = QtGui.QColor(MARKS[mark.role][self.dark])
        rects = [r for n in mark.rows if (r := self.line_rect(n)) is not None]
        if not rects or not any(r.intersects(self.viewport().rect()) for r in rects):
            return
        x = 2 + (BAR + 2) * (mark.role == DOUBT)  # both may be on one line
        pen = QtGui.QPen(colour, BAR)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        if mark.role == DOUBT:
            pen.setDashPattern([1.2, 0.8])
        p.setPen(pen)
        for r in rects:
            p.drawLine(x + BAR // 2, r.top(), x + BAR // 2, r.bottom() + 1)
        first = rects[0]
        before = [m.word for m in self.exhibit.marks[:i] if m.rows[0] == mark.rows[0]]
        metrics, room = p.fontMetrics(), self.viewport().width()
        width = metrics.horizontalAdvance(mark.word) + 14
        at = self._code_ends(next(n for n in mark.rows if self.line_rect(n) is not None)) + 18
        at += sum(metrics.horizontalAdvance(w) + 20 for w in before)
        word = mark.word
        if at + width > room:  # never over the code: after its end, for who scrolls there, or
            if self.horizontalScrollBar().value() == 0:  # short, before the line's numbers
                word = word[0] + word.rpartition(" ")[2]
                width = metrics.horizontalAdvance(word) + 8
                at = 2 + 2 * (BAR + 2) + len(before) * (width + 2)
        box = QtCore.QRectF(at, first.top() + 1, width, first.height() - 2)
        self.tags[i] = box
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        p.setPen(QtGui.QColor(look(self.dark).page.back))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, word)
        p.setBrush(Qt.BrushStyle.NoBrush)


class ChangeWindow(EvidenceWindow):
    page_class = ChangePage
    first_size = (112, 40)

    def __init__(self, host: ChangeWindows) -> None:
        super().__init__(host)
        # there is one change, no agent asks, and the head says where it comes from
        for part in (self.pin, self.rest, self.sign, self.origin):
            part.hide()
        self.find_text.setPlaceholderText("Find in this change")
        self.files = QtWidgets.QToolButton()
        self.files.setAutoRaise(True)
        self.files.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.files.setToolTip("Go to a file of this change")
        self.files_menu = QtWidgets.QMenu(self.files)
        self.files.setMenu(self.files_menu)
        self.title_row.insertWidget(1, self.files)
        self.files_menu.aboutToShow.connect(self._list_files)
        self.copy.setToolTip("The selected or clicked lines: no numbers, no signs")

    def _list_files(self) -> None:
        self.files_menu.clear()
        ex = self.exhibit
        for i, f in enumerate(ex.change.files if ex is not None else ()):
            seen = "✓ " if i in ex.viewed else ""
            text = f"{seen}{f.path}   +{f.added} −{f.removed}".replace("&", "&&")
            act = self.files_menu.addAction(text)
            act.triggered.connect(lambda _=False, row=f.row: self.go(line(row)))

    # ---- the exhibit -------------------------------------------------------------------------
    def show_exhibit(self, exhibit: ChangeExhibit, place: Lines | None) -> None:
        was = self.page.exhibit
        new = not self.number or was is None or was.change != exhibit.change
        self.number = exhibit.number
        if new:
            self.clicked, self._away = None, None
            self._hits, self._hit = [], -1
            self.page.exhibit = None
            self.page.clear_goal()
            self.page.moved_by = ""
            self.say("")
            self.back.hide()
        c = exhibit.change
        # what it is called stands in the host's line of stages; here, how much and from where
        self.files.setText(f"{len(c.files)} file{'' if len(c.files) == 1 else 's'}")
        where = f", {exhibit.origin.project}" if exhibit.origin.project else ""
        self.title.setText(f"{c.size}. From {c.base[:10]} to {c.head[:10]}{where}")
        self.title.setToolTip(f"{exhibit.title}\nFingerprint of this change: {c.fingerprint}")
        self.editor.setEnabled(bool(self.host.find_editor()))
        self.editor.setToolTip("Opens the working copy, which may be another version")
        self.refresh()
        if place is not None:
            self.page.go(place)
        elif new:
            self.page.go(line(1))
            self.page.clear_goal()
            self.page.moved_by = ""
        self._look_for(keep=True)
        self.show_marks()

    def _note_room(self) -> int:
        return self.page.columns() - self.page.column()

    def refresh(self) -> None:
        ex = self.exhibit
        if ex is None:
            return
        self.page.colour_set = self.host.colours
        notes, elsewhere = self.desk.notes(self.number, self.every)
        before, self.page.exhibit = self.page.exhibit, ex  # its width of numbers counts
        self._room = self._note_room()
        self.page.exhibit = before
        html = change_page(ex, self.dark, self.host.colours, notes, self._room)
        self.page.set_page(ex, html, self.dark)
        self._shade()
        self.old.setVisible(bool(elsewhere) or self.every)
        self.old.setText("Hide resolved" if self.every else elsewhere)
        said = [
            f'<a href="{m.rows[0]}" style="color:{MARKS[m.role][self.dark]};text-decoration:none">'
            f"<b>{_escape(m.word)}</b></a>: {_escape(self._short(line(m.rows[0])))}"
            for m in ex.marks
        ]
        self.legend.setText(" &nbsp; ".join(said))
        self.legend.setVisible(bool(said))

    def _short(self, place: Lines) -> str:
        at: ChangePlace = self.exhibit.change.place_of(place)
        name = at.path.rpartition("/")[2]
        return f"{name}, {at.words}" if at.side else name

    # ---- what the person does ------------------------------------------------------------------
    def _event(self, event) -> None:
        ex, number = self.exhibit, event.id
        if event.kind == "rows":
            first, _, last = number.partition("-")
            if first.isdigit() and last.isdigit():
                self._put(ex.with_rows(int(first), int(last)))
        elif event.kind in ("fold", "viewed") and number.isdigit():
            i = int(number)
            if i < len(ex.change.files):
                some = ex.folded if event.kind == "fold" else ex.viewed
                act = ex.fold if event.kind == "fold" else ex.view
                self._put(act(i, i not in some), ex.change.files[i].row)
        else:
            super()._event(event)

    def _put(self, exhibit: ChangeExhibit, stay: int = 0) -> None:
        """Other parts of it on the page; row ``stay`` keeps its place there."""
        rect = self.page.line_rect(stay) if stay else None
        self.page.clear_goal()
        self.desk.exhibits[self.number] = exhibit
        self.refresh()
        if rect is not None:
            self.page._put_back((stay, rect.top()))

    def copy_code(self) -> None:
        if self.about() is None:
            self.say("First click a line's number, or select some code.")
        else:
            super().copy_code()

    def open_editor(self) -> None:
        ex = self.exhibit
        place = self.about() or self.page.in_view()
        if place is None:
            return
        try:
            rows = [
                n
                for n in range(place.first, place.last + 1)
                if (r := ex.change.rows[n - 1]).old or r.new
            ]
            code, lines, _ = self.desk.code(self.number, line(rows[0] if rows else place.first))
        except ExhibitError as exc:
            self.say(str(exc))
            return
        step = editor_step(code, lines.first, self.host.checkouts(), self.host.find_editor())
        if not step.command:
            self.say(step.why)
        elif self.host.launch(list(step.command)):
            self.say(f"Opened in VS Code. {step.note}".strip())
        else:
            self.say("VS Code did not start.")


class ChangeWindows(EvidenceWindows):
    """The change's window over a host's main window, and its places for the guided display."""

    prefix = ChangeDesk.prefix
    title = "Places in the proposed change"
    window_class = ChangeWindow

    def __init__(
        self,
        window: QtWidgets.QWidget,
        desk: ChangeDesk,
        checkouts: Callable[[], Checkouts],
        person: Callable[[], Author],
    ) -> None:
        super().__init__(window, desk, checkouts, person)
        self.colours = STANDARD

    def set_colours(self, name: str) -> None:
        self.colours = name
        for w in self.windows:
            w.refresh()

    def marks_on(self, number: int) -> list[tuple[int, Lines]]:
        found = []
        for m in self.display.guide.marks if self.display is not None else ():
            if m.by == "person" and m.target.startswith(self.prefix):
                try:
                    found.append((m.number, self.desk.resolve(m.target)[1]))
                except (ExhibitError, PlaceError):
                    continue
        return found

    def targets(self, limit: int) -> list[Target]:
        """What is marked, then the files."""
        ex = self.desk.exhibits.get(self.desk.current)
        if ex is None:
            return []
        rows = [m.rows for m in ex.marks] + [(f.row,) for f in ex.change.files]
        names = dict.fromkeys(self.desk.name(1, Lines(r[0], r[-1])) for r in rows)
        return [t for n in names if (t := self.target(n)) is not None][:limit]

    def summary(self) -> Target | None:
        ex = self.desk.exhibits.get(self.desk.current)
        if ex is None:
            return None
        path = ex.change.files[0].path
        note = (
            f"any line: {self.prefix}{path};new=N, or ;old=N before the change, with ;text=word. "
            f"{self.prefix}{path} is the file"
        )
        return Target(self.prefix, f"Places in the change {ex.title}", "places", note=note)

    def keep_clear(self, name: str) -> list[QtCore.QRect]:
        out = super().keep_clear(name)
        found = self._meant(name)
        if found is not None:
            out += self._said(found[0].page, [n for m in found[1].marks for n in m.rows])
        return out

    def facts(self, name: str) -> dict:
        found = self._meant(name)
        if found is None:
            return {"gone": True}
        _, ex, place = found
        at = ex.change.place_of(place)
        commit = ex.change.base if at.side == "old" else ex.change.head
        return {
            "text": ex.code(replace(place, text="")),
            "change": ex.title,
            "place": str(at),
            "file": at.path,
            "revision": commit[:12],
        }
