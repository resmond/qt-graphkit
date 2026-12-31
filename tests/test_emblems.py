"""Emblems: a letter in a circle on each thing a note is about (D121)."""

import pytest
from graphkit_core.mwidget import design as D
from graphkit_core.notes import Activity, Folder
from graphkit_core.talk.dictation import Speech
from graphkit_core.talk.hearing import HearingConfig

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import NoteCard
from qt_graphkit.widgets.emblems import Emblem, EmblemLayer


@pytest.fixture
def window(qtbot):
    w = QtWidgets.QWidget()
    w.resize(1200, 800)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_a_circle_stands_on_the_corner_of_its_thing_and_follows_it(window):
    places = {"node:Sketch": QtCore.QRect(300, 200, 160, 60), "pace": QtCore.QRect(0, 0, 90, 30)}
    layer = EmblemLayer(window)
    layer.where = places.get
    layer.show({"node:Sketch": "a", "pace": "b", "node:Gone": "c"})
    a, b = layer.at("node:Sketch"), layer.at("pace")
    assert a.center() == QtCore.QPoint(300, 200) or a.contains(QtCore.QPoint(300, 200))
    assert window.rect().contains(b) and b.topLeft() == QtCore.QPoint(0, 0)  # whole at the edge
    assert layer.at("node:Gone") is None  # it is not on the screen: no circle
    assert layer.drawn["node:Sketch"].letter == "a" and a.width() == a.height()
    text = QtGui.QFontInfo(window.font()).pointSizeF()  # its letter is larger than the text
    letter = QtGui.QFontInfo(layer.drawn["pace"].font()).pointSizeF()
    assert letter == pytest.approx(D.EMBLEM_TEXT * text, 0.1) and D.EMBLEM_TEXT > 1.4
    assert layer.drawn["pace"].testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    places["node:Sketch"] = QtCore.QRect(500, 400, 160, 60)  # the graph was moved
    layer.place()
    assert layer.at("node:Sketch").contains(QtCore.QPoint(500, 400))
    layer.show({"pace": "b"})  # one was taken away: the other keeps its circle and its letter
    assert set(layer.drawn) == {"pace"} and layer.drawn["pace"].letter == "b"
    layer.clear()
    assert not layer.drawn


def test_the_box_is_dark_with_round_corners(window):
    emblem = Emblem(window, "a")
    emblem.show()
    picture = emblem.grab().toImage()
    ground = picture.pixelColor(emblem.width() // 2, 3)  # inside the circle, above the letter
    assert ground == QtGui.QColor(D.EMBLEM["ground"])
    assert picture.pixelColor(0, 0) != ground  # its corner is round: the window shows there
    assert Emblem(window, "aa").width() > emblem.width()  # two letters: longer, as high


@pytest.fixture
def note(window, tmp_path):
    selected, saved = ["Sketch"], []

    def context():
        return {
            "nodes": list(selected),
            "where": "a test",
            "state": {},
            "source": "",
            "activity": Activity(),
            "titles": {"pace": "Revelation Pace"},
        }

    card = NoteCard(
        window, context, Speech(False, "not in tests"), HearingConfig(), folder=Folder(tmp_path)
    )
    card.where = {
        "node:Sketch": QtCore.QRect(300, 200, 160, 60),
        "node:Paths": QtCore.QRect(600, 200, 160, 60),
        "pace": QtCore.QRect(900, 100, 90, 30),
    }.get
    card.saved.connect(saved.append)
    card.setGeometry(40, 400, 520, 260)
    card.show()
    card.open()
    return card, selected, saved


def test_what_a_note_is_about_has_letters_on_the_card_on_the_screen_and_in_the_note(note, qtbot):
    card, selected, saved = note
    assert card.nodes.text() == "📎 ⓐ Sketch"
    assert card.layer.at("node:Sketch").contains(QtCore.QPoint(300, 200))
    card.toggle_target("pace")  # a part of the window is picked
    assert card.nodes.text() == "📎 ⓐ Sketch, ⓑ Revelation Pace"
    selected.append("Paths")  # and another node is selected in the graph
    qtbot.waitUntil(lambda: "ⓒ Paths" in card.nodes.text())  # the card looks again by itself
    assert card.nodes.text() == "📎 ⓐ Sketch, ⓒ Paths, ⓑ Revelation Pace"
    assert card.layer.at("node:Paths") is not None and card.layer.at("pace") is not None
    card.toggle_target("pace")  # taken away: the others keep their letters
    assert card.nodes.text() == "📎 ⓐ Sketch, ⓒ Paths" and card.layer.at("pace") is None
    card.text.setPlainText("a hides c")
    qtbot.keyClick(card.text, Qt.Key.Key_Return)
    assert saved[0].letters == {"a": "node:Sketch", "c": "node:Paths"}
    assert card.nodes.text() == "📎 ⓐ Sketch, ⓑ Paths"  # the next note begins again
    card.edit(saved[0])  # taken up again: it goes on from the letters it had
    card.toggle_target("pace")
    assert card.nodes.text() == "📎 ⓐ Sketch, ⓒ Paths, ⓓ Revelation Pace"
    told = []
    card.resized.connect(lambda: told.append(card.nodes.heightForWidth(card.nodes.width())))
    one = card.nodes.heightForWidth(card.nodes.width())
    for name in ("authoring-tuning/a-long-name-of-a-field", "another-card/with-a-long-name-too"):
        card.toggle_target(name)  # more than a line of them: its host gives the card more room
    card.toggle_target("a-third-card/and-one-more-long-name-of-a-field-on-it")
    assert told and told[-1] > one
    card.hide()  # the note is put away: no circle stays on the window
    assert not card.layer.drawn
