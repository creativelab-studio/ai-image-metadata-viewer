from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    QTimer,
    Qt,
    pyqtProperty,
)
from PyQt6.QtGui import QColor, QCursor, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QMenu, QToolButton


def draw_toolbar_icon(painter: QPainter, kind: str, color: str | QColor, x: float, y: float, size: float = 18.0):
    """Draw a resolution-independent vector toolbar icon directly onto painter at native screen DPI."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(x, y)
    if abs(size - 18.0) > 1e-3:
        s = size / 18.0
        painter.scale(s, s)

    fg = color if isinstance(color, QColor) else QColor(color)
    pen = QPen(fg, 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "grid":
        painter.drawRoundedRect(QRectF(2.5, 2.5, 5.2, 5.2), 1.4, 1.4)
        painter.drawRoundedRect(QRectF(10.3, 2.5, 5.2, 5.2), 1.4, 1.4)
        painter.drawRoundedRect(QRectF(2.5, 10.3, 5.2, 5.2), 1.4, 1.4)
        painter.drawRoundedRect(QRectF(10.3, 10.3, 5.2, 5.2), 1.4, 1.4)
    elif kind == "slideshow_play":
        painter.drawRoundedRect(QRectF(2.2, 3.0, 13.6, 12.0), 2.5, 2.5)
        tri = QPolygonF([QPointF(7.4, 6.4), QPointF(12.2, 9.0), QPointF(7.4, 11.6)])
        painter.setBrush(fg)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(tri)
    elif kind == "slideshow_pause":
        painter.drawRoundedRect(QRectF(2.2, 3.0, 13.6, 12.0), 2.5, 2.5)
        painter.drawLine(QPointF(7.4, 6.4), QPointF(7.4, 11.6))
        painter.drawLine(QPointF(10.6, 6.4), QPointF(10.6, 11.6))
    elif kind == "delete":
        painter.drawLine(QPointF(3.2, 5.0), QPointF(14.8, 5.0))
        painter.drawLine(QPointF(6.8, 5.0), QPointF(6.8, 3.3))
        painter.drawLine(QPointF(6.8, 3.3), QPointF(11.2, 3.3))
        painter.drawLine(QPointF(11.2, 3.3), QPointF(11.2, 5.0))
        painter.drawRoundedRect(QRectF(4.6, 5.0, 8.8, 10.4), 1.6, 1.6)
        painter.drawLine(QPointF(7.5, 7.8), QPointF(7.5, 12.6))
        painter.drawLine(QPointF(10.5, 7.8), QPointF(10.5, 12.6))
    elif kind == "language":
        painter.drawEllipse(QRectF(2.4, 2.4, 13.2, 13.2))
        painter.drawEllipse(QRectF(6.1, 2.4, 5.8, 13.2))
        painter.drawLine(QPointF(2.8, 9.0), QPointF(15.2, 9.0))
        painter.drawLine(QPointF(4.0, 5.6), QPointF(14.0, 5.6))
        painter.drawLine(QPointF(4.0, 12.4), QPointF(14.0, 12.4))
    elif kind == "theme_sun":
        painter.drawEllipse(QRectF(6.0, 6.0, 6.0, 6.0))
        painter.drawLine(QPointF(9.0, 2.2), QPointF(9.0, 3.9))
        painter.drawLine(QPointF(9.0, 14.1), QPointF(9.0, 15.8))
        painter.drawLine(QPointF(2.2, 9.0), QPointF(3.9, 9.0))
        painter.drawLine(QPointF(14.1, 9.0), QPointF(15.8, 9.0))
        painter.drawLine(QPointF(4.2, 4.2), QPointF(5.4, 5.4))
        painter.drawLine(QPointF(12.6, 12.6), QPointF(13.8, 13.8))
        painter.drawLine(QPointF(13.8, 4.2), QPointF(12.6, 5.4))
        painter.drawLine(QPointF(5.4, 12.6), QPointF(4.2, 13.8))
    elif kind == "theme_moon":
        painter.drawArc(QRectF(3.2, 3.0, 11.8, 11.8), 65 * 16, 235 * 16)
        painter.drawArc(QRectF(6.8, 3.2, 9.2, 9.2), 115 * 16, -155 * 16)
    elif kind == "clear":
        painter.drawLine(QPointF(3.0, 5.0), QPointF(14.8, 5.0))
        painter.drawLine(QPointF(3.0, 9.0), QPointF(10.5, 9.0))
        painter.drawLine(QPointF(3.0, 13.0), QPointF(8.5, 13.0))
        painter.drawLine(QPointF(11.6, 10.2), QPointF(15.2, 13.8))
        painter.drawLine(QPointF(15.2, 10.2), QPointF(11.6, 13.8))
    elif kind == "chevron_down":
        painter.drawLine(QPointF(5.5, 7.2), QPointF(9.0, 10.8))
        painter.drawLine(QPointF(9.0, 10.8), QPointF(12.5, 7.2))
    elif kind == "filter":
        # Clean funnel icon
        painter.drawLine(QPointF(2.8, 4.0), QPointF(15.2, 4.0))
        painter.drawLine(QPointF(2.8, 4.0), QPointF(7.6, 9.5))
        painter.drawLine(QPointF(15.2, 4.0), QPointF(10.4, 9.5))
        painter.drawLine(QPointF(7.6, 9.5), QPointF(7.6, 14.6))
        painter.drawLine(QPointF(10.4, 9.5), QPointF(10.4, 13.0))
        painter.drawLine(QPointF(7.6, 14.6), QPointF(10.4, 13.0))
    elif kind == "sort":
        # Clean vertical up/down sort arrows
        painter.drawLine(QPointF(6.2, 14.2), QPointF(6.2, 3.8))
        painter.drawLine(QPointF(3.8, 6.2), QPointF(6.2, 3.8))
        painter.drawLine(QPointF(8.6, 6.2), QPointF(6.2, 3.8))
        painter.drawLine(QPointF(11.8, 3.8), QPointF(11.8, 14.2))
        painter.drawLine(QPointF(9.4, 11.8), QPointF(11.8, 14.2))
        painter.drawLine(QPointF(14.2, 11.8), QPointF(11.8, 14.2))
    elif kind == "refresh":
        # Clean circular refresh arrow
        painter.drawArc(QRectF(3.2, 3.2, 11.6, 11.6), 40 * 16, 295 * 16)
        painter.drawLine(QPointF(13.6, 3.4), QPointF(14.6, 6.8))
        painter.drawLine(QPointF(11.2, 6.6), QPointF(14.6, 6.8))
    elif kind == "settings":
        # Precision 6-spoke gear icon
        import math
        painter.drawEllipse(QRectF(6.5, 6.5, 5.0, 5.0))
        painter.drawEllipse(QRectF(3.7, 3.7, 10.6, 10.6))
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            x1 = 9.0 + 5.3 * math.cos(rad)
            y1 = 9.0 + 5.3 * math.sin(rad)
            x2 = 9.0 + 6.9 * math.cos(rad)
            y2 = 9.0 + 6.9 * math.sin(rad)
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    painter.restore()


def create_toolbar_icon(kind: str, color: str, size: int = 18, dpr: float = 3.0) -> QIcon:
    """Render an exact-DPI QIcon for widgets that need QIcon (such as chevron buttons)."""
    scale = max(2.0, float(dpr or 2.0))
    px = QPixmap(int(round(size * scale)), int(round(size * scale)))
    px.fill(Qt.GlobalColor.transparent)
    px.setDevicePixelRatio(scale)

    painter = QPainter(px)
    draw_toolbar_icon(painter, kind, color, 0.0, 0.0, float(size))
    painter.end()
    return QIcon(px)


class HoverExpandButton(QAbstractButton):
    """Icon-only toolbar button that smoothly expands horizontally on hover to reveal its label."""

    def __init__(
        self,
        action,
        icon_kind: str,
        menu: QMenu | None = None,
        danger_hover: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._action = action
        self._icon_kind = icon_kind
        self._menu = menu
        self._danger_hover = danger_hover
        self._dark_mode = True
        self._theme = None
        self._hovered = False
        self._pressed = False
        self._menu_open = False
        self._expand_progress = 0.0
        self._target_progress = 0.0
        self._compact_width = 36
        self._expanded_width = 36
        self._icon_size = 18

        self.setFixedHeight(34)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._anim = QPropertyAnimation(self, b"expandProgress", self)
        self._anim.setDuration(175)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        if self._menu is not None:
            self._menu.aboutToShow.connect(self._on_menu_show)
            self._menu.aboutToHide.connect(self._on_menu_hide)

        self.clicked.connect(self._handle_clicked)
        self._action.changed.connect(self._sync_from_action)
        self._sync_from_action()

    def get_expand_progress(self) -> float:
        return self._expand_progress

    def set_expand_progress(self, value: float):
        clamped = max(0.0, min(1.0, float(value)))
        self._expand_progress = clamped
        current_w = int(round(self._compact_width + (self._expanded_width - self._compact_width) * clamped))
        if self.width() != current_w:
            self.setFixedWidth(current_w)
        self.update()

    expandProgress = pyqtProperty(float, fget=get_expand_progress, fset=set_expand_progress)

    def set_icon_kind(self, kind: str):
        if self._icon_kind != kind:
            self._icon_kind = kind
            self.update()

    def apply_theme(self, theme: dict, dark_mode: bool):
        self._theme = theme
        self._dark_mode = dark_mode
        self._recompute_widths()
        self.update()

    def _sync_from_action(self):
        text = self._action.text() or ""
        self.setText(text)
        self.setEnabled(self._action.isEnabled())
        self.setToolTip(self._action.toolTip() or text)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor
        )
        self._recompute_widths()
        if not self.isEnabled() and not self._menu_open:
            self._hovered = False
            self._animate_to(0.0)
        else:
            current_w = int(
                round(self._compact_width + (self._expanded_width - self._compact_width) * self._expand_progress)
            )
            self.setFixedWidth(current_w)
        self.update()

    def _recompute_widths(self):
        font = self.font()
        font.setPointSize(9)
        font.setWeight(500)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(self.text()) if self.text() else 0
        self._compact_width = 36
        if text_w > 0:
            self._expanded_width = max(self._compact_width, 10 + self._icon_size + 7 + text_w + 12)
        else:
            self._expanded_width = self._compact_width

    def _animate_to(self, target: float):
        target = max(0.0, min(1.0, float(target)))
        self._target_progress = target
        self._anim.stop()
        self._anim.setStartValue(self._expand_progress)
        self._anim.setEndValue(target)
        self._anim.start()

    def _handle_clicked(self):
        if not self.isEnabled():
            return
        if self._menu is not None:
            pos = self.mapToGlobal(self.rect().bottomLeft())
            self._menu.popup(pos)
        else:
            self._action.trigger()

    def _cursor_inside(self) -> bool:
        return self.rect().contains(self.mapFromGlobal(QCursor.pos()))

    def sync_hover_from_cursor(self):
        if self._menu_open:
            return
        inside = self.isEnabled() and self._cursor_inside()
        target = 1.0 if inside else 0.0
        if inside != self._hovered or abs(self._target_progress - target) > 1e-3:
            self._hovered = inside
            self._animate_to(target)
            self.update()
        elif abs(self._expand_progress - target) > 1e-3 and self._anim.state() != QPropertyAnimation.State.Running:
            self._animate_to(target)

    def _on_menu_show(self):
        self._menu_open = True
        self._hovered = True
        self._animate_to(1.0)
        self.update()

    def _on_menu_hide(self):
        self._menu_open = False
        self.sync_hover_from_cursor()
        QTimer.singleShot(0, self.sync_hover_from_cursor)
        QTimer.singleShot(40, self.sync_hover_from_cursor)
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        if self.isEnabled():
            self._animate_to(1.0)
        self.update()
        super().enterEvent(event)

    def mouseMoveEvent(self, event):
        if self.isEnabled() and (not self._hovered or self._target_progress < 0.99):
            self._hovered = True
            self._animate_to(1.0)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._pressed = False
        if not self._menu_open:
            self._animate_to(0.0)
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        t = self._theme or {
            "text_main": "#edf0f4",
            "text_sub": "#9aa3af",
            "hover": "#262c33",
            "accent": "#7aa2c7",
            "border": "#323842",
        }

        enabled = self.isEnabled()
        active_hover = enabled and (self._hovered or self._menu_open)

        if active_hover:
            if self._danger_hover:
                bg = QColor(255, 77, 79, 34 if self._dark_mode else 26)
                border = QColor(255, 77, 79, 96 if self._dark_mode else 86)
            else:
                bg = QColor(t["hover"])
                border = QColor(t["border"])
                if self._pressed:
                    bg = bg.lighter(115) if self._dark_mode else bg.darker(106)
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 9.0, 9.0)

        if not enabled:
            fg_color = QColor(t["text_sub"])
            fg_color.setAlpha(105)
        elif active_hover and self._danger_hover:
            fg_color = QColor("#ff5c5f" if self._dark_mode else "#d9363e")
        else:
            fg_color = QColor(t["text_main"])

        icon_x = 9.0 + 1.0 * self._expand_progress
        icon_y = (self.height() - self._icon_size) / 2.0
        draw_toolbar_icon(painter, self._icon_kind, fg_color, icon_x, icon_y, float(self._icon_size))

        if self._expand_progress > 0.06 and self.text():
            text_opacity = max(0.0, min(1.0, (self._expand_progress - 0.12) / 0.88))
            painter.setOpacity(text_opacity)
            font = self.font()
            font.setPointSize(9)
            font.setWeight(500)
            painter.setFont(font)
            painter.setPen(fg_color)
            text_left = int(round(icon_x + self._icon_size + 7))
            text_rect = QRectF(text_left, 0, max(0, self.width() - text_left - 10), self.height())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

        painter.end()


class _SplitChevronPart(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor("#9aa3af")
        self.setFixedSize(18, 34)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_color(self, color: QColor):
        self._color = color
        self.update()

    def mouseMoveEvent(self, event):
        parent = self.parentWidget()
        if parent is not None and hasattr(parent, "ensure_hovered_from_child"):
            parent.ensure_hovered_from_child()
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        draw_toolbar_icon(painter, "chevron_down", self._color, 2.0, (self.height() - 14.0) / 2.0, 14.0)
        painter.end()


class HoverExpandSplitButton(QFrame):
    """Unified pill combining a hover-expanding action button with a compact dropdown mode button."""

    def __init__(self, action, icon_kind: str, menu: QMenu, tooltip: str = "", parent=None):
        super().__init__(parent)
        self._action = action
        self._menu = menu
        self._dark_mode = True
        self._theme = None
        self._hovered = False
        self._menu_open = False
        self._expand_progress = 0.0
        self._target_progress = 0.0

        self.setObjectName("hover_split_pill")
        self.setFixedHeight(34)
        self.setMouseTracking(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.main_btn = _SplitMainPart(action, icon_kind, self)
        layout.addWidget(self.main_btn)

        self.menu_btn = _SplitChevronPart(self)
        self.menu_btn.setObjectName("hover_split_chevron")
        self.menu_btn.clicked.connect(self._open_menu)
        if tooltip:
            self.menu_btn.setToolTip(tooltip)
        layout.addWidget(self.menu_btn)

        self._anim = QPropertyAnimation(self, b"expandProgress", self)
        self._anim.setDuration(175)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._menu.aboutToShow.connect(self._on_menu_show)
        self._menu.aboutToHide.connect(self._on_menu_hide)
        self._action.changed.connect(self._sync_from_action)
        self._sync_from_action()

    def get_expand_progress(self) -> float:
        return self._expand_progress

    def set_expand_progress(self, value: float):
        clamped = max(0.0, min(1.0, float(value)))
        self._expand_progress = clamped
        self.main_btn.set_progress(clamped)
        self.setFixedWidth(self.main_btn.width() + self.menu_btn.width())
        self.update()

    expandProgress = pyqtProperty(float, fget=get_expand_progress, fset=set_expand_progress)

    def set_icon_kind(self, kind: str):
        self.main_btn.set_icon_kind(kind)

    def set_menu_tooltip(self, tip: str):
        self.menu_btn.setToolTip(tip)

    def apply_theme(self, theme: dict, dark_mode: bool):
        self._theme = theme
        self._dark_mode = dark_mode
        self.main_btn.apply_theme(theme, dark_mode)
        self._update_chevron_icon()
        self.setFixedWidth(self.main_btn.width() + self.menu_btn.width())
        self.update()

    def _update_chevron_icon(self):
        t = self._theme or {"text_main": "#edf0f4", "text_sub": "#9aa3af"}
        if self._action.isEnabled():
            color = QColor(t["text_sub"] if not (self._hovered or self._menu_open) else t["text_main"])
        else:
            color = QColor(t["text_sub"])
            color.setAlpha(105)
        self.menu_btn.set_color(color)

    def _sync_from_action(self):
        enabled = self._action.isEnabled()
        self.setEnabled(enabled)
        self.main_btn.sync_from_action()
        self.menu_btn.setEnabled(enabled)
        self.menu_btn.setCursor(
            Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor
        )
        self._update_chevron_icon()
        if not enabled and not self._menu_open:
            self._hovered = False
            self._animate_to(0.0)
        else:
            self.main_btn.set_progress(self._expand_progress)
            self.setFixedWidth(self.main_btn.width() + self.menu_btn.width())
        self.update()

    def _animate_to(self, target: float):
        target = max(0.0, min(1.0, float(target)))
        self._target_progress = target
        self._anim.stop()
        self._anim.setStartValue(self._expand_progress)
        self._anim.setEndValue(target)
        self._anim.start()

    def _open_menu(self):
        if not self._action.isEnabled():
            return
        pos = self.mapToGlobal(self.rect().bottomLeft())
        self._menu.popup(pos)

    def _cursor_inside(self) -> bool:
        return self.rect().contains(self.mapFromGlobal(QCursor.pos()))

    def sync_hover_from_cursor(self):
        if self._menu_open:
            return
        inside = self._action.isEnabled() and self._cursor_inside()
        target = 1.0 if inside else 0.0
        if inside != self._hovered or abs(self._target_progress - target) > 1e-3:
            self._hovered = inside
            self._animate_to(target)
            self._update_chevron_icon()
            self.update()
        elif abs(self._expand_progress - target) > 1e-3 and self._anim.state() != QPropertyAnimation.State.Running:
            self._animate_to(target)
            self._update_chevron_icon()

    def ensure_hovered_from_child(self):
        if self._action.isEnabled() and (not self._hovered or self._target_progress < 0.99):
            self._hovered = True
            self._animate_to(1.0)
            self._update_chevron_icon()
            self.update()

    def _on_menu_show(self):
        self._menu_open = True
        self._hovered = True
        self._animate_to(1.0)
        self._update_chevron_icon()
        self.update()

    def _on_menu_hide(self):
        self._menu_open = False
        self.sync_hover_from_cursor()
        QTimer.singleShot(0, self.sync_hover_from_cursor)
        QTimer.singleShot(40, self.sync_hover_from_cursor)
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        if self._action.isEnabled():
            self._animate_to(1.0)
        self._update_chevron_icon()
        self.update()
        super().enterEvent(event)

    def mouseMoveEvent(self, event):
        self.ensure_hovered_from_child()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        if not self._menu_open:
            self._animate_to(0.0)
        self._update_chevron_icon()
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        if not self._action.isEnabled() or not (self._hovered or self._menu_open):
            return
        t = self._theme or {"hover": "#262c33", "border": "#323842"}
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(t["border"]), 1.0))
        painter.setBrush(QColor(t["hover"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 9.0, 9.0)

        div_x = float(self.main_btn.width())
        div_color = QColor(t["border"])
        div_color.setAlpha(150)
        painter.setPen(QPen(div_color, 1.0))
        painter.drawLine(QPointF(div_x, 8.0), QPointF(div_x, self.height() - 8.0))
        painter.end()


class _SplitMainPart(QAbstractButton):
    def __init__(self, action, icon_kind: str, parent=None):
        super().__init__(parent)
        self._action = action
        self._icon_kind = icon_kind
        self._theme = None
        self._dark_mode = True
        self._progress = 0.0
        self._icon_size = 18
        self._compact_width = 30
        self._expanded_width = 30
        self.setFixedHeight(34)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: self._action.trigger() if self._action.isEnabled() else None)
        self.sync_from_action()

    def mouseMoveEvent(self, event):
        parent = self.parentWidget()
        if parent is not None and hasattr(parent, "ensure_hovered_from_child"):
            parent.ensure_hovered_from_child()
        super().mouseMoveEvent(event)

    def set_icon_kind(self, kind: str):
        if self._icon_kind != kind:
            self._icon_kind = kind
            self.update()

    def apply_theme(self, theme: dict, dark_mode: bool):
        self._theme = theme
        self._dark_mode = dark_mode
        self._recompute_widths()
        self.set_progress(self._progress)
        self.update()

    def sync_from_action(self):
        text = self._action.text() or ""
        self.setText(text)
        self.setEnabled(self._action.isEnabled())
        self.setToolTip(text)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor
        )
        self._recompute_widths()
        self.set_progress(self._progress)
        self.update()

    def _recompute_widths(self):
        font = self.font()
        font.setPointSize(9)
        font.setWeight(500)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(self.text()) if self.text() else 0
        self._compact_width = 30
        self._expanded_width = max(self._compact_width, 10 + self._icon_size + 7 + text_w + 8) if text_w else 30

    def set_progress(self, value: float):
        self._progress = max(0.0, min(1.0, float(value)))
        w = int(round(self._compact_width + (self._expanded_width - self._compact_width) * self._progress))
        if self.width() != w:
            self.setFixedWidth(w)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = self._theme or {"text_main": "#edf0f4", "text_sub": "#9aa3af"}
        if self.isEnabled():
            fg = QColor(t["text_main"])
        else:
            fg = QColor(t["text_sub"])
            fg.setAlpha(105)

        icon_x = 8.0 + 2.0 * self._progress
        icon_y = (self.height() - self._icon_size) / 2.0
        draw_toolbar_icon(painter, self._icon_kind, fg, icon_x, icon_y, float(self._icon_size))

        if self._progress > 0.06 and self.text():
            text_opacity = max(0.0, min(1.0, (self._progress - 0.12) / 0.88))
            painter.setOpacity(text_opacity)
            font = self.font()
            font.setPointSize(9)
            font.setWeight(500)
            painter.setFont(font)
            painter.setPen(fg)
            text_left = int(round(icon_x + self._icon_size + 7))
            text_rect = QRectF(text_left, 0, max(0, self.width() - text_left - 6), self.height())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

        painter.end()
