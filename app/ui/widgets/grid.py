import html
import os
import re

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QTextDocument
from PyQt6.QtWidgets import QListWidget, QStyledItemDelegate, QStyle, QStyleOptionViewItem


def _highlight_html(text: str, query: str):
    text = text or ""
    query = (query or "").strip()
    if not query:
        return html.escape(text)
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    parts = []
    last = 0
    for match in pattern.finditer(text):
        parts.append(html.escape(text[last:match.start()]))
        parts.append(
            "<span style='background-color:#f2d36b; color:#111827; border-radius:3px;'>"
            f"{html.escape(match.group(0))}</span>"
        )
        last = match.end()
    parts.append(html.escape(text[last:]))
    return "".join(parts)


class HighlightGridDelegate(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.highlight_query = ""

    def set_highlight_query(self, query: str):
        self.highlight_query = (query or "").strip()

    def paint(self, painter, option, index):
        if not self.highlight_query:
            super().paint(painter, option, index)
            return

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        path = index.data(Qt.ItemDataRole.UserRole)
        full_name = os.path.basename(path) if path else ""
        text = full_name if full_name and self.highlight_query.lower() in full_name.lower() else opt.text
        opt.text = ""
        style = opt.widget.style() if opt.widget else None
        if style is None:
            super().paint(painter, option, index)
            return

        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        text_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget)
        if not text_rect.isValid() or text_rect.height() <= 0:
            return

        doc = QTextDocument()
        doc.setDefaultFont(opt.font)
        text_color = opt.palette.color(opt.palette.ColorRole.Text).name()
        doc.setHtml(
            f"<div style='text-align:center; white-space:normal; color:{text_color};'>"
            f"{_highlight_html(text, self.highlight_query)}"
            "</div>"
        )
        doc.setTextWidth(max(1, text_rect.width()))

        painter.save()
        painter.setClipRect(text_rect)
        painter.translate(text_rect.topLeft())
        doc.drawContents(painter)
        painter.restore()


class GridListWidget(QListWidget):
    """Grid view list with a custom wheel step of two rows per scroll."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._highlight_delegate = HighlightGridDelegate(self)
        self.setItemDelegate(self._highlight_delegate)

    def set_highlight_query(self, query: str):
        self._highlight_delegate.set_highlight_query(query)
        self.viewport().update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            return

        row_height = max(1, self.gridSize().height())
        steps = delta / 120.0
        pixels = int(-steps * 2 * row_height)

        bar = self.verticalScrollBar()
        bar.setValue(bar.value() + pixels)
        event.accept()

    def mousePressEvent(self, event):
        bar = self.verticalScrollBar()
        previous_value = bar.value()
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            bar.setValue(previous_value)
            QTimer.singleShot(0, lambda value=previous_value: bar.setValue(value))
