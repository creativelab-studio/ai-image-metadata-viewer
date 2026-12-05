import os

from PyQt6.QtCore import QPointF, QPropertyAnimation, QRectF, QSize, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QToolButton,
    QWidget,
)


# --- Image scroll area with custom wheel behavior for zooming the current image ---
class ImageScrollArea(QScrollArea):
    def __init__(self, owner=None, parent=None):
        super().__init__(parent)
        self.owner = owner
        self._dragging = False
        self._last_pos = None

    def eventFilter(self, watched, event):
        if watched is self.widget() or watched is self.viewport():
            if self.owner and event.type() in (
                event.Type.Enter,
                event.Type.MouseMove,
                event.Type.MouseButtonPress,
                event.Type.MouseButtonRelease,
                event.Type.Wheel,
            ):
                self.owner.show_detail_nav_buttons()
            if watched is self.viewport() and event.type() == event.Type.MouseMove:
                return False
            if event.type() == event.Type.MouseButtonPress:
                self.mousePressEvent(event)
                return event.isAccepted()
            if event.type() == event.Type.MouseMove:
                self.mouseMoveEvent(event)
                return event.isAccepted()
            if event.type() == event.Type.MouseButtonRelease:
                self.mouseReleaseEvent(event)
                return event.isAccepted()
            if event.type() == event.Type.MouseButtonDblClick:
                self.mouseDoubleClickEvent(event)
                return event.isAccepted()
        return super().eventFilter(watched, event)

    def wheelEvent(self, event):
        if self.owner and self.owner.stacked_widget.currentIndex() == 1:
            self.owner.show_detail_nav_buttons()
        if self.owner and self.owner.stacked_widget.currentIndex() == 1 and self.owner.has_zoomable_image():
            self.owner.handle_image_wheel(event)
            return
        super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.owner and self.owner.stacked_widget.currentIndex() == 1 and self.owner.has_zoomable_image():
            self.owner.reset_zoom_to_fit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if self.owner and self.owner.stacked_widget.currentIndex() == 1:
            self.owner.show_detail_nav_buttons()
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.owner
            and self.owner.stacked_widget.currentIndex() == 1
            and self.owner.is_pan_available()
        ):
            self._dragging = True
            self._last_pos = event.globalPosition().toPoint()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            if self.widget() is not None:
                self.widget().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.owner and self.owner.stacked_widget.currentIndex() == 1:
            self.owner.show_detail_nav_buttons()
        if self._dragging and self._last_pos is not None and self.owner:
            pos = event.globalPosition().toPoint()
            delta = pos - self._last_pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self._last_pos = pos
            self.owner.update_zoom_overview()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self._last_pos = None
            if self.owner:
                self.owner.sync_zoom_cursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class FloatingCircleButton(QPushButton):
    """HiDPI-crisp antialiased circular floating button without QGraphicsOpacityEffect artifacts."""

    def __init__(self, kind: str, diameter: int = 44, parent=None):
        super().__init__(parent)
        self._kind = kind
        self._dark_mode = True
        self._active = False
        self._hovered = False
        self._pressed = False
        self._opacity = 1.0

        self.setFixedSize(diameter, diameter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent; border: none;")

        self._opacity_anim = QPropertyAnimation(self, b"buttonOpacity", self)
        self._opacity_anim.setDuration(160)

    def get_button_opacity(self) -> float:
        return self._opacity

    def set_button_opacity(self, value: float):
        clamped = max(0.0, min(1.0, float(value)))
        if abs(clamped - self._opacity) > 1e-4:
            self._opacity = clamped
            self.update()

    buttonOpacity = pyqtProperty(float, fget=get_button_opacity, fset=set_button_opacity)

    def set_opacity_immediate(self, value: float):
        self._opacity_anim.stop()
        self.set_button_opacity(value)

    def animate_opacity(self, target: float, hide_when_zero: bool = False):
        self._opacity_anim.stop()
        try:
            self._opacity_anim.finished.disconnect()
        except TypeError:
            pass
        self._opacity_anim.setStartValue(self._opacity)
        self._opacity_anim.setEndValue(max(0.0, min(1.0, float(target))))
        if hide_when_zero:
            self._opacity_anim.finished.connect(
                lambda: self.hide() if self._opacity <= 0.01 else None
            )
        self._opacity_anim.start()

    def set_theme(self, dark_mode: bool, active: bool | None = None):
        self._dark_mode = bool(dark_mode)
        if active is not None:
            self._active = bool(active)
        self.update()

    def set_active(self, active: bool):
        self._active = bool(active)
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        if self._opacity <= 0.005:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setOpacity(self._opacity)

        if self._dark_mode:
            if self._active:
                bg = QColor(44, 93, 138, 232 if self._hovered else 208)
                if self._pressed:
                    bg = QColor(36, 78, 118, 245)
                border = QColor(122, 162, 199, 170)
                fg = QColor(255, 255, 255)
            else:
                bg = QColor(38, 44, 52, 224 if self._hovered else 172)
                if self._pressed:
                    bg = QColor(50, 58, 68, 240)
                border = QColor(255, 255, 255, 62 if self._hovered else 36)
                fg = QColor(242, 245, 250)
        else:
            if self._active:
                bg = QColor(44, 93, 138, 236 if self._hovered else 214)
                if self._pressed:
                    bg = QColor(34, 74, 110, 248)
                border = QColor(44, 93, 138, 175)
                fg = QColor(255, 255, 255)
            else:
                bg = QColor(252, 249, 244, 240 if self._hovered else 208)
                if self._pressed:
                    bg = QColor(232, 225, 214, 248)
                border = QColor(31, 36, 48, 56 if self._hovered else 34)
                fg = QColor(31, 36, 48)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawEllipse(rect)

        cx = rect.center().x()
        cy = rect.center().y()

        if self._kind == "prev":
            pen = QPen(fg, 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx + 3.0, cy - 7.5), QPointF(cx - 4.0, cy))
            painter.drawLine(QPointF(cx - 4.0, cy), QPointF(cx + 3.0, cy + 7.5))
        elif self._kind == "next":
            pen = QPen(fg, 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 3.0, cy - 7.5), QPointF(cx + 4.0, cy))
            painter.drawLine(QPointF(cx + 4.0, cy), QPointF(cx - 3.0, cy + 7.5))
        elif self._kind == "close":
            pen = QPen(fg, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 5.2, cy - 5.2), QPointF(cx + 5.2, cy + 5.2))
            painter.drawLine(QPointF(cx + 5.2, cy - 5.2), QPointF(cx - 5.2, cy + 5.2))
        elif self._kind == "metadata":
            if self._active:
                # Crisp collapse chevron (close drawer to right)
                pen = QPen(fg, 2.0)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.drawLine(QPointF(cx - 2.5, cy - 5.5), QPointF(cx + 3.0, cy))
                painter.drawLine(QPointF(cx + 3.0, cy), QPointF(cx - 2.5, cy + 5.5))
            else:
                # Minimalist, iconic 'i' info glyph (inspired by Windows 11 Photos)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fg)
                painter.drawEllipse(QPointF(cx, cy - 5.6), 1.45, 1.45)

                pen = QPen(fg, 2.0)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(cx, cy - 1.2), QPointF(cx, cy + 6.4))

        painter.end()


def _format_file_size(num_bytes: int | None) -> str:
    if num_bytes is None or num_bytes < 0:
        return ""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 * 1024 * 1024:
        val = num_bytes / (1024 * 1024)
        return f"{val:.1f} MB" if val < 10 else f"{val:.0f} MB"
    return f"{num_bytes / (1024 * 1024 * 1024):.2f} GB"


def _make_status_icon(kind: str, color: str, size: int = 16, dpr: float = 2.0) -> QIcon:
    scale = max(2.0, float(dpr or 2.0))
    px = QPixmap(int(round(size * scale)), int(round(size * scale)))
    px.fill(Qt.GlobalColor.transparent)
    px.setDevicePixelRatio(scale)

    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color), 1.35)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if kind == "resolution":
        painter.drawRoundedRect(QRectF(2.2, 3.0, 11.6, 10.0), 2.0, 2.0)
        painter.drawLine(QPointF(4.6, 5.4), QPointF(6.8, 5.4))
        painter.drawLine(QPointF(4.6, 5.4), QPointF(4.6, 7.6))
        painter.drawLine(QPointF(11.4, 10.6), QPointF(9.2, 10.6))
        painter.drawLine(QPointF(11.4, 10.6), QPointF(11.4, 8.4))
    elif kind == "filesize":
        painter.drawRoundedRect(QRectF(3.0, 2.2, 10.0, 11.6), 1.8, 1.8)
        painter.drawLine(QPointF(5.4, 6.0), QPointF(10.6, 6.0))
        painter.drawLine(QPointF(5.4, 9.0), QPointF(10.6, 9.0))
    elif kind == "fit":
        painter.drawLine(QPointF(2.8, 6.0), QPointF(2.8, 2.8))
        painter.drawLine(QPointF(2.8, 2.8), QPointF(6.0, 2.8))
        painter.drawLine(QPointF(13.2, 6.0), QPointF(13.2, 2.8))
        painter.drawLine(QPointF(13.2, 2.8), QPointF(10.0, 2.8))
        painter.drawLine(QPointF(2.8, 10.0), QPointF(2.8, 13.2))
        painter.drawLine(QPointF(2.8, 13.2), QPointF(6.0, 13.2))
        painter.drawLine(QPointF(13.2, 10.0), QPointF(13.2, 13.2))
        painter.drawLine(QPointF(13.2, 13.2), QPointF(10.0, 13.2))
    elif kind == "zoom_out":
        painter.drawEllipse(QRectF(2.6, 2.6, 8.6, 8.6))
        painter.drawLine(QPointF(9.8, 9.8), QPointF(13.4, 13.4))
        painter.drawLine(QPointF(4.8, 6.9), QPointF(9.0, 6.9))
    elif kind == "zoom_in":
        painter.drawEllipse(QRectF(2.6, 2.6, 8.6, 8.6))
        painter.drawLine(QPointF(9.8, 9.8), QPointF(13.4, 13.4))
        painter.drawLine(QPointF(4.8, 6.9), QPointF(9.0, 6.9))
        painter.drawLine(QPointF(6.9, 4.8), QPointF(6.9, 9.0))
    elif kind == "rotate_left":
        painter.drawArc(QRectF(3.2, 3.2, 9.6, 9.6), 140 * 16, -265 * 16)
        painter.drawLine(QPointF(4.2, 5.1), QPointF(3.8, 2.6))
        painter.drawLine(QPointF(4.2, 5.1), QPointF(6.7, 5.3))
    elif kind == "rotate_right":
        painter.drawArc(QRectF(3.2, 3.2, 9.6, 9.6), 40 * 16, 265 * 16)
        painter.drawLine(QPointF(11.8, 5.1), QPointF(12.2, 2.6))
        painter.drawLine(QPointF(11.8, 5.1), QPointF(9.3, 5.3))

    painter.end()
    return QIcon(px)


class DetailStatusBar(QFrame):
    """Windows-Photos-inspired compact bottom bar for file format, resolution, size, and zoom controls."""

    zoom_changed = pyqtSignal(float)
    zoom_step_requested = pyqtSignal(int)
    zoom_fit_requested = pyqtSignal()
    rotate_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("detail_status_bar")
        self.setFixedHeight(38)
        self._syncing_slider = False
        self._dark_mode = True
        self._theme = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(14)

        # Left group: Format | Resolution | File size
        self.format_label = QLabel("", self)
        self.format_label.setObjectName("detail_status_format")
        layout.addWidget(self.format_label)

        self.res_icon = QLabel(self)
        self.res_icon.setFixedSize(16, 16)
        self.res_label = QLabel("", self)
        self.res_label.setObjectName("detail_status_text")
        res_box = QHBoxLayout()
        res_box.setContentsMargins(0, 0, 0, 0)
        res_box.setSpacing(6)
        res_box.addWidget(self.res_icon)
        res_box.addWidget(self.res_label)
        self.res_widget = QWidget(self)
        self.res_widget.setLayout(res_box)
        layout.addWidget(self.res_widget)

        self.size_icon = QLabel(self)
        self.size_icon.setFixedSize(16, 16)
        self.size_label = QLabel("", self)
        self.size_label.setObjectName("detail_status_text")
        size_box = QHBoxLayout()
        size_box.setContentsMargins(0, 0, 0, 0)
        size_box.setSpacing(6)
        size_box.addWidget(self.size_icon)
        size_box.addWidget(self.size_label)
        self.size_widget = QWidget(self)
        self.size_widget.setLayout(size_box)
        layout.addWidget(self.size_widget)

        layout.addStretch(1)

        # Right group: Rotate L/R | Divider | Fit button | Zoom % | Zoom- | Slider | Zoom+
        self.btn_rotate_left = QToolButton(self)
        self.btn_rotate_left.setObjectName("detail_status_btn")
        self.btn_rotate_left.setFixedSize(26, 26)
        self.btn_rotate_left.setIconSize(QSize(15, 15))
        self.btn_rotate_left.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_rotate_left.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_rotate_left.clicked.connect(lambda: self.rotate_requested.emit(-90))
        layout.addWidget(self.btn_rotate_left)

        self.btn_rotate_right = QToolButton(self)
        self.btn_rotate_right.setObjectName("detail_status_btn")
        self.btn_rotate_right.setFixedSize(26, 26)
        self.btn_rotate_right.setIconSize(QSize(15, 15))
        self.btn_rotate_right.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_rotate_right.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_rotate_right.clicked.connect(lambda: self.rotate_requested.emit(90))
        layout.addWidget(self.btn_rotate_right)

        self.rotate_sep = QFrame(self)
        self.rotate_sep.setObjectName("detail_status_sep")
        self.rotate_sep.setFixedSize(1, 14)
        layout.addWidget(self.rotate_sep)

        self.btn_fit = QToolButton(self)
        self.btn_fit.setObjectName("detail_status_btn")
        self.btn_fit.setFixedSize(28, 26)
        self.btn_fit.setIconSize(QSize(15, 15))
        self.btn_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_fit.clicked.connect(self.zoom_fit_requested.emit)
        layout.addWidget(self.btn_fit)

        self.zoom_label = QPushButton("100%", self)
        self.zoom_label.setObjectName("detail_status_zoom_btn")
        self.zoom_label.setFixedHeight(26)
        self.zoom_label.setMinimumWidth(52)
        self.zoom_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.zoom_label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom_label.clicked.connect(self.zoom_fit_requested.emit)
        layout.addWidget(self.zoom_label)

        self.btn_zoom_out = QToolButton(self)
        self.btn_zoom_out.setObjectName("detail_status_btn")
        self.btn_zoom_out.setFixedSize(26, 26)
        self.btn_zoom_out.setIconSize(QSize(15, 15))
        self.btn_zoom_out.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_out.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_zoom_out.clicked.connect(lambda: self.zoom_step_requested.emit(-1))
        layout.addWidget(self.btn_zoom_out)

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.zoom_slider.setObjectName("detail_zoom_slider")
        self.zoom_slider.setRange(100, 800)
        self.zoom_slider.setSingleStep(10)
        self.zoom_slider.setPageStep(25)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(120)
        self.zoom_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom_slider.valueChanged.connect(self._on_slider_changed)
        layout.addWidget(self.zoom_slider)

        self.btn_zoom_in = QToolButton(self)
        self.btn_zoom_in.setObjectName("detail_status_btn")
        self.btn_zoom_in.setFixedSize(26, 26)
        self.btn_zoom_in.setIconSize(QSize(15, 15))
        self.btn_zoom_in.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_in.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_zoom_in.clicked.connect(lambda: self.zoom_step_requested.emit(1))
        layout.addWidget(self.btn_zoom_in)

    def _on_slider_changed(self, value: int):
        if self._syncing_slider:
            return
        self.zoom_label.setText(f"{value}%")
        self.zoom_changed.emit(value / 100.0)

    def set_file_info(self, path: str | None, width: int | None = None, height: int | None = None):
        if not path:
            self.format_label.hide()
            self.res_widget.hide()
            self.size_widget.hide()
            return

        ext = os.path.splitext(path)[1].lstrip(".").upper()
        if ext == "JPEG":
            ext = "JPG"
        self.format_label.setText(ext)
        self.format_label.setVisible(bool(ext))

        if width and height:
            self.res_label.setText(f"{width} × {height}")
            self.res_widget.show()
        else:
            self.res_widget.hide()

        try:
            size_text = _format_file_size(os.path.getsize(path))
        except OSError:
            size_text = ""
        self.size_label.setText(size_text)
        self.size_widget.setVisible(bool(size_text))

    def set_zoom_state(self, zoom_factor: float, enabled: bool = True):
        pct = max(100, min(800, int(round(zoom_factor * 100))))
        self._syncing_slider = True
        try:
            self.zoom_slider.setValue(pct)
            self.zoom_label.setText(f"{pct}%")
            self.zoom_slider.setEnabled(enabled)
            self.btn_rotate_left.setEnabled(enabled)
            self.btn_rotate_right.setEnabled(enabled)
            self.btn_fit.setEnabled(enabled)
            self.zoom_label.setEnabled(enabled)
            self.btn_zoom_out.setEnabled(enabled and pct > 100)
            self.btn_zoom_in.setEnabled(enabled and pct < 800)
        finally:
            self._syncing_slider = False

    def set_tooltips(
        self,
        fit_tip: str,
        zoom_out_tip: str,
        zoom_in_tip: str,
        rotate_left_tip: str = "",
        rotate_right_tip: str = "",
    ):
        self.btn_fit.setToolTip(fit_tip)
        self.zoom_label.setToolTip(fit_tip)
        self.btn_zoom_out.setToolTip(zoom_out_tip)
        self.btn_zoom_in.setToolTip(zoom_in_tip)
        if rotate_left_tip:
            self.btn_rotate_left.setToolTip(rotate_left_tip)
        if rotate_right_tip:
            self.btn_rotate_right.setToolTip(rotate_right_tip)

    def apply_theme(self, theme: dict, dark_mode: bool):
        self._theme = theme
        self._dark_mode = dark_mode
        icon_color = theme["text_sub"]
        btn_icon_color = theme["text_main"]
        dpr = max(2.0, self.devicePixelRatioF() or 2.0)

        self.res_icon.setPixmap(_make_status_icon("resolution", icon_color, 16, dpr).pixmap(QSize(15, 15), dpr))
        self.size_icon.setPixmap(_make_status_icon("filesize", icon_color, 16, dpr).pixmap(QSize(15, 15), dpr))
        self.btn_rotate_left.setIcon(_make_status_icon("rotate_left", btn_icon_color, 16, dpr))
        self.btn_rotate_right.setIcon(_make_status_icon("rotate_right", btn_icon_color, 16, dpr))
        self.btn_fit.setIcon(_make_status_icon("fit", btn_icon_color, 16, dpr))
        self.btn_zoom_out.setIcon(_make_status_icon("zoom_out", btn_icon_color, 16, dpr))
        self.btn_zoom_in.setIcon(_make_status_icon("zoom_in", btn_icon_color, 16, dpr))

        track_bg = "#363d47" if dark_mode else "#d5cdc0"
        handle_bg = "#edf0f4" if dark_mode else "#2c5d8a"

        self.setStyleSheet(
            f"""
            QFrame#detail_status_bar {{
                background-color: {theme['bg_main']};
                border-top: 1px solid {theme['border']};
            }}
            QFrame#detail_status_bar QWidget {{
                background-color: transparent;
            }}
            QFrame#detail_status_sep {{
                background-color: {theme['border']};
                border: none;
            }}
            QLabel#detail_status_format {{
                background-color: transparent;
                border: none;
                color: {theme['text_sub']};
                padding: 0 2px 0 0;
                font-size: 12px;
                font-weight: 500;
                letter-spacing: 0.3px;
            }}
            QLabel#detail_status_text {{
                color: {theme['text_sub']};
                font-size: 12px;
                font-weight: 500;
            }}
            QToolButton#detail_status_btn,
            QPushButton#detail_status_zoom_btn {{
                background-color: transparent;
                border: none;
                border-radius: 6px;
                color: {theme['text_main']};
                font-size: 12px;
                font-weight: 600;
                padding: 2px 6px;
            }}
            QToolButton#detail_status_btn:hover,
            QPushButton#detail_status_zoom_btn:hover {{
                background-color: {theme['hover']};
            }}
            QToolButton#detail_status_btn:disabled,
            QPushButton#detail_status_zoom_btn:disabled {{
                color: {theme['text_sub']};
            }}
            QSlider#detail_zoom_slider::groove:horizontal {{
                height: 3px;
                background: {track_bg};
                border-radius: 2px;
            }}
            QSlider#detail_zoom_slider::sub-page:horizontal {{
                height: 3px;
                background: {theme['accent']};
                border-radius: 2px;
            }}
            QSlider#detail_zoom_slider::handle:horizontal {{
                background: {handle_bg};
                border: 1px solid {theme['accent']};
                width: 12px;
                height: 12px;
                margin: -5px 0;
                border-radius: 6px;
            }}
            QSlider#detail_zoom_slider::handle:horizontal:hover {{
                background: {theme['accent']};
            }}
            """
        )


class ZoomOverview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap = None
        self._thumb = None
        self._viewport_rect = QRectF()
        self._zoom_text = ""
        self._dark_mode = True
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(180, 142)
        self.hide()

    def set_dark_mode(self, dark_mode: bool):
        self._dark_mode = dark_mode
        self.update()

    def update_state(self, pixmap: QPixmap | None, viewport_rect: QRectF, zoom_factor: float):
        new_pixmap = pixmap if pixmap and not pixmap.isNull() else None
        if new_pixmap is not self._pixmap:
            self._pixmap = new_pixmap
            self._thumb = None
        self._viewport_rect = viewport_rect if viewport_rect.isValid() else QRectF()
        self._zoom_text = f"{int(round(zoom_factor * 100))}%"
        visible = self._pixmap is not None and zoom_factor > 1.001 and self._viewport_rect.isValid()
        self.setVisible(visible)
        if visible:
            self.update()

    def paintEvent(self, event):
        if self._pixmap is None or self._pixmap.isNull():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg = QColor(18, 22, 28, 220) if self._dark_mode else QColor(255, 250, 242, 236)
        border = QColor(118, 149, 182, 185) if self._dark_mode else QColor(154, 171, 188, 178)
        accent = QColor(124, 183, 255, 235) if self._dark_mode else QColor(58, 102, 150, 220)
        fill = QColor(124, 183, 255, 46) if self._dark_mode else QColor(58, 102, 150, 34)
        inner_border = QColor(255, 255, 255, 24) if self._dark_mode else QColor(255, 255, 255, 160)
        text_color = QColor(236, 241, 248) if self._dark_mode else QColor(35, 42, 52)
        sub_text = QColor(154, 165, 178) if self._dark_mode else QColor(112, 122, 132)

        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(outer, 16, 16)

        preview_rect = outer.adjusted(12, 12, -12, -38)
        pixmap_size = self._pixmap.size()
        if pixmap_size.width() <= 0 or pixmap_size.height() <= 0:
            return
        scale = min(preview_rect.width() / pixmap_size.width(), preview_rect.height() / pixmap_size.height())
        thumb_w = pixmap_size.width() * scale
        thumb_h = pixmap_size.height() * scale
        thumb_rect = QRectF(
            preview_rect.x() + (preview_rect.width() - thumb_w) / 2,
            preview_rect.y() + (preview_rect.height() - thumb_h) / 2,
            thumb_w,
            thumb_h,
        )

        painter.setPen(QPen(inner_border, 1.0))
        painter.setBrush(QColor(255, 255, 255, 10) if self._dark_mode else QColor(255, 255, 255, 110))
        painter.drawRoundedRect(thumb_rect.adjusted(-1, -1, 1, 1), 10, 10)
        target_size = thumb_rect.size().toSize()
        if self._thumb is None or self._thumb.size() != target_size:
            self._thumb = self._pixmap.scaled(
                max(1, target_size.width()),
                max(1, target_size.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        painter.drawPixmap(thumb_rect.toRect(), self._thumb)

        vp = QRectF(
            thumb_rect.x() + self._viewport_rect.x() * thumb_rect.width(),
            thumb_rect.y() + self._viewport_rect.y() * thumb_rect.height(),
            self._viewport_rect.width() * thumb_rect.width(),
            self._viewport_rect.height() * thumb_rect.height(),
        )
        painter.setPen(QPen(accent, 1.6))
        painter.setBrush(fill)
        painter.drawRoundedRect(vp, 5, 5)

        separator_y = self.height() - 31
        painter.setPen(QPen(QColor(border.red(), border.green(), border.blue(), 90), 1.0))
        painter.drawLine(14, separator_y, self.width() - 14, separator_y)

        font = painter.font()
        font.setPointSize(9)
        font.setWeight(600)
        painter.setFont(font)
        painter.setPen(text_color)
        painter.drawText(QRectF(14, self.height() - 24, 74, 14), self._zoom_text)

        font.setPointSize(8)
        font.setWeight(500)
        painter.setFont(font)
        painter.setPen(sub_text)
        painter.drawText(QRectF(self.width() - 88, self.height() - 24, 74, 14), Qt.AlignmentFlag.AlignRight, "Drag to pan")
        painter.end()
