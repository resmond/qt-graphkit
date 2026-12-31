"""What a live review needs of the guide: how a target looks, and what stands in its way."""

import pytest
from graphkit_core.guide import CLOSED, GREYED, HIDDEN, GuideError
from test_guide import window  # noqa: F401 - the fixture

from qt_graphkit._qt import QtGui
from qt_graphkit.widgets.guide import LEAST_SEEN, Found, seen_apart


def picture(dots=0, colour="white", width=100):
    image = QtGui.QImage(width, 50, QtGui.QImage.Format.Format_ARGB32)
    image.fill(QtGui.QColor("black"))
    for i in range(dots):
        image.setPixelColor(i % width, i // width, QtGui.QColor(colour))
    return image


def test_what_a_person_sees_as_a_change():
    assert not seen_apart(picture(), picture())
    for width in (97, 98, 99):  # rows with unused bytes at their end are the same too
        assert not any(seen_apart(picture(width=width), picture(width=width)) for _ in range(5))
    assert not seen_apart(picture(), picture(LEAST_SEEN - 1))  # a speck
    assert seen_apart(picture(), picture(LEAST_SEEN))
    assert seen_apart(picture(LEAST_SEEN), picture())
    assert not seen_apart(picture(), picture(500, "#050505"))  # too faint
    assert seen_apart(picture(), QtGui.QImage(10, 10, QtGui.QImage.Format.Format_ARGB32))


def test_the_guides_own_parts_are_no_change(window):  # noqa: F811
    d = window.guide_display
    before = d.look("rows")
    d.move_to("rows", lambda: None)
    d.callout("Here", "rows", ("Next",), False, None)
    assert d.speaking_box.isVisible() and d.light.isVisible()
    assert not d.differ(before, d.look("rows"))
    window.rows.setCurrentRow(1)
    assert d.differ(before, d.look("rows"))
    window.rows.hide()
    assert d.look("rows") is None
    assert d.differ(before, None) and not d.differ(None, None)


def test_what_stands_in_the_way_and_how_it_is_put_right(window):  # noqa: F811
    d, now = window.guide_display, {}
    mended = []
    d.add_found("row", now.get, lambda: list(now))
    now["save"] = Found("Save", window.accept)
    t = d.target("row:save")
    assert (t.visible, t.safe, t.stands_so) == (True, False, "")
    d.press("row:save")  # by the hand, as a stand-in for the person does
    assert window.saved == [1]
    d.guide.start("Show")
    d.choose("Start")
    with pytest.raises(GuideError, match="only the person"):
        d.guide.press("row:save")
    for stands in (HIDDEN, CLOSED):
        put = ("Show it again", lambda s=stands: mended.append(s))
        now["save"] = Found("Save", window.accept, stands=stands, mend=put)
        t = d.target("row:save")
        assert (t.visible, t.stands_so, t.mend) == (False, stands, "Show it again")
        d.mend("row:save")
    assert mended == [HIDDEN, CLOSED]
    window.accept.setEnabled(False)
    now["save"] = Found("Save", window.accept)
    assert d.target("row:save").stands_so == GREYED
    d.mend("row:save")  # nothing to do is no error


def test_what_is_no_button_can_be_the_persons_to_press(window):  # noqa: F811
    d, heard = window.guide_display, []
    label = window.rows
    hand = (lambda: label.setCurrentRow(3), label.currentRowChanged)
    d.add_found("bar", {"view": Found("View", label, hand=hand)}.get, lambda: ["view"])
    stop = d.watch("bar:view", lambda: heard.append(1))
    assert not d.target("bar:view").safe
    d.press("bar:view")
    assert heard == [1]
    stop()
    label.setCurrentRow(5)
    assert heard == [1]


def test_a_button_that_goes_while_it_is_waited_for_breaks_nothing(window, qtbot):  # noqa: F811
    d = window.guide_display
    stop = d.watch("accept", lambda: None)
    window.accept.setParent(None)
    window.accept.deleteLater()
    qtbot.waitUntil(lambda: not is_there(window.accept))
    stop()


def is_there(widget):
    try:
        widget.objectName()
    except RuntimeError:
        return False
    return True


def test_the_host_hears_where_the_guide_is(window):  # noqa: F811
    d, told = window.guide_display, []
    d.presents.append(told.append)
    d.move_to("show", lambda: None)
    d.callout("Done", None, (), False, None)
    assert told == ["show", None]
