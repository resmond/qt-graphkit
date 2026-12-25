"""The Explorer's sections that stand still under the repositories (Perspectives,
Work items, Journey, Frontiers).

``Foot`` draws ``graphkit_core.projection.sections`` ``SectionView``s with the panel's own rows, so
the keys, the menus and ``acted`` are the Explorer's. A folded section is one line; an open one
takes the room it needs, up to ``MOST`` of the panel for all of them, and scrolls by itself.
One that leads stands over the repositories (``Foot.top``), with an edge in the attention colour.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from graphkit_core.explorer.view import Text
from graphkit_core.mwidget import design as D
from graphkit_core.projection.sections import SectionView

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.explorer_row import LineRow

if TYPE_CHECKING:
    from qt_graphkit.widgets.explorer import ExplorerPanel

FACT_CHARS = 8
MOST = 0.6  # of the whole panel's height, for the sections together


class Section(QtWidgets.QFrame):
    def __init__(self, panel: ExplorerPanel, view: SectionView) -> None:
        super().__init__()
        self.panel, self.view = panel, None
        self.rows: dict[str, LineRow] = {}
        gap = D.space(0)
        lines = QtWidgets.QVBoxLayout(self)
        lines.setContentsMargins(gap, gap, gap, gap)
        lines.setSpacing(0)
        self.head = self._row(view.head)
        lines.addWidget(self.head)
        self.area = QtWidgets.QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        inner = QtWidgets.QWidget()
        inner.setObjectName("mpanel-inner")
        self.area.setWidget(inner)
        self.lines = QtWidgets.QVBoxLayout(inner)
        self.lines.setContentsMargins(0, 0, 0, 0)
        self.lines.setSpacing(D.BORDER["thick"])
        self.lines.addStretch(1)
        lines.addWidget(self.area)

    def _row(self, row) -> LineRow:
        w = self.rows[row.key] = self.panel.make_row(row)
        return w

    def show_section(self, view: SectionView) -> None:
        look = self.panel.look
        if view == self.view and self.head.look == look:
            return
        self.view = view
        keys = {r.key for r in (view.head, *view.rows)}
        for key in [k for k in self.rows if k not in keys]:
            w = self.rows.pop(key)
            if w.hasFocus():
                self.head.setFocus()
            self.lines.removeWidget(w)
            w.hide()
            w.deleteLater()
        for i, row in enumerate((view.head, *view.rows), -1):
            w = self.rows.get(row.key) or self._row(row)
            if w.row != row or w.look != look:
                w.show_row(row, look)
            if w is not self.head and self.lines.indexOf(w) != i:
                self.lines.insertWidget(i, w)
                w.show()
        self.area.setVisible(view.open)
        self.update()

    def wanted(self) -> int:
        """How high its rows are."""
        if self.view is None or not self.view.open:
            return 0
        rows = [self.rows[r.key].height() for r in self.view.rows]
        return sum(rows) + max(len(rows) - 1, 0) * self.lines.spacing()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        """The ground of an open card; the difference in shade is the edge."""
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.panel.look.colour("surface-raised"))
        r, box = D.radius("medium"), QtCore.QRectF(self.rect())
        if self.view is not None and self.view.leads:
            edge = D.BORDER["thick"]
            p.setPen(QtGui.QPen(self.panel.look.colour("mark"), edge))
            box.adjust(edge / 2, edge / 2, -edge / 2, -edge / 2)
        p.drawRoundedRect(box, r, r)


class Foot(QtWidgets.QWidget):
    def __init__(self, panel: ExplorerPanel) -> None:
        super().__init__()
        self.panel = panel
        self.views: tuple[SectionView, ...] = ()
        self.sections: dict[str, Section] = {}
        self.column = QtWidgets.QVBoxLayout(self)
        gap = D.space(0)
        self.column.setContentsMargins(gap, 0, gap, gap)
        self.column.setSpacing(gap)
        self.top = QtWidgets.QWidget()  # over the panel, for the one that leads
        self.above = QtWidgets.QVBoxLayout(self.top)
        self.above.setContentsMargins(gap, gap, gap, 0)
        self.above.setSpacing(gap)
        self.top.hide()
        self.hide()  # until there are sections

    def show_sections(self, views: Sequence[SectionView]) -> None:
        self.views = tuple(views)
        for v in self.views:
            s = self.sections.get(v.name)
            if s is None:
                s = self.sections[v.name] = Section(self.panel, v)
            s.show_section(v)
        for column, leads in ((self.above, True), (self.column, False)):
            for i, v in enumerate(v for v in self.views if v.leads == leads):
                if column.indexOf(self.sections[v.name]) != i:
                    column.insertWidget(i, self.sections[v.name])
                    self.sections[v.name].show()
        self.top.setVisible(any(v.leads for v in self.views))
        self.setVisible(any(not v.leads for v in self.views))
        self.fit()

    def fit(self) -> None:
        """Gives the open sections their heights: what they need, else a fair share of the room."""
        whole = self.parentWidget()
        if whole is None:
            return
        heads = sum(s.head.height() + 3 * D.space(0) for s in self.sections.values())
        room = max(round(whole.height() * MOST) - heads, 0)
        left = sorted((s for s in self.sections.values()), key=lambda s: s.wanted())
        while left:
            s = left.pop(0)
            high = min(s.wanted(), room // (len(left) + 1))
            s.area.setFixedHeight(high)
            room -= high

    def least_width(self) -> int:
        """How wide the title lines need to be: name, buttons and a few words of the fact."""
        wides = [
            s.head.wide((*s.view.head.left[:1], *(Text(a.text) for a in s.view.head.acts)))
            + s.head.wide((Text("0" * FACT_CHARS),))
            for s in self.sections.values()
        ]
        return max(wides, default=0) + 6 * D.space(2)

    def line_rows(self, leads: bool = False) -> list[LineRow]:
        """Of those under the repositories, or of the one that leads."""
        views = [v for v in self.views if v.leads == leads]
        some = ((self.sections[v.name], r) for v in views for r in (v.head, *v.rows))
        return [s.rows[r.key] for s, r in some]

    def reveal(self, row: LineRow) -> bool:
        """Scrolls to ``row`` if it is one of these."""
        for s in self.sections.values():
            if row in s.rows.values():
                if row is not s.head:
                    s.area.ensureWidgetVisible(row, 0, 0)
                return True
        return False


class Footed(QtWidgets.QWidget):
    """The Explorer over its foot."""

    def __init__(self, panel: ExplorerPanel) -> None:
        super().__init__()
        self.panel = panel
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(panel.foot.top)
        column.addWidget(panel, 1)
        column.addWidget(panel.foot)
        self.setFocusProxy(panel)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.panel.foot.fit()
