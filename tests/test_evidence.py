"""The evidence window: the page, shading, whose scrolling it is, pointing, marks and comments."""

import pytest
from graphkit_core.exhibit import (
    Author,
    Checkouts,
    CommentStore,
    Desk,
    Lines,
    Origin,
    Shade,
    code_exhibit,
)
from graphkit_core.guide import DRIVING, PAUSED
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import EvidenceWindows, GuideDisplay
from qt_graphkit.widgets.evidence import DWELL_MS, CodePage, code_column
from qt_graphkit.widgets.marks import text_of
from qt_graphkit.widgets.overlays import FloatingCard

CODE = [f"    int value{n} = {n};  // 𝛼 line {n}" for n in range(1, 301)]
CODE[99] = "void Demo::count(Thing<int>& things) { touched += 1; }"
ADA = Author("Ada")
HELD = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier


def exhibit(first=90, last=130, file="src/demo.cpp"):
    origin = Origin(file, first, last, "Demo::count", "demo", "abc1234", "u:count")
    return code_exhibit(CODE, origin, [Shade(Lines(100, 101), "evidence")])


@pytest.fixture
def window(qtbot, tmp_path):
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    w.setCentralWidget(QtWidgets.QTextEdit())
    w.resize(1200, 800)
    w.launched = []
    desk = Desk(CommentStore(tmp_path / "comments"))
    w.ev = EvidenceWindows(w, desk, lambda: Checkouts({}), lambda: ADA)
    w.ev.find_editor = lambda: "/fake/code"
    w.ev.launch = lambda command: w.launched.append(command) or True
    w.display = GuideDisplay(w)
    w.display.add_places(w.ev)
    w.display.glide_ms = 0
    w.desk = desk
    w.show()
    qtbot.waitExposed(w)
    yield w
    w.display.clear()
    w.display.guide.marks.clear()


@pytest.fixture
def shown(window):
    window.desk.show(exhibit())
    return window.ev.current()


def result(later):
    got = []
    later.then(lambda value, error: got.append((value, error)))
    return got[0] if got else None


def wheel(page, turn=-1200, held=Qt.KeyboardModifier.NoModifier):
    at = QtCore.QPointF(60, 60)
    event = QtGui.QWheelEvent(
        at,
        page.viewport().mapToGlobal(at),
        QtCore.QPoint(),
        QtCore.QPoint(0, turn),
        Qt.MouseButton.NoButton,
        held,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QtWidgets.QApplication.sendEvent(page.viewport(), event)
    QtWidgets.QApplication.processEvents()


def click_number(qtbot, shown, n, held=Qt.KeyboardModifier.NoModifier):
    shown.page.go(Lines(n, n))
    at = shown.page.margin_tip(n) + QtCore.QPoint(14, 0)
    qtbot.mouseClick(shown.page.viewport(), Qt.MouseButton.LeftButton, held, at)


# ---- the page ----------------------------------------------------------------------------------
def test_a_function_is_shown_with_its_evidence_in_view(shown):
    assert shown.isVisible() and shown.title.text() == "1  Demo::count"
    assert 100 in shown.page.in_view() and "lines 90 to 130 at abc1234" in shown.origin.text()
    assert "Evidence" in shown.legend.text() and "lines 100 to 101" in shown.legend.text()
    assert shown.exhibit.shown == Lines(84, 136)  # not the whole file
    event = type("E", (), {"kind": "more", "id": "below", "action": ""})
    shown._event(event)
    assert shown.exhibit.shown.last == 176


def test_a_shaded_line_is_coloured_across_the_whole_page(shown):
    """Judged by the picture: a call that raises nothing may still draw nothing."""
    page = shown.page
    image = page.viewport().grab().toImage()
    row, plain = page.line_rect(100), page.line_rect(103)
    x = page.viewport().width() - 5
    shaded = image.pixelColor(x, row.center().y())
    assert shaded != image.pixelColor(x, plain.center().y())
    assert shaded == image.pixelColor(x, page.line_rect(101).center().y())


def test_the_word_on_the_page_is_the_word_in_the_file(shown):
    """Also after characters that take two places in a Qt document."""
    page = shown.page
    for place in (Lines(100, 100, "touched"), Lines(103, 103, "line 103")):
        assert page._word_cursor(place).selectedText() == place.text
        box = page.place_rect(place)
        assert box.width() > 20 and box.top() == page.line_rect(place.first).top()


def test_copying_gives_the_code_without_numbers_and_notes(qtbot, shown, window):
    window.desk.comment(0, Lines(100, 100), "a note", ADA)
    clip = QtWidgets.QApplication.clipboard()
    click_number(qtbot, shown, 99)
    click_number(qtbot, shown, 101, Qt.KeyboardModifier.ShiftModifier)
    assert shown.clicked == Lines(99, 101) and shown.about() == Lines(99, 101)
    shown.copy.click()
    assert clip.text() == "\n".join(CODE[98:101]) + "\n"
    page = shown.page
    cursor = QtGui.QTextCursor(page._blocks[100])
    cursor.setPosition(page._blocks[101].position() + 30, QtGui.QTextCursor.MoveMode.KeepAnchor)
    page.setTextCursor(cursor)
    page.copy()
    assert clip.text().splitlines()[0] == CODE[99] and "note" not in clip.text()
    assert page.selected() == Lines(100, 101)
    data = page.createMimeDataFromSelection()
    assert data.formats() == ["text/plain"] and data.text() == page.selected_code()


def test_zoom_keeps_the_line_and_the_fixed_width_font(shown):
    page = shown.page
    before, tall = page.in_view().first, page.line_rect(100).height()
    wheel(page, 120, Qt.KeyboardModifier.ControlModifier)
    shown.larger.click()
    assert page.line_rect(100).height() > tall and abs(page.in_view().first - before) <= 1
    assert QtGui.QFontInfo(page.document().defaultFont()).fixedPitch()


def test_find_goes_through_the_whole_file(shown):
    shown.find_text.setText("LINE 25")
    assert shown.find_count.text() == "2 of 11"  # line 25 is above: it starts in the view
    assert 250 in shown.page.in_view()
    for _ in range(10):
        shown.find_next()
    assert shown.find_count.text() == "1 of 11" and 25 in shown.page.in_view()
    shown.find_text.setText("nowhere")
    assert shown.find_count.text() == "not found"


# ---- windows -----------------------------------------------------------------------------------
def test_a_pinned_window_stays_and_the_next_one_is_separate(window, shown):
    window.desk.show(exhibit(200, 210))
    assert window.ev.current() is shown and list(window.desk.exhibits) == [2]
    shown.pin.setChecked(True)
    window.desk.show(exhibit(20, 30))
    assert window.ev.current() is not shown and shown.number == 2 and shown.isVisible()
    assert window.desk.show(exhibit(200, 210)).number == 2  # in its own window again
    shown.close_button.click()
    assert shown.isHidden() and list(window.desk.exhibits) == [3]


def test_a_comment_being_written_is_never_lost(window, shown):
    shown.write_comment(Lines(100, 100))
    shown.words.setPlainText("half a thought")
    window.desk.show(exhibit(200, 210))
    assert shown.words.toPlainText() == "half a thought" and shown.number == 1
    shown.close_button.click()
    assert shown.isVisible() and "save or cancel" in shown.said.text()


def test_its_place_and_zoom_are_remembered(window, shown):
    kept = []
    window.ev.remembered.connect(kept.append)
    shown.move_to(QtCore.QPoint(300, 100), moved=True)
    shown.larger.click()
    assert kept[-1]["zoom"] == pytest.approx(1.1) and 0 < kept[-1]["share"][0] < 1
    window.ev.restore(**kept[-1])
    shown.pin.setChecked(True)
    window.desk.show(exhibit(200, 210))
    assert window.ev.current().zoom == pytest.approx(1.1)


def test_the_editor_is_started_without_a_shell_or_greyed_out_with_the_reason(window, shown, repo):
    assert not shown.editor.isEnabled() and "not in a working copy" in shown.editor.toolTip()
    files = Checkouts({"demo": repo})
    window.ev.checkouts = lambda: files
    window.desk.show(exhibit(200, 210, "demo.cpp"))
    assert shown.editor.isEnabled() and "DIFFERENT" in shown.origin.text()
    shown.editor.click()
    assert window.launched == [["/fake/code", "--goto", f"{repo.resolve()}/demo.cpp:200"]]
    assert "different" in shown.said.text()
    window.ev.find_editor = lambda: ""
    window.desk.show(exhibit(200, 210, "demo.cpp"))
    assert not shown.editor.isEnabled() and "not found" in shown.editor.toolTip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    (root / "demo.cpp").write_text("\n".join([*CODE[:204], "changed", *CODE[205:]]) + "\n")
    return root


# ---- pointing ----------------------------------------------------------------------------------
def guide(window):
    g = window.display.guide
    g._set(DRIVING)
    return g


def test_the_pointer_stands_in_the_margin_beside_the_line(window, shown):
    d, g = window.display, guide(window)
    assert result(g.point("code:lines=120", "here")) == ({"at": "code:lines=120"}, False)
    rect = shown.page.line_rect(120)
    room = shown.page.viewport()
    assert abs(rect.center().y() / room.height() - 0.4) < 0.06
    tip = room.mapFrom(window, d.pointer.tip())
    assert rect.top() <= tip.y() <= rect.bottom() and d.pointer.sideways
    assert tip.x() <= shown.page.margin_tip(120).x() + 1  # left of the number
    assert d.light.isVisible() and d.light.height() <= rect.height() + 6
    # it stays on the line while the page scrolls, and hides with it
    bar = shown.page.verticalScrollBar()
    bar.setValue(bar.value() - 40)
    assert abs(room.mapFrom(window, d.pointer.tip()).y() - (tip.y() + 40)) <= 1
    bar.setValue(0)
    assert not d.pointer.isVisible() and not d.light.isVisible()


def test_a_word_and_a_line_outside_the_part_shown(window, shown):
    g = guide(window)
    out, error = result(g.point("code:lines=103;text=value103"))
    assert not error and window.display.light.width() < 200
    assert result(g.point("code:lines=280"))[0] == {"at": "code:lines=280"}
    assert 280 in shown.page.in_view()
    with pytest.raises(Exception, match="no target"):
        g.point("code:lines=999")
    with pytest.raises(Exception, match="no target"):
        g.point("code:lines=103;text=nowhere")


def test_targets_are_offered_by_name(window, shown):
    names = [t.name for t in window.display.targets("code:")]
    assert names == ["code:lines=100-101", "code:lines=90-130"]
    assert [t.name for t in window.display.targets("code:lines=120")] == ["code:lines=120"]
    summary = next(t for t in window.display.targets() if t.name == "code:")
    assert "code:lines=N" in summary.note
    assert window.display.target("code:1:lines=100").title == "line 100 of Demo::count"


def test_the_person_scrolling_during_a_glide_stops_it_at_once(qtbot, window, shown):
    g, page = guide(window), shown.page
    window.display.glide_ms = 400
    page.go(Lines(86, 86))
    later = g.point("code:lines=130")
    qtbot.waitUntil(lambda: page.verticalScrollBar().value() > 40, timeout=2000)
    wheel(page, 1200)  # back up, against the glide
    assert not page.gliding and shown.look().moved_by == "person"
    stopped = page.verticalScrollBar().value()
    qtbot.waitUntil(lambda: later.done, timeout=2000)
    assert page.verticalScrollBar().value() == stopped  # nothing moved it since
    assert result(later)[0]["in_view"] is False and not window.display.pointer.isVisible()
    assert shown.back.isVisible() and shown.back.text() == "Back to line 130"
    assert g.state == DRIVING  # scrolling is looking, not taking over
    shown.back.click()
    qtbot.waitUntil(lambda: 130 in page.in_view() and not page.gliding, timeout=2000)
    assert not shown.back.isVisible()


def test_a_press_on_the_scroll_bar_is_theirs_and_our_own_scrolling_is_not(qtbot, window, shown):
    shown.page.go(Lines(120, 120))
    assert shown.look().moved_by == "agent" and not shown.back.isVisible()
    shown.page.go(Lines(130, 130), 300)
    bar = shown.page.verticalScrollBar()
    qtbot.mousePress(bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 30))
    qtbot.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 30))
    assert not shown.page.gliding and shown.look().moved_by == "person"


def test_waiting_until_the_person_clicks_the_line(qtbot, window, shown):
    g = guide(window)
    later = g.ask("Click the line that counts", target="code:lines=100", until_pressed=True)
    click_number(qtbot, shown, 99)
    assert not later.done
    click_number(qtbot, shown, 100)
    assert result(later)[0] == {"pressed": "code:lines=100"}


# ---- callouts ----------------------------------------------------------------------------------
def box(window):
    return window.display.speaking_box.geometry()


def in_window(window, shown, n):
    port = shown.page.viewport()
    rect = shown.page.said_rect(n)
    return QtCore.QRect(port.mapTo(window, rect.topLeft()), rect.size())


def test_a_callout_stands_beside_the_code_where_there_is_room(window, shown):
    guide(window).point("code:lines=100", "What this line does, in some words.")
    assert not box(window).intersects(shown.geometry())


@pytest.mark.parametrize("size", [(1200, 800), (700, 560)])
def test_without_room_beside_it_a_callout_keeps_off_the_lines(window, shown, size):
    window.resize(*size)
    shown.set_geometry_share(0, 0, 1.0, 1.0)  # the window is everything
    guide(window).point("code:lines=104", "What this line does. " * 8)
    for n in (100, 101, 104):  # the shaded ones and the one pointed at
        assert not box(window).intersects(in_window(window, shown, n)), n
    assert window.rect().contains(box(window))


def test_long_code_in_a_callout_is_wrapped_and_nothing_is_cut_off(window):
    said = (
        "Two things:\n- Line 44: `EXTENSION_ADD_PROPERTY_TYPE(Origin, (nullptr), "
        '"", (App::PropertyType)(App::Prop_Hidden), "Origin linked to the group")` declares it\n'
        "- `" + "x" * 150 + "`\n\n```\n" + "call(" + "argument, " * 20 + ")\n```"
    )
    display = window.display
    for scale in (1.0, 1.6):
        display.set_text_scale(scale)
        guide(window).point("", said)
        label = display.speaking_box.text
        doc = QtGui.QTextDocument()
        doc.setDefaultFont(label.font())
        doc.setHtml(label.text())
        doc.setDocumentMargin(0)
        doc.setTextWidth(label.width())
        assert doc.idealWidth() <= label.width() + 1  # no line is wider than its room
        assert doc.size().height() <= label.height() + 1
        assert "EXTENSION_ADD_PROPERTY_TYPE(Origin, (nullptr)" in text_of(label)
        assert "x" * 150 in text_of(label) and window.rect().contains(box(window))


# ---- back to the agent -------------------------------------------------------------------------
def test_what_they_clicked_selected_and_see(qtbot, shown):
    click_number(qtbot, shown, 103)
    look = shown.look()
    assert look.clicked == Lines(103, 103) and 103 in look.in_view and look.selected is None
    shown.page.setTextCursor(shown.page._word_cursor(Lines(104, 104, "value104")))
    assert shown.look().selected == Lines(104, 104, "value104")


def test_the_mouse_is_shared_only_while_the_switch_is_on(qtbot, window, shown):
    page = shown.page

    def rest_on(n):
        at = QtCore.QPointF(page.line_rect(n).center())
        kind = QtCore.QEvent.Type.MouseMove
        none = Qt.MouseButton.NoButton
        event = QtGui.QMouseEvent(
            kind, at, page.viewport().mapToGlobal(at), none, none, Qt.KeyboardModifier.NoModifier
        )
        QtWidgets.QApplication.sendEvent(page.viewport(), event)

    assert not shown.rest.isChecked() and shown.sign.isHidden()  # off at first
    rest_on(101)
    qtbot.wait(DWELL_MS + 100)
    assert shown.look().resting is None and not shown.look().shares
    shown.rest.click()
    assert shown.sign.isVisible() and "ON" in shown.sign.text()
    rest_on(102)
    assert shown.look().resting is None  # not yet: it may be passing
    qtbot.waitUntil(lambda: shown.look().resting == Lines(102, 102), timeout=3000)
    assert "line 102" in shown.sign.text()  # they see what is told
    rest_on(103)
    assert shown.look().resting is None
    QtWidgets.QApplication.sendEvent(page, QtCore.QEvent(QtCore.QEvent.Type.Leave))
    qtbot.wait(DWELL_MS + 100)
    assert shown.look().resting is None
    shown.rest.click()
    assert not shown.look().shares and shown.sign.isHidden()


# ---- marks and comments --------------------------------------------------------------------------
def test_a_mark_on_a_line_names_it_and_becomes_a_comment(qtbot, window, shown):
    page = shown.page
    page.go(Lines(103, 103))
    at = page.line_rect(103).center()
    QTest.mouseClick(
        window.windowHandle(),
        Qt.MouseButton.LeftButton,
        HELD,
        page.viewport().mapTo(window, at),
    )
    (mark,) = window.display.guide.marked()["marks"]
    assert mark["title"] == "line 103 of Demo::count" and mark["text"] == CODE[102]
    assert mark["place"] == "lines=103" and mark["inside"] == "1  Demo::count"
    assert "#1" in shown.from_mark.text()
    shown.from_mark.click()
    shown.words.setPlainText("Why 103?")
    qtbot.keyClick(shown.words, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    (placed,) = window.desk.placed()
    assert placed.comment.text == "Why 103?" and placed.found.place == Lines(103, 103)
    assert not len(window.display.guide.marks) and shown.from_mark.isHidden()
    assert "Why 103?" in page.toPlainText()


def test_comments_are_edited_answered_resolved_and_opened_again(window, shown):
    desk = window.desk
    c = desk.comment(0, Lines(100, 101), "Is it <b>so</b>?", ADA, "question")

    def press(action):
        shown._note(c.id, action)

    press("edit")
    assert shown.words.toPlainText() == "Is it <b>so</b>?" and shown.purpose.isHidden()
    shown.words.setPlainText("Is it?")
    shown.save.click()
    press("answer")
    shown.words.setPlainText("It is.")
    shown.save.click()
    assert desk.placed()[0].comment.replies[0].text == "It is."
    assert "Is it?" in shown.page.toPlainText() and shown.box.isHidden()
    press("resolved")
    assert "Is it?" not in shown.page.toPlainText() and "1 resolved" in shown.old.text()
    shown.old.click()
    assert "Open again" in shown.page.toPlainText()
    press("open")
    assert desk.placed()[0].comment.state == "open"


def test_a_click_in_the_code_pauses_the_guide_but_back_does_not(window, shown):
    g = guide(window)
    assert window.display._own(shown.back) and not window.display._own(shown.page.viewport())
    g.person_acted()
    assert g.state == PAUSED


def test_a_page_alone_never_follows_a_link_out_of_the_text(qtbot):
    page = CodePage()
    qtbot.addWidget(page)
    seen = []
    page.event_clicked.connect(seen.append)
    page.anchorClicked.emit(QtCore.QUrl("https://example.org/"))
    page.anchorClicked.emit(QtCore.QUrl("ev:line:12"))
    assert [e.id for e in seen] == ["12"] and not page.openLinks()


def test_the_first_size_shows_enough_code_where_the_window_allows_it(window):
    window.ev.beside = lambda: QtCore.QRect(0, 30, 520, 900)
    for size, zoom in (((1920, 1100), 1.0), ((2600, 1380), 1.4)):  # at the person's text size
        window.resize(*size)
        window.ev.restore(zoom=zoom)
        for w in window.ev.windows:
            w.set_zoom(zoom)
        window.desk.show(exhibit())
        w = window.ev.current()
        assert w.page.columns() - code_column(w.exhibit) >= 100
        row = w.page.line_rect(90).height()
        assert w.page.viewport().height() >= 30 * row
        assert window.rect().contains(w.geometry()) and w.x() > 520
        w.close_button.click()
    window.resize(700, 500)  # less where there is no room for it
    window.desk.show(exhibit())
    assert window.rect().contains(window.ev.current().geometry())
    assert not window.ev._by_person  # its size is not taken for the person's


def test_a_window_stands_beside_the_panel_until_the_person_places_it(window):
    panel = QtCore.QRect(0, 30, 420, 700)
    window.ev.beside = lambda: panel
    seen = []
    window.ev.shown.connect(seen.append)
    window.desk.show(exhibit())
    w = window.ev.current()
    assert seen[0].number == 1 and not w.geometry().intersects(panel)
    assert 600 < w.width() < 780  # wide enough for 100 characters, and no wider
    w.close_button.click()
    panel = QtCore.QRect(800, 30, 400, 700)  # now on the right
    window.desk.show(exhibit())
    assert not w.geometry().intersects(panel) and w.x() >= 0
    w.close_button.click()
    w.move_to(QtCore.QPoint(300, 40), moved=True)  # the person's place wins
    window.desk.show(exhibit())
    assert w.geometry().intersects(panel) and abs(w.x() - 300) < 3


def talk_panel(window):
    panel = window.display.talk_panel
    panel.show()
    panel.place()
    return panel


def buttons_of(window):
    return window.ev.stand()[1]


def test_the_talk_panel_steps_aside_for_the_code_and_comes_back(qtbot, window):
    panel = talk_panel(window)
    window.desk.show(exhibit())
    w = window.ev.current()
    window.resize(1500, 800)
    window.ev.put_away(w)
    panel.place()
    home = panel.pos()
    window.desk.show(exhibit())
    w.setGeometry(700, 60, 790, 730)
    assert panel.geometry().intersects(w.geometry())
    qtbot.waitUntil(lambda: not panel.geometry().intersects(w.geometry()))
    assert window.rect().contains(panel.geometry()) and len(buttons_of(window)) > 4
    window.ev.put_away(w)
    qtbot.waitUntil(lambda: panel.pos() == home)


def test_the_talk_panel_covers_the_code_rather_than_its_buttons(qtbot, window):
    panel = talk_panel(window)
    window.desk.show(exhibit())
    window.ev.current().setGeometry(5, 5, 1190, 790)
    qtbot.wait(250)
    assert not any(panel.geometry().intersects(b) for b in buttons_of(window))


def test_a_talk_panel_placed_by_hand_stays(qtbot, window):
    panel = talk_panel(window)
    placed = []
    panel.placed.connect(lambda *at: placed.append(at))
    spot = panel.names["speaking"].geometry().topLeft() - QtCore.QPoint(4, 4)
    QTest.mouseClick(panel, Qt.MouseButton.LeftButton, pos=spot)
    assert not placed and not panel.by_hand  # a click is no drag
    QTest.mousePress(panel, Qt.MouseButton.LeftButton, pos=spot)
    QTest.mouseMove(panel, spot - QtCore.QPoint(60, 40))
    QTest.mouseRelease(panel, Qt.MouseButton.LeftButton, pos=spot)
    assert len(placed) == 1 and panel.by_hand
    at = panel.pos()
    window.desk.show(exhibit())
    window.ev.current().setGeometry(300, 60, 890, 730)
    qtbot.wait(250)
    assert panel.pos() == at and panel.geometry().intersects(window.ev.current().geometry())


@pytest.mark.parametrize("lines", [1, 3, 6])
def test_a_callout_about_code_lies_over_code_before_another_panel(window, shown, lines):
    """UI 28: the panel beside the code has words; the callout is about a line of the code."""
    window.resize(900, 600)
    panel = FloatingCard("The panel", window, window)
    words = QtWidgets.QTextBrowser()
    words.setPlainText("words to be read\n" * 4)
    panel.set_content(words)
    panel.setGeometry(0, 0, 330, 600)
    panel.show()
    window.display.add_text(words)
    shown.set_geometry_share(0.37, 0, 0.63, 1.0)
    guide(window).point("code:lines=104", "Some words that fill a line of it. " * lines)
    at = box(window)
    assert not at.intersects(panel.geometry()) and window.rect().contains(at)
    assert not at.intersects(in_window(window, shown, 104))
