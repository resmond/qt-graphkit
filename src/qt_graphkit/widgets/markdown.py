"""An agent's or a script's Markdown as rich text for a label (no HTML is run, nothing is fetched):
used by the speaking box, the presenter's window and a review's page.
"""

from __future__ import annotations

from qt_graphkit._qt import QtGui

LONG_WORD = 14  # characters: a longer one may be broken, so that nothing is cut off
BREAK = "\u200b"  # takes no room; a line may break there


def markdown_html(text: str, font: QtGui.QFont) -> tuple[str, int]:
    """An agent's Markdown as rich text in ``font``, and how wide it is unwrapped. HTML in it is
    shown as written; a picture becomes its description and a link its words, so nothing is
    fetched or opened."""
    doc = QtGui.QTextDocument()
    doc.setDefaultFont(font)
    feature = QtGui.QTextDocument.MarkdownFeature
    doc.setMarkdown(text, feature.MarkdownDialectCommonMark | feature.MarkdownNoHTML)
    pieces = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            piece = it.fragment()
            form = piece.charFormat()
            if form.isImageFormat() or form.isAnchor():
                pieces.append((piece.position(), piece.length(), form))
            it += 1
        block = block.next()
    cursor = QtGui.QTextCursor(doc)
    for start, length, form in reversed(pieces):  # from the end: the places before stay
        cursor.setPosition(start)
        cursor.setPosition(start + length, QtGui.QTextCursor.MoveMode.KeepAnchor)
        if form.isImageFormat():
            said = form.property(QtGui.QTextFormat.Property.ImageAltText)
            cursor.insertText(str(said or "(a picture)"), QtGui.QTextCharFormat())
        else:
            plain = QtGui.QTextCharFormat(form)
            for prop in (
                QtGui.QTextFormat.Property.IsAnchor,
                QtGui.QTextFormat.Property.AnchorHref,
                QtGui.QTextFormat.Property.AnchorName,
                QtGui.QTextFormat.Property.TextUnderlineStyle,
                QtGui.QTextFormat.Property.FontUnderline,
                QtGui.QTextFormat.Property.ForegroundBrush,
            ):
                plain.clearProperty(prop)
            cursor.setCharFormat(plain)
    _breakable(doc)
    html = doc.toHtml()
    doc.setTextWidth(-1)
    return html, round(doc.idealWidth() - 2 * doc.documentMargin())


def _breakable(doc: QtGui.QTextDocument) -> None:
    """Let every line of ``doc`` be wrapped: a block of code too, and a word longer than
    ``LONG_WORD`` after its punctuation, or anywhere if it has none."""
    whole = QtGui.QTextBlockFormat()
    whole.setNonBreakableLines(False)
    block, breaks = doc.begin(), []
    while block.isValid():
        QtGui.QTextCursor(block).mergeBlockFormat(whole)
        text, run = block.text(), 0  # UTF-16 is near enough: a break is only an offer
        if text.isascii():  # in other text a position may not be a character's
            word = 0
            for i, c in enumerate(text):
                if c.isspace():
                    word = run = 0
                    continue
                word, run = word + 1, run + 1
                ahead = len(text[i + 1 :].split(None, 1)[0]) if text[i + 1 : i + 2].strip() else 0
                if (
                    word + ahead > LONG_WORD
                    and ahead
                    and ((run >= 4 and c in "_(),.:;/\\<>=-+&|") or run >= LONG_WORD)
                ):
                    breaks.append(block.position() + i + 1)
                    run = 0
        block = block.next()
    cursor = QtGui.QTextCursor(doc)
    for at in reversed(breaks):
        cursor.setPosition(at)
        cursor.insertText(BREAK)


__all__ = ["markdown_html"]
