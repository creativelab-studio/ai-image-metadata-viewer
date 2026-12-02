from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFontMetrics, QGuiApplication, QIcon, QPainter, QPixmap


def create_glyph_icon(glyph: str, color: str, size: int = 18) -> QIcon:
    if QGuiApplication.instance() is None:
        return QIcon()

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    font = painter.font()
    font.setFamily("Segoe UI Symbol")
    font.setBold(True)
    font.setPixelSize(max(1, int(size * 1.55)))
    painter.setFont(font)

    metrics = QFontMetrics(font)
    rect = metrics.tightBoundingRect(glyph)
    if rect.isNull():
        rect = metrics.boundingRect(glyph)

    target = size * 0.88
    if rect.width() > 0 and rect.height() > 0:
        scale = min(target / rect.width(), target / rect.height())
        font.setPixelSize(max(1, int(font.pixelSize() * scale)))
        painter.setFont(font)
        metrics = QFontMetrics(font)
        rect = metrics.tightBoundingRect(glyph)
        if rect.isNull():
            rect = metrics.boundingRect(glyph)

    painter.setPen(QColor(color))
    x = (size - rect.width()) / 2 - rect.left()
    y = (size + rect.height()) / 2 - rect.bottom()
    if glyph == "↻":
        y += size * 0.01
    painter.drawText(int(x), int(y), glyph)
    painter.end()
    return QIcon(pixmap)

def create_emoji_icon(emoji_char, size=64, color: str | None = None):
    """Generate an emoji toolbar icon; matches the stable main.py behavior."""
    if QGuiApplication.instance() is None:
        return QIcon()

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    font = painter.font()
    font.setFamily("Segoe UI Emoji")
    font.setPixelSize(int(size * 0.6))
    painter.setFont(font)
    if color:
        painter.setPen(QColor(color))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, emoji_char)
    painter.end()
    return QIcon(pixmap)
