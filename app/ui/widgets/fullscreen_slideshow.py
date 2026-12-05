import os

from PIL import Image, ImageOps
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from app.ui.widgets.detail_view import FloatingCircleButton
from app.utils.image_utils import pil2pixmap


class _SlideshowPillFrame(QFrame):
    """Antialiased frosted-glass pill container for fullscreen slideshow controls."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        radius = rect.height() / 2.0
        painter.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        painter.setBrush(QColor(18, 20, 25, 192))
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()


class _SlideshowIconButton(QPushButton):
    """HiDPI-crisp direct-vector button inside the fullscreen slideshow control pill."""

    def __init__(self, kind: str, width: int = 38, height: int = 34, parent=None):
        super().__init__(parent)
        self._kind = kind
        self._hovered = False
        self._pressed = False
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent; border: none;")

    def set_kind(self, kind: str):
        if self._kind != kind:
            self._kind = kind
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
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 56))
            painter.drawRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)
        elif self._hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 34))
            painter.drawRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)

        cx = rect.center().x()
        cy = rect.center().y()
        fg = QColor("#ffffff")
        if self._kind == "delete" and self._hovered:
            fg = QColor("#ff6b6e")

        pen = QPen(fg, 1.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if self._kind == "prev":
            painter.drawLine(QPointF(cx + 2.8, cy - 6.5), QPointF(cx - 3.2, cy))
            painter.drawLine(QPointF(cx - 3.2, cy), QPointF(cx + 2.8, cy + 6.5))
        elif self._kind == "next":
            painter.drawLine(QPointF(cx - 2.8, cy - 6.5), QPointF(cx + 3.2, cy))
            painter.drawLine(QPointF(cx + 3.2, cy), QPointF(cx - 2.8, cy + 6.5))
        elif self._kind == "pause":
            painter.drawLine(QPointF(cx - 3.2, cy - 5.8), QPointF(cx - 3.2, cy + 5.8))
            painter.drawLine(QPointF(cx + 3.2, cy - 5.8), QPointF(cx + 3.2, cy + 5.8))
        elif self._kind == "play":
            tri = QPolygonF([QPointF(cx - 3.6, cy - 6.0), QPointF(cx + 5.2, cy), QPointF(cx - 3.6, cy + 6.0)])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            painter.drawPolygon(tri)
        elif self._kind == "minus":
            painter.drawLine(QPointF(cx - 4.5, cy), QPointF(cx + 4.5, cy))
        elif self._kind == "plus":
            painter.drawLine(QPointF(cx - 4.5, cy), QPointF(cx + 4.5, cy))
            painter.drawLine(QPointF(cx, cy - 4.5), QPointF(cx, cy + 4.5))
        elif self._kind == "delete":
            pen.setWidthF(1.6)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 6.2, cy - 4.4), QPointF(cx + 6.2, cy - 4.4))
            painter.drawLine(QPointF(cx - 2.5, cy - 4.4), QPointF(cx - 2.5, cy - 6.4))
            painter.drawLine(QPointF(cx - 2.5, cy - 6.4), QPointF(cx + 2.5, cy - 6.4))
            painter.drawLine(QPointF(cx + 2.5, cy - 6.4), QPointF(cx + 2.5, cy - 4.4))
            painter.drawRoundedRect(QRectF(cx - 4.8, cy - 4.4, 9.6, 11.0), 1.6, 1.6)
            painter.drawLine(QPointF(cx - 1.8, cy - 1.4), QPointF(cx - 1.8, cy + 3.8))
            painter.drawLine(QPointF(cx + 1.8, cy - 1.4), QPointF(cx + 1.8, cy + 3.8))

        painter.end()


class FullscreenSlideshowWindow(QWidget):
    def __init__(self, owner):
        super().__init__(None)
        self.owner = owner
        self.source_pixmap = None
        self.animation_image = None
        self.animation_frame = 0
        self.animation_timer = QTimer(self)
        self.animation_timer.setSingleShot(True)
        self.animation_timer.timeout.connect(self._advance_animation_frame)
        self.zoom_factor = 1.0
        self.min_zoom_factor = 1.0
        self.max_zoom_factor = 8.0
        self.image_offset = QPoint(0, 0)
        self.dragging_image = False
        self.drag_start_pos = QPoint(0, 0)
        self.drag_start_offset = QPoint(0, 0)
        self.controls_visible_ms = 2600
        self.original_interval_ms = owner.slideshow_interval_ms
        self.min_interval_ms = 800
        self.max_interval_ms = 10000
        self.interval_step_ms = 500
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setWindowTitle("Slideshow")
        self.setObjectName("fullscreen_slideshow_window")
        self.setMouseTracking(True)
        self.setStyleSheet(
            """
            QWidget#fullscreen_slideshow_window {
                background-color: #000000;
            }
            QLabel#fullscreen_interval_label {
                background-color: transparent;
                color: #ffffff;
                font-size: 13px;
                font-weight: 600;
                min-width: 44px;
                padding: 0 4px;
            }
            QLabel#fullscreen_toast_label {
                background-color: rgba(16, 18, 22, 205);
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 42);
                border-radius: 16px;
                padding: 8px 16px;
                font-size: 13px;
                font-weight: 600;
            }
            """
        )

        self.controls = _SlideshowPillFrame(self)
        self.controls.setObjectName("fullscreen_slideshow_controls")
        self.controls.setMouseTracking(True)
        controls_layout = QHBoxLayout(self.controls)
        controls_layout.setContentsMargins(10, 6, 10, 6)
        controls_layout.setSpacing(4)

        self.prev_button = _SlideshowIconButton("prev", width=40, height=34, parent=self.controls)
        self.play_pause_button = _SlideshowIconButton("pause", width=40, height=34, parent=self.controls)
        self.interval_down_button = _SlideshowIconButton("minus", width=30, height=34, parent=self.controls)
        self.interval_label = QLabel(self.controls)
        self.interval_label.setObjectName("fullscreen_interval_label")
        self.interval_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.interval_up_button = _SlideshowIconButton("plus", width=30, height=34, parent=self.controls)
        self.delete_button = _SlideshowIconButton("delete", width=38, height=34, parent=self.controls)
        self.next_button = _SlideshowIconButton("next", width=40, height=34, parent=self.controls)
        self.exit_button = FloatingCircleButton("close", diameter=42, parent=self)
        self.exit_button.set_theme(dark_mode=True)
        self.exit_button.set_opacity_immediate(1.0)
        for control in (
            self.controls,
            self.prev_button,
            self.play_pause_button,
            self.next_button,
            self.delete_button,
            self.interval_down_button,
            self.interval_label,
            self.interval_up_button,
            self.exit_button,
        ):
            control.installEventFilter(self)

        controls_layout.addWidget(self.prev_button)
        controls_layout.addWidget(self.play_pause_button)
        controls_layout.addSpacing(6)
        controls_layout.addWidget(self.interval_down_button)
        controls_layout.addWidget(self.interval_label)
        controls_layout.addWidget(self.interval_up_button)
        controls_layout.addSpacing(6)
        controls_layout.addWidget(self.delete_button)
        controls_layout.addWidget(self.next_button)

        self.prev_button.clicked.connect(self._go_previous)
        self.play_pause_button.clicked.connect(self._toggle_pause)
        self.next_button.clicked.connect(self._go_next)
        self.delete_button.clicked.connect(self._delete_current)
        self.interval_down_button.clicked.connect(lambda: self._adjust_interval(-self.interval_step_ms))
        self.interval_up_button.clicked.connect(lambda: self._adjust_interval(self.interval_step_ms))
        self.exit_button.clicked.connect(self._exit_slideshow)

        self.hide_controls_timer = QTimer(self)
        self.hide_controls_timer.setSingleShot(True)
        self.hide_controls_timer.timeout.connect(self.hide_controls)
        self.toast_label = QLabel(self)
        self.toast_label.setObjectName("fullscreen_toast_label")
        self.toast_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast_label.hide()
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.toast_label.hide)
        self.update_control_text()
        self.show_controls()

    def update_control_text(self):
        self.prev_button.setToolTip(self.owner.tr("slideshow_prev"))
        self.next_button.setToolTip(self.owner.tr("slideshow_next"))
        self.delete_button.setToolTip(self.owner.tr("delete"))
        self.exit_button.setToolTip(self.owner.tr("slideshow_exit"))
        self.interval_down_button.setToolTip(self.owner.tr("slideshow_interval_down"))
        self.interval_up_button.setToolTip(self.owner.tr("slideshow_interval_up"))
        self.update_play_pause_button()
        self.update_interval_label()

    def update_play_pause_button(self):
        if self.owner.slideshow_timer.isActive():
            self.play_pause_button.set_kind("pause")
            self.play_pause_button.setToolTip(self.owner.tr("slideshow_pause"))
        else:
            self.play_pause_button.set_kind("play")
            self.play_pause_button.setToolTip(self.owner.tr("slideshow_play"))

    def update_interval_label(self):
        seconds = max(self.min_interval_ms, self.owner.slideshow_interval_ms) / 1000
        self.interval_label.setText(f"{seconds:.1f}s")

    def show_controls(self):
        self.update_play_pause_button()
        self.update_interval_label()
        self.controls.show()
        self.controls.raise_()
        self.exit_button.show()
        self.exit_button.raise_()
        self._position_controls()
        self.hide_controls_timer.start(self.controls_visible_ms)

    def hide_controls(self):
        self.controls.hide()
        self.exit_button.hide()

    def _position_controls(self):
        self.controls.adjustSize()
        margin_bottom = 34
        x = max(0, (self.width() - self.controls.width()) // 2)
        y = max(0, self.height() - self.controls.height() - margin_bottom)
        self.controls.move(x, y)
        top_margin = 24
        right_margin = 24
        self.exit_button.adjustSize()
        self.exit_button.move(
            max(0, self.width() - self.exit_button.width() - right_margin),
            top_margin,
        )
        if self.toast_label.isVisible():
            self._position_toast()

    def _position_toast(self):
        self.toast_label.adjustSize()
        x = max(12, (self.width() - self.toast_label.width()) // 2)
        y = max(12, self.height() - self.toast_label.height() - self.controls.height() - 54)
        self.toast_label.move(x, y)

    def show_toast(self, message: str, duration: int = 1400):
        if not message:
            return
        self.toast_label.setText(message)
        self._position_toast()
        self.toast_label.show()
        self.toast_label.raise_()
        self.toast_timer.stop()
        if duration > 0:
            self.toast_timer.start(duration)

    def _go_previous(self):
        self.owner.show_prev_slideshow_image()
        self.show_controls()

    def _go_next(self):
        self.owner.show_next_slideshow_image()
        self.show_controls()

    def _delete_current(self):
        self.owner.delete_current_fullscreen_image()
        self.show_controls()

    def _toggle_pause(self):
        self.owner.toggle_fullscreen_slideshow_pause()
        self.show_controls()

    def _adjust_interval(self, delta_ms: int):
        new_interval = min(
            self.max_interval_ms,
            max(self.min_interval_ms, self.owner.slideshow_interval_ms + delta_ms),
        )
        self.owner.slideshow_interval_ms = new_interval
        if self.owner.slideshow_running and self.owner.slideshow_timer.isActive():
            self.owner.slideshow_timer.start(new_interval)
        self.update_interval_label()
        self.show_controls()

    def _exit_slideshow(self):
        self.owner.stop_slideshow(show_feedback=True)

    def set_image_path(self, path: str):
        self._stop_animation()
        if not path or not os.path.exists(path):
            self.source_pixmap = None
            self.update()
            return
        try:
            image = Image.open(path)
            if getattr(image, "is_animated", False) and getattr(image, "n_frames", 1) > 1:
                self.animation_image = image
                image.seek(0)
                self.animation_frame = 0
                if not self._render_animation_frame():
                    raise ValueError("Cannot render animation frame")
                self.animation_timer.start(self._animation_frame_duration(image))
            else:
                with image:
                    self.source_pixmap = pil2pixmap(ImageOps.exif_transpose(image))
            self.reset_zoom()
            self.render_image()
            self.update_play_pause_button()
        except Exception:
            self._stop_animation()
            self.source_pixmap = None
            self.update()

    def _stop_animation(self):
        self.animation_timer.stop()
        if self.animation_image is not None:
            try:
                self.animation_image.close()
            except Exception:
                pass
        self.animation_image = None
        self.animation_frame = 0

    def _animation_frame_duration(self, image):
        try:
            duration = int(image.info.get("duration", 100) or 100)
        except Exception:
            duration = 100
        return max(20, min(1000, duration))

    def _render_animation_frame(self):
        try:
            frame = self.animation_image.convert("RGBA")
            pixmap = pil2pixmap(frame)
            if pixmap.isNull():
                return False
            self.source_pixmap = pixmap
            self.render_image()
            return True
        except Exception:
            return False

    def _advance_animation_frame(self):
        image = self.animation_image
        if image is None:
            return
        try:
            self.animation_frame = (self.animation_frame + 1) % image.n_frames
            image.seek(self.animation_frame)
            if self._render_animation_frame():
                self.animation_timer.start(self._animation_frame_duration(image))
                return
        except Exception:
            pass
        self._stop_animation()

    def reset_zoom(self):
        self.zoom_factor = 1.0
        self.image_offset = QPoint(0, 0)
        self.dragging_image = False

    def _fit_size(self) -> QSize:
        if self.source_pixmap is None or self.source_pixmap.isNull():
            return QSize()
        viewport = self.size()
        image_size = self.source_pixmap.size()
        if viewport.width() <= 1 or viewport.height() <= 1:
            return QSize()
        scale = min(
            viewport.width() / image_size.width(),
            viewport.height() / image_size.height(),
        )
        return QSize(
            max(1, int(image_size.width() * scale)),
            max(1, int(image_size.height() * scale)),
        )

    def _display_size(self) -> QSize:
        fit_size = self._fit_size()
        if fit_size.isEmpty():
            return QSize()
        return QSize(
            max(1, int(fit_size.width() * self.zoom_factor)),
            max(1, int(fit_size.height() * self.zoom_factor)),
        )

    def _clamp_offset(self, offset: QPoint | None = None) -> QPoint:
        target = QPoint(self.image_offset if offset is None else offset)
        display_size = self._display_size()
        if display_size.isEmpty():
            return QPoint(0, 0)

        max_x = max(0, (display_size.width() - self.width()) // 2)
        max_y = max(0, (display_size.height() - self.height()) // 2)
        return QPoint(
            max(-max_x, min(max_x, target.x())),
            max(-max_y, min(max_y, target.y())),
        )

    def render_image(self):
        self.image_offset = self._clamp_offset()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#000000"))
        if self.source_pixmap is None or self.source_pixmap.isNull():
            painter.end()
            return

        display_size = self._display_size()
        if display_size.width() <= 1 or display_size.height() <= 1:
            painter.end()
            return

        target_x = (self.width() - display_size.width()) // 2 + self.image_offset.x()
        target_y = (self.height() - display_size.height()) // 2 + self.image_offset.y()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(target_x, target_y, display_size.width(), display_size.height(), self.source_pixmap)
        painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.render_image()
        self._position_controls()

    def mouseMoveEvent(self, event):
        if self.dragging_image:
            delta = event.position().toPoint() - self.drag_start_pos
            self.image_offset = self._clamp_offset(self.drag_start_offset + delta)
            self.render_image()
            event.accept()
            return
        self.show_controls()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.zoom_factor > self.min_zoom_factor:
            self.dragging_image = True
            self.drag_start_pos = event.position().toPoint()
            self.drag_start_offset = QPoint(self.image_offset)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.show_controls()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.dragging_image:
            self.dragging_image = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.reset_zoom()
            self.render_image()
            self.show_controls()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        if self.source_pixmap is None or self.source_pixmap.isNull():
            event.ignore()
            return

        old_size = self._display_size()
        if old_size.isEmpty():
            event.ignore()
            return

        old_zoom = self.zoom_factor
        zoom_step = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.zoom_factor = max(
            self.min_zoom_factor,
            min(self.max_zoom_factor, self.zoom_factor * zoom_step),
        )
        if abs(self.zoom_factor - old_zoom) < 0.001:
            event.accept()
            return

        cursor = event.position().toPoint()
        old_center = QPoint(self.width() // 2, self.height() // 2) + self.image_offset
        rel_x = (cursor.x() - old_center.x()) / max(1, old_size.width())
        rel_y = (cursor.y() - old_center.y()) / max(1, old_size.height())

        new_size = self._display_size()
        new_offset = QPoint(
            int(cursor.x() - self.width() // 2 - rel_x * new_size.width()),
            int(cursor.y() - self.height() // 2 - rel_y * new_size.height()),
        )
        self.image_offset = self._clamp_offset(new_offset)
        self.render_image()
        self.show_controls()
        event.accept()

    def eventFilter(self, watched, event):
        control_widgets = (
            getattr(self, "controls", None),
            getattr(self, "prev_button", None),
            getattr(self, "play_pause_button", None),
            getattr(self, "next_button", None),
            getattr(self, "delete_button", None),
            getattr(self, "interval_down_button", None),
            getattr(self, "interval_label", None),
            getattr(self, "interval_up_button", None),
            getattr(self, "exit_button", None),
        )
        if watched in control_widgets:
            if event.type() in (QEvent.Type.Enter, QEvent.Type.MouseMove):
                self.show_controls()
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.owner.stop_slideshow(show_feedback=True)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Left:
            self.owner.show_prev_slideshow_image()
            self.show_controls()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Right:
            self.owner.show_next_slideshow_image()
            self.show_controls()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Delete:
            self.owner.delete_current_fullscreen_image()
            self.show_controls()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Space:
            self.owner.toggle_fullscreen_slideshow_pause()
            self.show_controls()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self._stop_animation()
        if getattr(self.owner, "slideshow_running", False):
            final_path = getattr(self.owner, "current_image_path", None)
            return_view = getattr(self.owner, "fullscreen_slideshow_return_view", "detail")
            self.owner.slideshow_timer.stop()
            self.owner.slideshow_running = False
            self.owner.update_slideshow_action_icon()
            self.owner.show_toast(self.owner.tr("slide_off"))
            self.owner.sync_after_fullscreen_slideshow_exit(final_path, return_view)
        self.owner.slideshow_interval_ms = self.original_interval_ms
        if getattr(self.owner, "fullscreen_slideshow", None) is self:
            self.owner.fullscreen_slideshow = None
        event.accept()
