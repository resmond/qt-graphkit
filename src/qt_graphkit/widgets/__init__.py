"""Embeddable widgets: ``GraphWidget`` (scene, property panel, status) and ``PropertyPanel``, a
``BackstageWindow`` (D32), ``EvidenceWindows`` (code to look at, point at and comment on, D41),
``ChangeWindows`` (a proposed change, the same way, D45) and
``GuideDisplay`` (guided display: an agent points and explains), ``CaptureBar`` (what the person
says waits there for Go, D51), ``MakeRoom`` (panels give way
to the one in focus, D43), ``Crumbs`` (the line of stages, D47) and
``Accordion`` (lists that fold once something is picked, D46), ``MWidgets`` (malleable bars
the person rearranges in place, D63). ``SequenceStrip`` (steps in a
line, and where one is, D109) and ``PresenterWindow`` (for the second screen, D110).
``RevelationView`` paints code from the core's reveal state (the Revelation-renderer, D66).
``AuthoringView`` authors a query on the schema with cards, snuggles and phantoms, with its
``Overview`` (mini-map) and ``FocusSteps`` (D67). ``UnfoldingBody`` and ``CursorBody`` draw an
MWidget card the unfolding way; ``NoteCard`` takes quick notes (with ``Bubbles`` and an
``OfferToast``) and grows into ``SuperPanels``, super-notes' statement (D68).
``ArrangedView`` shows a layered graph flat, melded or as a stack of planes (D70, provisional).
``Bottom`` places the controls that stand along the bottom of the window (D72).
``ExplorerPanel`` lists the person's repositories, one card open; ``LookInside`` shows the start of
a file beside its row, and ``DiffPanel`` a file's difference.
``ApprovalCard`` asks the person what a model may do, without blocking the window; ``WaitingItem``
is its place in a bar, and ``ask`` the dialog for a question after the person's own click (D80).
``OutlinePanel`` shows a draft as rows drawn from a cascade (``OutlineRows``, on ``GlidingRows``),
with design anchors, whose clauses are edited in a ``ClauseCard`` beside it."""

from qt_graphkit.widgets.accordion import Accordion
from qt_graphkit.widgets.approval import ApprovalCard, WaitingItem, ask, dialog_buttons
from qt_graphkit.widgets.arrangement import ArrangedView
from qt_graphkit.widgets.authoring import AuthoringView, FocusSteps, Overview
from qt_graphkit.widgets.backstage import BackstageWindow
from qt_graphkit.widgets.bottom import Bottom
from qt_graphkit.widgets.capture import CaptureBar
from qt_graphkit.widgets.card import MWidgetCard
from qt_graphkit.widgets.change import ChangeWindow, ChangeWindows
from qt_graphkit.widgets.clause_card import ClauseCard
from qt_graphkit.widgets.diff_panel import DiffPanel
from qt_graphkit.widgets.evidence import EvidenceWindow, EvidenceWindows
from qt_graphkit.widgets.explorer import ExplorerPanel
from qt_graphkit.widgets.graph_widget import GraphWidget, describe_expansion, describe_load
from qt_graphkit.widgets.guide import GuideDisplay
from qt_graphkit.widgets.hinted_list import HintedList
from qt_graphkit.widgets.look_inside import LookInside
from qt_graphkit.widgets.mpanels import MPanels, TextControls, ZoomControls
from qt_graphkit.widgets.mwidget import MWidgetBar, MWidgetEditor, MWidgetMenuBar, MWidgets
from qt_graphkit.widgets.outline_panel import OutlinePanel
from qt_graphkit.widgets.outline_rows import OutlineRows
from qt_graphkit.widgets.path_panel import PathPanel
from qt_graphkit.widgets.presenter import PresenterWindow
from qt_graphkit.widgets.property_panel import PropertyPanel
from qt_graphkit.widgets.quicknote import Bubbles, NoteCard, OfferToast
from qt_graphkit.widgets.revelation import RevelationView
from qt_graphkit.widgets.room import MakeRoom
from qt_graphkit.widgets.scriptpath import ScriptpathControl
from qt_graphkit.widgets.sequence import SequenceStrip
from qt_graphkit.widgets.stage import Crumbs
from qt_graphkit.widgets.supernotes import SuperPanels
from qt_graphkit.widgets.unfolding import CursorBody, UnfoldingBody

__all__ = [
    "ClauseCard",
    "OutlinePanel",
    "OutlineRows",
    "ApprovalCard",
    "WaitingItem",
    "ask",
    "dialog_buttons",
    "DiffPanel",
    "ExplorerPanel",
    "HintedList",
    "LookInside",
    "ArrangedView",
    "AuthoringView",
    "CursorBody",
    "UnfoldingBody",
    "Bubbles",
    "NoteCard",
    "OfferToast",
    "SuperPanels",
    "FocusSteps",
    "Overview",
    "GraphWidget",
    "PathPanel",
    "PresenterWindow",
    "PropertyPanel",
    "RevelationView",
    "ScriptpathControl",
    "SequenceStrip",
    "Accordion",
    "BackstageWindow",
    "Bottom",
    "CaptureBar",
    "GuideDisplay",
    "ChangeWindow",
    "ChangeWindows",
    "EvidenceWindow",
    "Crumbs",
    "MakeRoom",
    "MPanels",
    "TextControls",
    "ZoomControls",
    "MWidgetBar",
    "MWidgetCard",
    "MWidgetMenuBar",
    "MWidgetEditor",
    "MWidgets",
    "EvidenceWindows",
    "describe_expansion",
    "describe_load",
]
