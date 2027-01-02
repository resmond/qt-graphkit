"""The **outline panel**: a draft of an axis as rows, with its design anchors. It is the widget
round graphkit-core's ``outline.panel.Outline``: it paints that one's state (``OutlineRows``), says
what stands round the rows, and hands every press on. What a click means is the cascade's.

- **Design anchors** is an option in the panel's "…" (``options``, for the hook a panel of the desk
  has: ``MPanels.extras``). While it is on, an "@" stands beside each fold mark and one in the head.
- **A clause is edited beside the panel** (``ClauseCard``), never over it: ``placing.beside`` says
  where. What the panel is to whoever places it is ``around`` (on the desk: the panel's own frame).
  Where no side has room, no clause is opened, and the person is told.
- **The panel's activity** is that it looks whether the draft's file changed, every ``LOOKS_MS``.
  In design mode it does not (``pause``, ``resume``). A host with more activity gives its own
  ``pausing``, which is asked first and may say that it cannot.
- **Esc** goes to what has the keyboard, as everywhere: in the card it cancels the edit, in the
  panel it turns design anchors off. Elsewhere it is not taken, so the cards keep their own Esc.
"""

from __future__ import annotations

from collections.abc import Callable
from html import escape

from graphkit_core.cascade import rows as R
from graphkit_core.cascade.design import NO_ROOM, Table
from graphkit_core.cascade.pausing import NothingToPause, Pausing
from graphkit_core.mwidget import design as D
from graphkit_core.mwidget.placing import beside
from graphkit_core.outline.file import DraftFile
from graphkit_core.outline.panel import Outline
from graphkit_core.outline.state import WORDS

from qt_graphkit._qt import Qt, QtCore, QtWidgets, Signal
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.clause_card import ClauseCard
from qt_graphkit.widgets.look import follow, scheme_at
from qt_graphkit.widgets.outline_rows import COLOURS, OutlineRows
from qt_graphkit.widgets.overlays import window_room

LOOKS_MS = 500  # how often the draft's file is looked at
LOOK, STAND = "look at the draft", "stand beside"  # what the arranger runs for it
OPTION = "Design anchors"
HEAD = "head"  # the "@" in the head, as a part


class OutlinePanel(QtWidgets.QWidget):
    """``more`` is what ``Outline`` takes besides: its store, its instance, the preset it is drawn
    from until a cascade is written, its matching."""

    told = Signal()  # it shows another state now

    def __init__(
        self,
        file: DraftFile | None = None,
        parent: QtWidgets.QWidget | None = None,
        pausing: Pausing | None = None,
        table: Table | None = None,
        around: Callable[[], QtWidgets.QWidget] | None = None,
        **more,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("outline-panel")
        self.pausing: Pausing = pausing or NothingToPause()
        self.table, self.around, self.more = table or Table(), around or (lambda: self), more
        self.outline: Outline | None = None
        self.card: ClauseCard | None = None  # made when a clause is first opened
        self.crowded = False  # a clause is open, and its card has no room now
        self._watched: list[QtWidgets.QWidget] = []

        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(D.SPACE[1], D.SPACE[0], D.SPACE[1], D.SPACE[0])
        box.setSpacing(D.SPACE[0])
        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(D.SPACE[0])
        self.head = self._label()
        bar.addWidget(self.head, 1)
        self.definitions = self._button("Definitions", "Open or close every definition")
        self.definitions.setCheckable(True)
        self.definitions.clicked.connect(lambda on=False: self.outline.open_all(on))
        self.fold = self._button("Fold all", "Fold or unfold every row that has rows under it")
        self.fold.setCheckable(True)
        self.fold.clicked.connect(lambda on=False: self.outline.fold_all(on))
        self.at = self._button("@", "Design anchor: the clause for the rows off the root")
        self.at.setObjectName("outline-at")
        self.at.setAccessibleName("Design anchor for the rows off the root")
        self.at.clicked.connect(lambda _=False: self.open_clause(None))
        self.at.hide()
        for b in (self.at, self.definitions, self.fold):
            bar.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(bar)
        self.rows = OutlineRows()
        self.rows.pressed.connect(self._pressed)
        box.addWidget(self.rows, 1)
        self.foot = self._label()
        box.addWidget(self.foot)
        self.looks = arranger.every(self, LOOK, LOOKS_MS, self._look)
        follow(self, self._dress)
        if file is not None:
            self.open(file)
        else:
            self._say()

    def _label(self) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel()
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setWordWrap(True)
        label.setMinimumWidth(1)
        return label

    def _button(self, words: str, tip: str) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(words)
        b.setToolTip(tip)
        b.setAutoDefault(False)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return b

    # ---- the draft
    def open(self, file: DraftFile) -> None:
        """Another draft: what was being edited in the one before is cancelled."""
        if self.outline is not None:
            self.outline.set_anchors(False)
        self.outline = None  # until the new one is whole
        self.outline = Outline(file, pausing=self, table=self.table, told=self._again, **self.more)
        self.looks.start()
        self._again()

    def _look(self) -> None:
        if self.isVisible():
            self.outline.look()

    # ---- its activity (``cascade.pausing``)
    def pause(self) -> bool:
        if not self.pausing.pause():
            return False
        self.looks.stop()
        self.outline.watch.pause()
        return True

    def resume(self) -> None:
        self.outline.watch.resume()
        self.looks.start()
        self.pausing.resume()

    # ---- design anchors
    def options(self, menu: QtWidgets.QMenu) -> None:
        """This panel's own option in its "…"."""
        act = menu.addAction(OPTION)
        act.setCheckable(True)
        act.setChecked(self.outline is not None and self.outline.design.on)
        act.setEnabled(self.outline is not None)
        act.setToolTip("Show an @ wherever a clause of this panel can be edited")
        act.triggered.connect(lambda on=False: self.set_anchors(on))

    def set_anchors(self, on: bool) -> bool:
        """Design anchors on or off; whether they are on now."""
        now = self.outline is not None and self.outline.set_anchors(on)
        if now:  # Esc turns them off, so the keyboard is here
            self.rows.setFocus(Qt.FocusReason.OtherFocusReason)
        return now

    def open_clause(self, key: str | None) -> None:
        """The clause for the rows under this row, or for those off the root."""
        self.outline.open_clause(key)
        if key is not None:
            self.rows.show_row(key)

    def _pressed(self, key: str, role: str, shift: bool, ctrl: bool) -> None:
        if self.outline.press(key, role, shift, ctrl) == R.DESIGN:
            self.rows.show_row(key)  # what the clause is for is seen: the panel is the preview

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        plain = event.key() == Qt.Key.Key_Escape and not event.modifiers()
        if plain and self.outline is not None and self.outline.escape():
            return
        super().keyPressEvent(event)

    # ---- what it shows
    def _again(self) -> None:
        if self.outline is None:
            return
        state = self.outline.state
        self.rows.set_state(state, seen=self.isVisible())
        self.at.setVisible(state.head_anchor)
        self._say()
        self._card()
        self.told.emit()

    def _say(self) -> None:
        """What stands round the rows, in the panel's text size."""
        for b in (self.definitions, self.fold):
            b.setEnabled(self.outline is not None)
        if self.outline is None:
            self.head.setText("No draft is open.")
            self.foot.setText("")
            return
        said = self.outline.around()
        c, base = D.COLOURS[scheme_at()], self.fontInfo().pixelSize()

        def span(text: str, role: str, kind: str = "", bold: bool = False) -> str:
            size = f"font-size:{D.px(base, kind)}px;" if kind else ""
            weight = "font-weight:bold;" if bold else ""
            return f'<span style="color:{c[role]};{size}{weight}">{escape(text)}</span>'

        head = span(said.title, "title", "title", bold=True)
        if said.question:
            head += f"&nbsp;&nbsp; {span(said.question, 'text', 'title')}"
        if said.note:
            head += f"<br>{span(said.note, 'text-dim')}"
        self.head.setText(head)
        lines = [
            " &nbsp;·&nbsp; ".join(
                f"{span(sign, COLOURS[R.STANDING, standing])} {span(f'{words} {n}', 'text')}"
                for standing, sign, words, n in said.legend
            ),
            span(said.last, "text-dim") if said.last else "",
        ]
        told = (said.said, NO_ROOM if self.crowded else "", said.problem)
        lines += [span(line, "warn") for line in dict.fromkeys(told) if line]
        self.foot.setText("<br>".join(line for line in lines if line))
        self.fold.setChecked(said.all_folded)
        self.definitions.setChecked(said.all_opened)

    # ---- the clause card, beside the panel
    def _card(self) -> None:
        shown = self.outline.design.card
        if shown is None:
            self.crowded = False
            if self.card is not None and self.card.shown is not None:
                typed = QtWidgets.QApplication.focusWidget()
                had = typed is not None and (typed is self.card or self.card.isAncestorOf(typed))
                self.card.put_away()
                if had:
                    self.rows.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        opens = self.card is None or self.card.shown is None
        if self.card is None:
            self.card = ClauseCard(self.window())
            self.card.selected.connect(lambda slot: self.outline.design.select(slot))
            self.card.chosen.connect(lambda key, choice: self.outline.design.choose(key, choice))
            self.card.accepted.connect(lambda: self.outline.design.accept())
            self.card.cancelled.connect(lambda: self.outline.design.cancel())
        self.card.setFont(self.font())
        if opens and self._place() is None:
            self.outline.design.turn_back()
            return
        self.card.show_clause(shown)
        if opens:
            self._watch()
            self._stand()

    def _place(self) -> QtCore.QRect | None:
        """Where the card stands: beside the panel, in what the window leaves for it."""
        panel, window = self.around(), self.card.parentWidget()
        at = QtCore.QRect(panel.mapTo(window, QtCore.QPoint(0, 0)), panel.size())
        box = beside(at.getRect(), *self.card.sizes(), window_room(window).getRect())
        return QtCore.QRect(*box) if box is not None else None

    def _stand(self) -> None:
        """The card goes along with the panel: out of sight with it, and back with it."""
        if self.card is None or self.card.shown is None:
            return
        at = self._place() if self.isVisible() else None
        crowded = at is None and self.isVisible()
        if at is not None:
            self.card.stand(at)
        else:
            self.card.away()
        if crowded != self.crowded:
            self.crowded = crowded
            self._say()

    def _watch(self) -> None:
        """What the card's place hangs on: the panel, and the window."""
        for w in self._watched:
            w.removeEventFilter(self)
        self._watched = [self.around(), self.card.parentWidget()]
        for w in self._watched:
            w.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kinds = QtCore.QEvent.Type
        if event.type() in (kinds.Move, kinds.Resize, kinds.Show, kinds.Hide):
            arranger.soon(self, STAND, self._stand)
        return False

    # ---- its parts, for who points at them
    def spot(self, name: str) -> tuple[QtWidgets.QWidget, QtCore.QRect] | None:
        """A part by its name, and where it is in the widget that paints it: ``head`` (the "@" in
        the head), or a row by its key, its words or its mini-id, with a piece of it: ``b``,
        ``b/fold``, ``b/anchor``."""
        if name == HEAD:
            return (self.at, self.at.rect()) if self.at.isVisible() else None
        key, role = self.named(name)
        rect = self.rows.spot(key, role) if key else QtCore.QRect()
        return (self.rows.viewport(), rect) if not rect.isEmpty() else None

    def named(self, name: str) -> tuple[str, str]:
        """The key of a shown row that is called so, and the piece of it ("": no such row)."""
        row, _, role = name.rpartition("/")
        if role not in (*R.ROLES, R.ROW, WORDS):
            row, role = name, R.ROW
        found = self.outline.state.named(row) if self.outline is not None else None
        return (found.key if found is not None else ""), role

    # ---- Qt's
    def _dress(self, scheme: str) -> None:
        c = D.COLOURS[scheme]
        self.at.setStyleSheet(f"#outline-at {{ color: {c['accent-text']}; font-weight: bold; }}")
        self._say()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.FontChange and "looks" in vars(self):
            self._say()
            if self.card is not None:
                self.card.setFont(self.font())
                arranger.soon(self, STAND, self._stand)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        arranger.soon(self, STAND, self._stand)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        arranger.soon(self, STAND, self._stand)


__all__ = ["OPTION", "OutlinePanel"]
