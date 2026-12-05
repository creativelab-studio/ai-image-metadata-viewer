import sys
import os
import re
import json
import html
import time
import hashlib
import tempfile
import traceback
import ctypes
import subprocess
import send2trash
from PIL import Image, ImageOps
from collections import OrderedDict
from urllib.parse import unquote, urlparse

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QSplitter, QFileDialog,
    QStackedWidget, QScrollArea, QToolBar, QMessageBox,
    QFrame, QPushButton, QSizePolicy, QAbstractItemView, QAbstractButton,
    QToolButton, QMenu, QGridLayout, QDialog, QCheckBox, QGraphicsOpacityEffect,
    QLineEdit, QComboBox, QWidgetAction, QTextEdit, QPlainTextEdit
)
from PyQt6.QtCore import QPoint, QPropertyAnimation
from PyQt6.QtGui import (
    QPixmap, QIcon, QAction, QActionGroup, QDragEnterEvent, QDragMoveEvent, QDropEvent,
    QImage, QResizeEvent, QColor, QPainter, QShowEvent, QCursor,
    QShortcut, QKeySequence, QGuiApplication, QFontMetrics, QPen, QDesktopServices, QTransform
)
from PyQt6.QtCore import Qt, QSize, QThread, pyqtSignal, QTimer, QSettings, QRectF, QPointF, QObject, QRunnable, QThreadPool, QStandardPaths, QLockFile, QUrl, QEvent
from app.core.constants import (
    IMAGE_FILE_DIALOG_FILTER, THUMBNAIL_BATCH_SIZE, THUMBNAIL_FLUSH_INTERVAL_MS,
    THUMBNAIL_ICON_SIZE, THUMBNAIL_IDLE_CLEANUP_DELAY_MS,
    THUMBNAIL_MEMORY_TARGET_BYTES, VALID_EXTENSIONS,
)
from app.utils.icons import create_emoji_icon, create_glyph_icon
from app.utils.image_utils import (
    is_rotation_autosave_supported,
    pil2pixmap,
    pil2qimage,
    rotate_image_file_preserving_metadata,
)


class _DetailPrefetchSignals(QObject):
    ready = pyqtSignal(int, str, object, object, int, int)


class _DetailPrefetchTask(QRunnable):
    def __init__(self, request_id: int, path: str, signature, is_stale_fn):
        super().__init__()
        self.request_id = request_id
        self.path = path
        self.signature = signature
        self.is_stale_fn = is_stale_fn
        self.signals = _DetailPrefetchSignals()
        self.setAutoDelete(True)

    def run(self):
        if self.is_stale_fn(self.request_id):
            return
        try:
            with Image.open(self.path) as img:
                if getattr(img, "is_animated", False) and getattr(img, "n_frames", 1) > 1:
                    return
                if self.is_stale_fn(self.request_id):
                    return
                oriented = ImageOps.exif_transpose(img)
                w, h = oriented.size
                qimg = pil2qimage(oriented)
                if not qimg.isNull() and not self.is_stale_fn(self.request_id):
                    self.signals.ready.emit(self.request_id, self.path, self.signature, qimg, w, h)
        except Exception:
            pass


class _RotationSaveSignals(QObject):
    finished = pyqtSignal(str, bool, object, str, bool)


class _RotationSaveTask(QRunnable):
    def __init__(self, path: str, deg: int, show_feedback: bool):
        super().__init__()
        self.path = path
        self.deg = deg
        self.show_feedback = show_feedback
        self.signals = _RotationSaveSignals()
        self.setAutoDelete(True)

    def run(self):
        ok, new_size, status = rotate_image_file_preserving_metadata(self.path, self.deg)
        self.signals.finished.emit(self.path, ok, new_size, status, self.show_feedback)
from app.utils.win_frameless import (
    apply_windows_frameless_style,
    handle_windows_native_event,
    update_windows_chrome_theme,
)
from app.services.metadata_parser import MetadataParserMixin
from app.services.metadata_search import MetadataSearchIndex
from app.services.clean_exporter import CleanImageExporter
from app.core.theme import NativeTheme
from app.services.thumbnail_cache import ThumbnailCacheMixin
from app.services.thumbnail_loader import ThumbnailLoadSession, ThumbnailTask
from app.core.translations import TRANSLATIONS
from app.ui.widgets.delete_dialog import DeleteConfirmDialog
from app.ui.widgets.export_clean_dialog import ExportCleanDialog, ExportCleanSummaryDialog, ExportCleanMessageDialog
from app.ui.widgets.detail_view import DetailStatusBar, FloatingCircleButton, ImageScrollArea, ZoomOverview
from app.ui.widgets.fullscreen_slideshow import FullscreenSlideshowWindow
from app.ui.widgets.grid import GridListWidget
from app.ui.widgets.metadata_panel import MetadataPanel
from app.ui.widgets.recent_folders import RecentFoldersWidget
from app.ui.widgets.settings_dialog import SettingsDialog
from app.ui.widgets.toolbar_buttons import HoverExpandButton, HoverExpandSplitButton, create_toolbar_icon


class MainWindow(ThumbnailCacheMixin, MetadataParserMixin, QMainWindow):
    def _init_settings(self) -> QSettings:
        settings = QSettings("AI_Tools", "AI_ImageViewer")
        if not settings.value("_migrated_v2", False, type=bool):
            migrated_keys = (
                "language",
                "theme",
                "sort_mode",
                "confirm_delete",
                "slideshow_mode",
                "recent_folders",
                "export_clean_last_folder",
            )
            for legacy_app in ("AI_ImageViewer_Pro", "AI_ImageViewer_Basic"):
                legacy = QSettings("AI_Tools", legacy_app)
                for key in migrated_keys:
                    if not settings.contains(key) and legacy.contains(key):
                        settings.setValue(key, legacy.value(key))
            settings.setValue("_migrated_v2", True)
            settings.sync()
        return settings

    def __init__(self):
        super().__init__()
        self.settings = self._init_settings()
        self.lang = self.settings.value("language", "en", type=str)
        self.dark_mode = self.settings.value("theme", True, type=bool)
        self.sort_mode = self.settings.value("sort_mode", "name_natural", type=str)
        self.clean_exporter = CleanImageExporter()

        self.setWindowTitle("AI Image Metadata Viewer v2.1.0")
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self._app_icon_path = os.path.join(project_root, "app.ico")
        if hasattr(sys, "_MEIPASS"):
            bundled_icon = os.path.join(sys._MEIPASS, "app.ico")
            if os.path.exists(bundled_icon):
                self._app_icon_path = bundled_icon
        if os.path.exists(self._app_icon_path):
            self.setWindowIcon(QIcon(self._app_icon_path))
        self._initial_geometry_applied = False
        self._frameless_initialized = False
        self.wheel_action = self.settings.value("wheel_action", "zoom", type=str)
        if self.wheel_action not in ("zoom", "navigate"):
            self.wheel_action = "zoom"
        self._last_wheel_nav_ts = 0.0
        self.default_metadata_open = self.settings.value("default_metadata_open", False, type=bool)
        self.metadata_panel_visible = self.default_metadata_open
        self._rendered_metadata_path = None
        self._metadata_toggle_hovering = False
        self._close_btn_hovered = False
        self._recent_folders_limit = 6
        self.recent_folders = self._load_recent_folders()
        self.setAcceptDrops(True)

        self.thumbnail_pool = QThreadPool(self)
        self.thumbnail_pool.setMaxThreadCount(min(6, max(2, (os.cpu_count() or 4) - 1)))
        self.loader_thread = None
        self._thumbnail_session = None
        self._thumbnail_tasks_remaining = 0
        self._thumbnail_flush_timer = QTimer(self)
        self._thumbnail_flush_timer.setSingleShot(True)
        self._thumbnail_flush_timer.timeout.connect(self.flush_pending_thumbnail_updates)
        self._pending_thumbnail_updates = []
        self._grid_items_by_path = {}
        self._loading_request_id = 0
        self._loading_in_progress = False
        self._suppress_thumbnail_toast = False
        self._pending_restore_path = None
        self._pending_restore_selected_paths = []
        self._grid_restore_anchor_valid = False
        self._grid_restore_anchor_path = None
        self._grid_restore_anchor_row = 0
        self._grid_restore_anchor_row_offset = 0
        self._grid_restore_anchor_cols = 1
        self._grid_resize_restore_active = False
        self._grid_current_path = None
        self._grid_restore_timer = QTimer(self)
        self._grid_restore_timer.setSingleShot(True)
        self._grid_restore_timer.timeout.connect(lambda: self.ensure_current_grid_item_visible(top=True, delay=0))

        self._thumbnail_memory_cache = OrderedDict()
        self._thumbnail_memory_bytes = 0
        self._thumbnail_cache_dir = self._resolve_thumbnail_cache_dir()
        self._thumbnail_cache_index_path = os.path.join(self._thumbnail_cache_dir, 'index.json') if self._thumbnail_cache_dir else None
        saved_limit_mb = self.settings.value("thumbnail_cache_limit_mb", 512, type=int)
        if saved_limit_mb not in (0, 256, 512, 1024):
            saved_limit_mb = 512
        self.thumbnail_cache_limit_mb = saved_limit_mb
        self._thumbnail_disk_max_bytes = max(0, self.thumbnail_cache_limit_mb) * 1024 * 1024
        self._thumbnail_disk_cache_enabled = bool(self._thumbnail_cache_dir) and self.thumbnail_cache_limit_mb > 0
        self._thumbnail_cache_index = {}
        self._thumbnail_cache_path_map = {}
        self._thumbnail_cache_folder_map = {}
        self._thumbnail_cache_removed_keys = set()
        self._thumbnail_cache_index_dirty = False
        self._thumbnail_cache_save_timer = QTimer(self)
        self._thumbnail_cache_save_timer.setSingleShot(True)
        self._thumbnail_cache_save_timer.timeout.connect(self.save_thumbnail_cache_index)
        self._thumbnail_cleanup_running = False
        self._thumbnail_cleanup_items = []
        self._thumbnail_cleanup_pos = 0
        self._thumbnail_cleanup_snapshot_keys = set()
        self._thumbnail_cleanup_valid_entries = {}
        self._thumbnail_cleanup_total_size = 0
        self._thumbnail_cleanup_removed = False
        self._thumbnail_cleanup_timer = QTimer(self)
        self._thumbnail_cleanup_timer.setSingleShot(True)
        self._thumbnail_cleanup_timer.timeout.connect(self._cleanup_thumbnail_cache_step)
        self._thumbnail_cleanup_start_timer = QTimer(self)
        self._thumbnail_cleanup_start_timer.setSingleShot(True)
        self._thumbnail_cleanup_start_timer.timeout.connect(self.cleanup_thumbnail_cache)
        self._thumbnail_cleanup_lock = None
        self._blank_thumbnail_icon = QIcon()
        self._detail_metadata_cache = {}
        self.metadata_search_index = MetadataSearchIndex()
        self._metadata_index_paths = []
        self._metadata_index_pos = 0
        self._metadata_index_request_id = 0
        self._metadata_index_timer = QTimer(self)
        self._metadata_index_timer.setSingleShot(True)
        self._metadata_index_timer.timeout.connect(self._metadata_index_step)
        self._metadata_search_debounce_timer = QTimer(self)
        self._metadata_search_debounce_timer.setSingleShot(True)
        self._metadata_search_debounce_timer.timeout.connect(self.apply_metadata_filters)
        self._updating_filter_widgets = False
        self._selected_model_filter = ""
        self._selected_lora_filter = ""
        self._model_filter_values = []
        self._lora_filter_values = []

        self.current_image_path = None
        self.current_loaded_folder = None
        self._all_loaded_file_list = []
        self.current_file_list = []
        self.current_index = -1
        self.current_pos_text = ""
        self.current_neg_text = ""
        self._drop_handling = False
        self.original_pixmap = None
        self._unrotated_pixmap = None
        self.detail_rotation = 0
        self._pending_rotation_path = None
        self._pending_rotation_deg = 0
        self._rotation_save_pool = QThreadPool(self)
        self._rotation_save_pool.setMaxThreadCount(1)
        self._detail_prefetch_pool = QThreadPool(self)
        self._detail_prefetch_pool.setMaxThreadCount(2)
        self._detail_prefetch_cache = OrderedDict()
        self._detail_prefetch_max_items = 6
        self._detail_prefetch_inflight = set()
        self._detail_prefetch_request_id = 0
        self._grid_thumbnails_deferred = False
        self.base_scale = 1.0
        self.zoom_factor = 1.0
        self.max_zoom_factor = 8.0
        self.zoom_padding = 40
        self.view_center_ratio = QPointF(0.5, 0.5)
        self.slideshow_timer = QTimer(self)
        self.slideshow_timer.timeout.connect(self._slideshow_step)
        self.slideshow_running = False
        self.slideshow_mode = self.settings.value("slideshow_mode", "detail", type=str)
        if self.slideshow_mode not in ("detail", "fullscreen"):
            self.slideshow_mode = "detail"
        self.fullscreen_slideshow = None
        self.fullscreen_slideshow_return_view = "detail"
        self.slideshow_interval_ms = max(
            1000,
            min(15000, self.settings.value("slideshow_interval_ms", 2500, type=int)),
        )

        self.detail_animation_timer = QTimer(self)
        self.detail_animation_timer.setSingleShot(True)
        self.detail_animation_timer.timeout.connect(self.advance_detail_animation_frame)
        self.detail_animation_image = None
        self.detail_animation_path = None
        self.detail_animation_frame = 0

        self.grid_item_height = 260
        self.grid_item_min_width = 220

        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        self.setup_toolbar()
        self.stacked_widget = QStackedWidget()
        self.main_layout.addWidget(self.stacked_widget)
        self.setup_grid_view()
        self.setup_detail_view()
        self.setup_toast()

        self.apply_style()
        self.update_ui_text()
        self.setup_shortcuts()
        self.load_thumbnail_cache_index()


    def _target_screen_geometry(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return None
        return screen.availableGeometry()

    def apply_initial_window_geometry(self, force: bool = False):
        if self._initial_geometry_applied and not force:
            return

        available = self._target_screen_geometry()
        if available is None:
            return

        horizontal_margin = max(24, int(available.width() * 0.035))
        vertical_margin = max(24, int(available.height() * 0.05))

        max_w = max(720, available.width() - horizontal_margin * 2)
        max_h = max(560, available.height() - vertical_margin * 2)
        target_w = min(max(int(available.width() * 0.82), 1180), max_w)
        target_h = min(max(int(available.height() * 0.80), 780), max_h)
        target_w = min(max_w, max(900, target_w))
        target_h = min(max_h, max(680, target_h))

        x = available.x() + (available.width() - target_w) // 2
        y = available.y() + (available.height() - target_h) // 2
        self.setGeometry(x, y, target_w, target_h)
        self._initial_geometry_applied = True

    def center_on_available_screen(self):
        available = self._target_screen_geometry()
        if available is None:
            return

        frame = self.frameGeometry()
        frame.moveCenter(available.center())
        top_left = frame.topLeft()

        min_x = available.left()
        max_x = available.right() - frame.width() + 1
        min_y = available.top()
        max_y = available.bottom() - frame.height() + 1

        if max_x < min_x:
            max_x = min_x
        if max_y < min_y:
            max_y = min_y

        top_left.setX(max(min_x, min(top_left.x(), max_x)))
        top_left.setY(max(min_y, min(top_left.y(), max_y)))
        self.move(top_left)

    def restore_after_external_open(self):
        """Restore focus if Windows deactivates the app after a file dialog or shell drop."""
        if not self.isVisible():
            return

        state = self.windowState()
        if state & Qt.WindowState.WindowMinimized:
            self.setWindowState(state & ~Qt.WindowState.WindowMinimized)
            self.show()

        if not self.isActiveWindow():
            self.raise_()
            self.activateWindow()

    def showEvent(self, event: QShowEvent):
        super().showEvent(event)
        if not self._frameless_initialized:
            self._frameless_initialized = True
            apply_windows_frameless_style(int(self.winId()), self.dark_mode, self.get_theme()["border"])
            self.update_window_control_icons()
            self._update_app_icon_pixmap()
            self.apply_fab_style()
            if hasattr(self, "filter_button"):
                dpr = max(2.0, self.devicePixelRatioF() or 2.0)
                icon_color = "#8FB7DD" if self.dark_mode else "#2C5D8A"
                self.filter_button.setIcon(create_toolbar_icon("filter", icon_color, size=18, dpr=dpr))
            if hasattr(self, "detail_status_bar"):
                self.detail_status_bar.apply_theme(self.get_theme(), self.dark_mode)
        if self._initial_geometry_applied:
            QTimer.singleShot(0, self.center_on_available_screen)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.update_window_control_icons()
            QTimer.singleShot(0, self.update_toolbar_overlays)

    def closeEvent(self, event):
        self.flush_pending_rotation_save(show_feedback=False, wait=True)
        super().closeEvent(event)

    def nativeEvent(self, eventType, message):
        handled = handle_windows_native_event(self, eventType, message, self._is_titlebar_drag_pos)
        if handled is not None:
            return handled
        return False, 0

    def _sync_toolbar_hover_states(self):
        if QApplication.activePopupWidget() is not None:
            return
        for btn in getattr(self, "toolbar_expand_buttons", []):
            if hasattr(btn, "sync_hover_from_cursor"):
                btn.sync_hover_from_cursor()

    def _on_toolbar_popup_hidden(self):
        QTimer.singleShot(0, self._restore_toolbar_after_popup)
        QTimer.singleShot(40, self._sync_toolbar_hover_states)

    def _restore_toolbar_after_popup(self):
        if not self.isVisible():
            return
        if not self.isActiveWindow() and self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            self.raise_()
            self.activateWindow()
        self._sync_toolbar_hover_states()

    def _is_titlebar_drag_pos(self, local_x: int, local_y: int) -> bool:
        if QApplication.activePopupWidget() is not None:
            return False
        bar = getattr(self, "titlebar_container", None) or getattr(self, "toolbar", None)
        if bar is None or not bar.isVisible():
            return False
        pt = QPoint(local_x, local_y)
        if not bar.geometry().contains(pt):
            if any(getattr(b, "_hovered", False) for b in getattr(self, "toolbar_expand_buttons", [])):
                self._sync_toolbar_hover_states()
            return False

        # Always sync toolbar hover from real cursor during WM_NCHITTEST so hover
        # works reliably even immediately after dismissing a popup on the caption area.
        self._sync_toolbar_hover_states()

        if hasattr(self, "search_container") and self.search_container.isVisible():
            search_rect = self.search_container.geometry()
            search_rect.moveTopLeft(self.toolbar.mapTo(self, search_rect.topLeft()))
            if search_rect.contains(pt):
                return False

        widget = self.childAt(pt)
        while widget is not None and widget is not bar and widget is not self.toolbar and widget is not self:
            if isinstance(widget, (QAbstractButton, QLineEdit, QComboBox, QMenu, HoverExpandSplitButton)):
                return False
            widget = widget.parentWidget()
        return True

    def toggle_maximize_restore(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _update_app_icon_pixmap(self):
        if not hasattr(self, "app_icon_label") or not os.path.exists(self._app_icon_path):
            return
        dpr = max(1.0, self.devicePixelRatioF() or 1.0)
        app_px = QIcon(self._app_icon_path).pixmap(QSize(18, 18), dpr)
        self.app_icon_label.setPixmap(app_px)

    def create_window_control_icon(self, kind: str, color: str) -> QIcon:
        size = 16
        dpr = max(2.0, self.devicePixelRatioF() or 2.0)
        pixmap = QPixmap(int(round(size * dpr)), int(round(size * dpr)))
        pixmap.fill(Qt.GlobalColor.transparent)
        pixmap.setDevicePixelRatio(dpr)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(color), 1.25)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        if kind == "min":
            painter.drawLine(QPointF(3.5, 8.5), QPointF(12.5, 8.5))
        elif kind == "max":
            painter.drawRoundedRect(QRectF(3.5, 3.5, 9.0, 9.0), 1.2, 1.2)
        elif kind == "restore":
            painter.drawRoundedRect(QRectF(3.5, 5.5, 7.5, 7.5), 1.0, 1.0)
            painter.drawLine(QPointF(5.5, 5.5), QPointF(5.5, 3.5))
            painter.drawLine(QPointF(5.5, 3.5), QPointF(12.5, 3.5))
            painter.drawLine(QPointF(12.5, 3.5), QPointF(12.5, 10.5))
            painter.drawLine(QPointF(12.5, 10.5), QPointF(11.0, 10.5))
        elif kind == "close":
            painter.drawLine(QPointF(4.0, 4.0), QPointF(12.0, 12.0))
            painter.drawLine(QPointF(12.0, 4.0), QPointF(4.0, 12.0))

        painter.end()
        return QIcon(pixmap)

    def update_window_control_icons(self):
        if not hasattr(self, "btn_win_min"):
            return
        color = "#edf0f4" if self.dark_mode else "#1f2430"
        self.btn_win_min.setIcon(self.create_window_control_icon("min", color))
        self.btn_win_min.setToolTip(self.tr("win_minimize"))
        is_max = self.isMaximized()
        self.btn_win_max.setIcon(self.create_window_control_icon("restore" if is_max else "max", color))
        self.btn_win_max.setToolTip(self.tr("win_restore" if is_max else "win_maximize"))
        close_color = "#ffffff" if getattr(self, "_close_btn_hovered", False) else color
        self.btn_win_close.setIcon(self.create_window_control_icon("close", close_color))
        self.btn_win_close.setToolTip(self.tr("win_close"))


    def _get_blank_thumbnail_icon(self):
        if self._blank_thumbnail_icon.isNull():
            pixmap = QPixmap(self.list_widget.iconSize())
            pixmap.fill(Qt.GlobalColor.transparent)
            self._blank_thumbnail_icon = QIcon(pixmap)
        return self._blank_thumbnail_icon

    def _format_thumbnail_label(self, path):
        filename = os.path.basename(path)
        if len(filename) > 30:
            return filename[:18] + '...' + filename[-8:]
        return filename

    def _populate_grid_placeholders(self):
        self._grid_items_by_path = {}
        blank_icon = self._get_blank_thumbnail_icon()
        self.list_widget.setUpdatesEnabled(False)
        try:
            for path in self.current_file_list:
                item = QListWidgetItem(self._format_thumbnail_label(path))
                item.setIcon(blank_icon)
                item.setData(Qt.ItemDataRole.UserRole, path)
                item.setSizeHint(self.list_widget.gridSize())
                self.list_widget.addItem(item)
                self._grid_items_by_path[path] = item
        finally:
            self.list_widget.setUpdatesEnabled(True)

    def _prioritized_thumbnail_indices(self):
        total = len(self.current_file_list)
        if total <= 1:
            return list(range(total))
        viewport = self.list_widget.viewport()
        grid_size = self.list_widget.gridSize()
        item_w = max(1, grid_size.width())
        item_h = max(1, grid_size.height())
        spacing = max(1, self.list_widget.spacing())
        viewport_w = viewport.width() or self.width() or 1200
        viewport_h = viewport.height() or int(self.height() * 0.55) or 800
        cols = max(1, viewport_w // max(1, item_w + spacing))
        rows = max(2, (viewport_h // max(1, item_h + spacing)) + 1)
        priority_count = min(total, cols * rows)
        priority = []
        selected_path = self._pending_restore_path or self.current_image_path
        if selected_path and selected_path in self.current_file_list:
            priority.append(self.current_file_list.index(selected_path))
        priority.extend(range(priority_count))
        seen = set()
        ordered = []
        for idx in priority:
            if 0 <= idx < total and idx not in seen:
                ordered.append(idx)
                seen.add(idx)
        ordered.extend(idx for idx in range(total) if idx not in seen)
        return ordered

    def cancel_thumbnail_loading(self):
        if self._thumbnail_session is not None:
            self._thumbnail_session.cancelled = True
        self._thumbnail_tasks_remaining = 0
        self._pending_thumbnail_updates = []
        self._thumbnail_flush_timer.stop()
        self._loading_in_progress = False

    def queue_thumbnail_update(self, payload):
        if payload.get('request_id') != self._loading_request_id:
            return
        if self._thumbnail_session is None or self._thumbnail_session.cancelled:
            return
        self._pending_thumbnail_updates.append(payload)
        if not self._thumbnail_flush_timer.isActive():
            self._thumbnail_flush_timer.start(THUMBNAIL_FLUSH_INTERVAL_MS)

    def flush_pending_thumbnail_updates(self):
        if not self._pending_thumbnail_updates:
            self.maybe_finalize_thumbnail_loading()
            return
        batch = self._pending_thumbnail_updates[:THUMBNAIL_BATCH_SIZE]
        del self._pending_thumbnail_updates[:THUMBNAIL_BATCH_SIZE]
        for payload in batch:
            if payload.get('request_id') != self._loading_request_id:
                continue
            qimage = payload.get('image')
            path = payload.get('path')
            cache_key = payload.get('cache_key')
            if not isinstance(qimage, QImage) or qimage.isNull() or not path:
                continue
            pixmap = QPixmap.fromImage(qimage)
            dpr = max(1.0, float(payload.get('dpr', 1.0) or 1.0))
            max_dim = max(pixmap.width(), pixmap.height())
            if dpr > 1.0 and max_dim > 0:
                eff_dpr = min(dpr, max(1.0, max_dim / float(THUMBNAIL_ICON_SIZE)))
                pixmap.setDevicePixelRatio(eff_dpr)
            self._put_memory_thumbnail(cache_key, path, pixmap, self._estimate_image_bytes(qimage))
            self._register_thumbnail_cache_entry(cache_key, path, payload.get('signature'), payload.get('cache_file'))
            self.add_thumbnail_item(path, pixmap)
            self._touch_thumbnail_cache_entry(cache_key)
        if self._pending_thumbnail_updates:
            self._thumbnail_flush_timer.start(THUMBNAIL_FLUSH_INTERVAL_MS)
        else:
            self.maybe_finalize_thumbnail_loading()

    def on_thumbnail_task_finished(self, request_id):
        if request_id != self._loading_request_id:
            return
        if self._thumbnail_session is None or self._thumbnail_session.cancelled:
            return
        self._thumbnail_tasks_remaining = max(0, self._thumbnail_tasks_remaining - 1)
        self.maybe_finalize_thumbnail_loading()

    def maybe_finalize_thumbnail_loading(self):
        if self._thumbnail_session is None or self._thumbnail_session.cancelled:
            return
        if self._thumbnail_tasks_remaining > 0:
            return
        if self._pending_thumbnail_updates:
            return
        self.on_thumbnails_load_finished()

    # ---------- Toast ----------
    def setup_toast(self):
        self.toast_label = QLabel(self)
        self.toast_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast_label.setStyleSheet(f"""
            QLabel {{
                background-color: rgba(40, 40, 40, 0.9);
                color: white;
                padding: 8px 16px;
                border-radius: 6px;
                font-family: {NativeTheme.FONT_FAMILY};
                font-size: 14px;
                font-weight: 500;
            }}
        """)
        self.toast_label.hide()
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.hide_toast)

    def position_toast(self):
        if not hasattr(self, 'toast_label') or not self.toast_label.text():
            return
        self.toast_label.adjustSize()
        margin = 24
        x = max(margin, (self.width() - self.toast_label.width()) // 2)
        y = max(margin, self.height() - self.toast_label.height() - 28)
        self.toast_label.move(x, y)

    def hide_toast(self):
        self.toast_timer.stop()
        self.toast_label.hide()

    def show_toast(self, message, duration=2000):
        self.toast_label.setText(message)
        self.position_toast()
        self.toast_label.show()
        self.toast_label.raise_()
        self.toast_timer.stop()
        if duration > 0:
            self.toast_timer.start(duration)

    def show_slideshow_feedback(self, message, duration=1400):
        if self.fullscreen_slideshow is not None:
            self.fullscreen_slideshow.show_toast(message, duration)
        else:
            self.show_toast(message, duration)

    # ---------- i18n ----------
    def tr(self, key):
        return TRANSLATIONS[self.lang].get(key, key)

    # ---------- Toolbar ----------
    def setup_toolbar(self):
        self.titlebar_container = QWidget(self.central_widget)
        self.titlebar_container.setObjectName("unified_titlebar_container")
        self.titlebar_container.setFixedHeight(44)
        titlebar_layout = QHBoxLayout(self.titlebar_container)
        titlebar_layout.setContentsMargins(6, 0, 4, 0)
        titlebar_layout.setSpacing(2)
        self.main_layout.addWidget(self.titlebar_container)

        self.toolbar = QWidget(self.titlebar_container)
        self.toolbar.setObjectName("unified_titlebar")
        self.toolbar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        toolbar_layout = QHBoxLayout(self.toolbar)
        toolbar_layout.setContentsMargins(0, 0, 4, 0)
        toolbar_layout.setSpacing(4)
        titlebar_layout.addWidget(self.toolbar, 1)

        self.app_icon_label = QLabel(self.toolbar)
        self.app_icon_label.setObjectName("toolbar_app_icon")
        self.app_icon_label.setFixedSize(28, 28)
        self.app_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if os.path.exists(self._app_icon_path):
            app_px = QIcon(self._app_icon_path).pixmap(QSize(18, 18))
            self.app_icon_label.setPixmap(app_px)
        toolbar_layout.addWidget(self.app_icon_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.action_file = QAction(self.tr('open_file'), self)
        self.action_file.setIcon(create_emoji_icon("📄"))
        self.action_file.triggered.connect(self.open_files_dialog)

        self.action_folder = QAction(self.tr('open_folder'), self)
        self.action_folder.setIcon(create_emoji_icon("📂"))
        self.action_folder.triggered.connect(self.open_folder_dialog)

        self.back_action = QAction(self.tr('back'), self)
        self.back_action.triggered.connect(self.show_grid)
        self.back_action.setEnabled(False)
        self.back_button = HoverExpandButton(self.back_action, "grid", parent=self.toolbar)
        toolbar_layout.addWidget(self.back_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.action_slideshow = QAction(self.tr('slideshow'), self)
        self.action_slideshow.triggered.connect(self.toggle_slideshow)
        self.action_slideshow.setEnabled(False)
        self.slideshow_menu = QMenu(self)
        self.slideshow_menu.aboutToHide.connect(self._on_toolbar_popup_hidden)
        self.slideshow_mode_group = QActionGroup(self)
        self.slideshow_mode_group.setExclusive(True)
        self.action_slideshow_detail = QAction(self.tr("slideshow_mode_detail"), self)
        self.action_slideshow_detail.setCheckable(True)
        self.action_slideshow_detail.triggered.connect(lambda: self.set_slideshow_mode("detail"))
        self.slideshow_mode_group.addAction(self.action_slideshow_detail)
        self.slideshow_menu.addAction(self.action_slideshow_detail)
        self.action_slideshow_fullscreen = QAction(self.tr("slideshow_mode_fullscreen"), self)
        self.action_slideshow_fullscreen.setCheckable(True)
        self.action_slideshow_fullscreen.triggered.connect(lambda: self.set_slideshow_mode("fullscreen"))
        self.slideshow_mode_group.addAction(self.action_slideshow_fullscreen)
        self.slideshow_menu.addAction(self.action_slideshow_fullscreen)

        self.slideshow_button = HoverExpandSplitButton(
            self.action_slideshow,
            "slideshow_play",
            self.slideshow_menu,
            tooltip=self.tr("slideshow_mode_tooltip"),
            parent=self.toolbar,
        )
        toolbar_layout.addWidget(self.slideshow_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.update_slideshow_mode_actions()

        self.action_delete = QAction(self.tr('delete'), self)
        self.action_delete.triggered.connect(self.delete_current_image)
        self.action_delete.setEnabled(False)
        self.delete_button = HoverExpandButton(
            self.action_delete,
            "delete",
            danger_hover=True,
            parent=self.toolbar,
        )
        toolbar_layout.addWidget(self.delete_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.setup_metadata_search_controls()

        self.toolbar_center_spacer = QWidget(self.toolbar)
        self.toolbar_center_spacer.setObjectName("toolbar_center_spacer")
        self.toolbar_center_spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar_center_spacer.installEventFilter(self)
        center_layout = QHBoxLayout(self.toolbar_center_spacer)
        center_layout.setContentsMargins(10, 0, 10, 0)
        center_layout.setSpacing(0)

        self.toolbar_title_label = QLabel("", self.toolbar_center_spacer)
        self.toolbar_title_label.setObjectName("toolbar_title_label")
        self.toolbar_title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toolbar_title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.toolbar_title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        center_layout.addWidget(self.toolbar_title_label)
        toolbar_layout.addWidget(self.toolbar_center_spacer, 1)

        self.lang_action = QAction(self.tr('lang_btn'), self)
        self.lang_menu = QMenu(self)
        self.lang_menu.aboutToHide.connect(self._on_toolbar_popup_hidden)

        langs = [
            ('English', 'en'),
            ('简体中文', 'cn'),
            ('繁體中文', 'tc'),
            ('日本語', 'jp'),
            ('한국어', 'kr')
        ]

        for label, code in langs:
            action = QAction(label, self)
            action.triggered.connect(lambda checked, c=code: self.set_language(c))
            self.lang_menu.addAction(action)

        self.lang_button = HoverExpandButton(
            self.lang_action,
            "language",
            menu=self.lang_menu,
            parent=self.toolbar,
        )
        toolbar_layout.addWidget(self.lang_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.theme_action = QAction(self.tr('theme'), self)
        self.theme_action.triggered.connect(self.toggle_theme)
        self.theme_button = HoverExpandButton(
            self.theme_action,
            "theme_sun" if self.dark_mode else "theme_moon",
            parent=self.toolbar,
        )
        toolbar_layout.addWidget(self.theme_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.action_clear = QAction(self.tr('clear'), self)
        self.action_clear.triggered.connect(self.clear_all)
        self.action_clear.setEnabled(False)
        self.clear_button = HoverExpandButton(
            self.action_clear,
            "clear",
            danger_hover=True,
            parent=self.toolbar,
        )
        toolbar_layout.addWidget(self.clear_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.settings_action = QAction(self.tr('settings'), self)
        self.settings_action.triggered.connect(self.open_settings_dialog)
        self.settings_button = HoverExpandButton(
            self.settings_action,
            "settings",
            parent=self.toolbar,
        )
        toolbar_layout.addWidget(self.settings_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.toolbar_expand_buttons = [
            self.back_button,
            self.slideshow_button,
            self.delete_button,
            self.lang_button,
            self.theme_button,
            self.clear_button,
            self.settings_button,
        ]

        self.win_ctrl_separator = QFrame(self.titlebar_container)
        self.win_ctrl_separator.setObjectName("win_ctrl_separator")
        self.win_ctrl_separator.setFixedSize(1, 18)
        titlebar_layout.addWidget(self.win_ctrl_separator, 0, Qt.AlignmentFlag.AlignVCenter)

        self.win_ctrl_container = QWidget(self.titlebar_container)
        self.win_ctrl_container.setObjectName("win_ctrl_container")
        win_ctrl_layout = QHBoxLayout(self.win_ctrl_container)
        win_ctrl_layout.setContentsMargins(2, 0, 0, 0)
        win_ctrl_layout.setSpacing(2)

        self.btn_win_min = QToolButton(self.win_ctrl_container)
        self.btn_win_min.setObjectName("win_ctrl_btn")
        self.btn_win_min.setFixedSize(40, 34)
        self.btn_win_min.setIconSize(QSize(16, 16))
        self.btn_win_min.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_win_min.clicked.connect(self.showMinimized)
        win_ctrl_layout.addWidget(self.btn_win_min)

        self.btn_win_max = QToolButton(self.win_ctrl_container)
        self.btn_win_max.setObjectName("win_ctrl_btn")
        self.btn_win_max.setFixedSize(40, 34)
        self.btn_win_max.setIconSize(QSize(16, 16))
        self.btn_win_max.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_win_max.clicked.connect(self.toggle_maximize_restore)
        win_ctrl_layout.addWidget(self.btn_win_max)

        self.btn_win_close = QToolButton(self.win_ctrl_container)
        self.btn_win_close.setObjectName("win_close_btn")
        self.btn_win_close.setFixedSize(42, 34)
        self.btn_win_close.setIconSize(QSize(16, 16))
        self.btn_win_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_win_close.installEventFilter(self)
        self.btn_win_close.clicked.connect(self.close)
        win_ctrl_layout.addWidget(self.btn_win_close)

        titlebar_layout.addWidget(self.win_ctrl_container, 0, Qt.AlignmentFlag.AlignVCenter)
        self.update_window_control_icons()


    def setup_metadata_search_controls(self):
        self.search_container = QWidget(self.toolbar)
        self.search_container.setObjectName("metadata_search_container")
        search_layout = QHBoxLayout(self.search_container)
        search_layout.setContentsMargins(8, 0, 8, 0)
        search_layout.setSpacing(8)

        self.metadata_search_edit = QLineEdit(self.search_container)
        self.metadata_search_edit.setObjectName("metadata_search_edit")
        self.metadata_search_edit.setClearButtonEnabled(True)
        self.metadata_search_edit.setPlaceholderText(self.tr("search_placeholder"))
        self.metadata_search_edit.setFixedWidth(230)
        self.metadata_search_edit.textChanged.connect(self.schedule_metadata_filter)
        search_layout.addWidget(self.metadata_search_edit)

        self.filter_button = QToolButton(self.search_container)
        self.filter_button.setObjectName("metadata_filter_button")
        self.filter_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.filter_button.setIcon(create_toolbar_icon("filter", "#8FB7DD" if self.dark_mode else "#2C5D8A", size=18, dpr=max(2.0, self.devicePixelRatioF() or 2.0)))
        self.filter_button.setIconSize(QSize(18, 18))
        self.filter_button.setFixedSize(34, 34)
        self.filter_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.filter_menu = QMenu(self)
        self.filter_menu.setObjectName("metadata_filter_menu")
        self.filter_button.setMenu(self.filter_menu)
        self.filter_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        search_layout.addWidget(self.filter_button)

        self.result_count_label = QLabel("0 / 0", self.search_container)
        self.result_count_label.setObjectName("metadata_result_count")
        search_layout.addWidget(self.result_count_label)

        self.filter_panel = QWidget(self.filter_menu)
        self.filter_panel.setObjectName("metadata_filter_panel")
        filter_layout = QVBoxLayout(self.filter_panel)
        filter_layout.setContentsMargins(14, 12, 14, 12)
        filter_layout.setSpacing(8)

        self.model_filter_label = QLabel(self.tr("model"), self.filter_panel)
        self.model_filter_label.setObjectName("metadata_filter_label")
        filter_layout.addWidget(self.model_filter_label)

        self.model_filter_combo = QComboBox(self.filter_panel)
        self.model_filter_combo.setObjectName("metadata_filter_combo")
        self.model_filter_combo.setMinimumWidth(240)
        self.model_filter_combo.currentIndexChanged.connect(self.apply_metadata_filters)
        filter_layout.addWidget(self.model_filter_combo)

        self.lora_filter_label = QLabel(self.tr("lora"), self.filter_panel)
        self.lora_filter_label.setObjectName("metadata_filter_label")
        filter_layout.addWidget(self.lora_filter_label)

        self.lora_filter_combo = QComboBox(self.filter_panel)
        self.lora_filter_combo.setObjectName("metadata_filter_combo")
        self.lora_filter_combo.setMinimumWidth(240)
        self.lora_filter_combo.currentIndexChanged.connect(self.apply_metadata_filters)
        filter_layout.addWidget(self.lora_filter_combo)

        self.metadata_status_label = QLabel(self.tr("metadata_status"), self.filter_panel)
        self.metadata_status_label.setObjectName("metadata_filter_label")
        filter_layout.addWidget(self.metadata_status_label)

        self.metadata_status_combo = QComboBox(self.filter_panel)
        self.metadata_status_combo.setObjectName("metadata_filter_combo")
        self.metadata_status_combo.setMinimumWidth(240)
        self.metadata_status_combo.currentIndexChanged.connect(self.apply_metadata_filters)
        filter_layout.addWidget(self.metadata_status_combo)

        self.clear_filters_btn = QPushButton(self.tr("clear_filters"), self.filter_panel)
        self.clear_filters_btn.setObjectName("metadata_clear_btn")
        self.clear_filters_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_filters_btn.clicked.connect(self.clear_metadata_filters)
        filter_layout.addWidget(self.clear_filters_btn)

        filter_action = QWidgetAction(self.filter_menu)
        filter_action.setDefaultWidget(self.filter_panel)
        self.filter_menu.addAction(filter_action)

        self.search_container.setFixedWidth(370)
        self.search_container.setFixedHeight(38)
        self.rebuild_metadata_filter_options()
        self.update_metadata_search_visibility()


    def metadata_filters_active(self):
        if not hasattr(self, "metadata_search_edit"):
            return False
        return bool(
            self.metadata_search_edit.text().strip()
            or self.model_filter_combo.currentData()
            or self.lora_filter_combo.currentData()
            or (self.metadata_status_combo.currentData() not in (None, "all"))
        )

    def schedule_metadata_filter(self):
        if getattr(self, "_updating_filter_widgets", False):
            return
        self._metadata_search_debounce_timer.start(220)

    def _combo_current_data(self, combo):
        value = combo.currentData()
        return "" if value is None else value

    def _set_combo_values(self, combo, all_label, values, selected):
        combo.clear()
        combo.addItem(all_label, "")
        for value in values:
            combo.addItem(value, value)
        index = combo.findData(selected)
        if index >= 0:
            combo.setCurrentIndex(index)
            return selected
        combo.setCurrentIndex(0)
        return ""

    def rebuild_metadata_filter_options(self):
        if not hasattr(self, "model_filter_combo"):
            return
        self._updating_filter_widgets = True
        try:
            current_model = self._combo_current_data(self.model_filter_combo)
            current_lora = self._combo_current_data(self.lora_filter_combo)
            current_status = self._combo_current_data(self.metadata_status_combo) or "all"
            query = self.metadata_search_edit.text() if hasattr(self, "metadata_search_edit") else ""

            model_values = self.metadata_search_index.available_models(
                self._all_loaded_file_list,
                query=query,
                lora=current_lora,
                metadata_status=current_status,
            )
            current_model = self._set_combo_values(
                self.model_filter_combo,
                self.tr("filter_model_all"),
                model_values,
                current_model,
            )

            lora_values = self.metadata_search_index.available_loras(
                self._all_loaded_file_list,
                query=query,
                model=current_model,
                metadata_status=current_status,
            )
            current_lora = self._set_combo_values(
                self.lora_filter_combo,
                self.tr("filter_lora_all"),
                lora_values,
                current_lora,
            )

            model_values = self.metadata_search_index.available_models(
                self._all_loaded_file_list,
                query=query,
                lora=current_lora,
                metadata_status=current_status,
            )
            self._set_combo_values(
                self.model_filter_combo,
                self.tr("filter_model_all"),
                model_values,
                current_model,
            )

            self.metadata_status_combo.clear()
            self.metadata_status_combo.addItem(self.tr("filter_metadata_all"), "all")
            self.metadata_status_combo.addItem(self.tr("filter_metadata_with"), "with")
            self.metadata_status_combo.addItem(self.tr("filter_metadata_without"), "without")
            status_index = self.metadata_status_combo.findData(current_status)
            self.metadata_status_combo.setCurrentIndex(status_index if status_index >= 0 else 0)
        finally:
            self._updating_filter_widgets = False
        self.update_metadata_result_count()

    def clear_metadata_filters(self):
        if not hasattr(self, "metadata_search_edit"):
            return
        self._updating_filter_widgets = True
        try:
            self.metadata_search_edit.clear()
            self.model_filter_combo.setCurrentIndex(0)
            self.lora_filter_combo.setCurrentIndex(0)
            self.metadata_status_combo.setCurrentIndex(0)
        finally:
            self._updating_filter_widgets = False
        self.apply_metadata_filters()

    def update_metadata_result_count(self):
        if hasattr(self, "result_count_label"):
            self.result_count_label.setText(f"{len(self.current_file_list)} / {len(self._all_loaded_file_list)}")

    def update_metadata_indexing_status(self):
        if not hasattr(self, "metadata_search_edit"):
            return
        total = len(getattr(self, "_metadata_index_paths", []))
        current = min(getattr(self, "_metadata_index_pos", 0), total)
        indexing = total > 0 and current < total
        if indexing:
            percent = int((current / total) * 100) if total else 0
            placeholder = self.tr("metadata_indexing_placeholder").format(percent)
        else:
            placeholder = self.tr("search_placeholder")
        self.metadata_search_edit.setPlaceholderText(placeholder)

    def metadata_highlight_terms(self):
        if not hasattr(self, "metadata_search_edit"):
            return []
        terms = []
        query = self.metadata_search_edit.text().strip()
        model = self._combo_current_data(self.model_filter_combo)
        lora = self._combo_current_data(self.lora_filter_combo)
        if query:
            terms.append(query)
        if model:
            terms.append(model)
        if lora:
            terms.append(lora)
        return terms

    def _toolbar_center_bounds(self) -> tuple[int, int]:
        if hasattr(self, "toolbar_center_spacer") and self.toolbar_center_spacer.width() > 0:
            rect = self.toolbar_center_spacer.geometry()
            return rect.left(), rect.right()
        if not hasattr(self, "toolbar"):
            return 0, 0
        return 16, max(16, self.toolbar.width() - 16)

    def update_toolbar_overlays(self):
        self.update_metadata_search_visibility()
        self.update_toolbar_title()

    def update_toolbar_title(self):
        if not hasattr(self, "toolbar_title_label") or not hasattr(self, "toolbar"):
            return
        search_visible = hasattr(self, "search_container") and self.search_container.isVisible()
        if search_visible:
            self.toolbar_title_label.hide()
            return

        text = ""
        if hasattr(self, "stacked_widget") and self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            name = os.path.basename(self.current_image_path)
            if 0 <= self.current_index < len(self.current_file_list):
                text = f"{name}  ·  {self.current_index + 1} / {len(self.current_file_list)}"
            else:
                text = name
        elif self.current_loaded_folder and self._all_loaded_file_list:
            text = os.path.basename(self.current_loaded_folder.rstrip("\\/")) or self.current_loaded_folder
        else:
            text = self.tr("title")

        avail_w = self.toolbar_center_spacer.width() - 20 if hasattr(self, "toolbar_center_spacer") else 0
        if avail_w >= 60:
            metrics = QFontMetrics(self.toolbar_title_label.font())
            elided = metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, avail_w)
            self.toolbar_title_label.setText(elided)
            self.toolbar_title_label.show()
        else:
            self.toolbar_title_label.setText(text)
            self.toolbar_title_label.setVisible(avail_w > 0)

    def update_metadata_search_visibility(self):
        if not hasattr(self, "search_container"):
            return
        left_bound, right_bound = self._toolbar_center_bounds()
        avail_w = right_bound - left_bound
        search_w = self.search_container.width() or self.search_container.sizeHint().width() or 370
        visible = (
            bool(self._all_loaded_file_list)
            and hasattr(self, "stacked_widget")
            and self.stacked_widget.currentIndex() == 0
            and avail_w >= search_w
        )
        self.search_container.setVisible(visible)
        self.search_container.setEnabled(visible)
        if hasattr(self, "filter_menu") and not visible:
            self.filter_menu.hide()
        if visible:
            self.position_metadata_search_controls()
        self.update_toolbar_title()

    def position_metadata_search_controls(self):
        if not hasattr(self, "search_container") or not hasattr(self, "toolbar"):
            return
        width = self.search_container.width() or self.search_container.sizeHint().width()
        height = self.search_container.height() or self.search_container.sizeHint().height()
        left_bound, right_bound = self._toolbar_center_bounds()
        ideal_x = (left_bound + right_bound - width) // 2
        if right_bound - left_bound >= width:
            x = max(left_bound, min(ideal_x, right_bound - width))
        else:
            x = max(0, ideal_x)
        y = max(0, (self.toolbar.height() - height) // 2)
        self.search_container.move(x, y)
        self.search_container.raise_()

    def apply_metadata_filters(self, *args):
        if getattr(self, "_updating_filter_widgets", False):
            return
        if not hasattr(self, "list_widget"):
            return

        self.rebuild_metadata_filter_options()

        current_path = None
        cur_item = self.list_widget.currentItem()
        if cur_item:
            current_path = cur_item.data(Qt.ItemDataRole.UserRole)
        elif self.current_image_path:
            current_path = self.current_image_path

        query = self.metadata_search_edit.text() if hasattr(self, "metadata_search_edit") else ""
        model = self._combo_current_data(self.model_filter_combo) if hasattr(self, "model_filter_combo") else ""
        lora = self._combo_current_data(self.lora_filter_combo) if hasattr(self, "lora_filter_combo") else ""
        status = self._combo_current_data(self.metadata_status_combo) if hasattr(self, "metadata_status_combo") else "all"
        self.list_widget.set_highlight_query(query)

        self.capture_grid_restore_anchor()
        self.current_file_list = self.metadata_search_index.filter(
            self._all_loaded_file_list,
            query=query,
            model=model,
            lora=lora,
            metadata_status=status or "all",
        )

        if current_path in self.current_file_list:
            self._pending_restore_path = current_path
            self.current_index = self.current_file_list.index(current_path)
        elif self.current_file_list:
            self._pending_restore_path = self.current_file_list[0]
            self.current_index = 0
        else:
            self._pending_restore_path = None
            self.current_index = -1

        self.cancel_thumbnail_loading()
        self.list_widget.clear()
        self._grid_items_by_path = {}
        self._blank_thumbnail_icon = QIcon()
        self.set_grid_placeholder_state(not bool(self.current_file_list))
        self.update_metadata_result_count()
        self.update_fab_visibility()
        self.update_metadata_search_visibility()
        if hasattr(self, "btn_prev"):
            self.update_nav_buttons()
        self.update_action_states()

        if not self.current_file_list:
            self.hide_toast()
            return

        self._populate_grid_placeholders()
        QTimer.singleShot(0, self.update_grid_for_width)
        if self.current_index >= 0:
            self._select_grid_index(self.current_index, scroll=False)
        self._suppress_thumbnail_toast = True
        self.start_thumbnail_loader()
        if self._loading_in_progress and not self._suppress_thumbnail_toast:
            self.show_toast(self.tr("loading"), duration=0)
        else:
            self.hide_toast()

    def reset_metadata_search_index(self, paths):
        self._metadata_index_request_id += 1
        self._metadata_index_timer.stop()
        self._metadata_index_paths = [os.path.normpath(path) for path in paths]
        self._metadata_index_pos = 0
        self.metadata_search_index.reset(self._metadata_index_paths)
        self.rebuild_metadata_filter_options()
        self.update_metadata_result_count()
        self.update_metadata_indexing_status()
        self.update_metadata_search_visibility()
        if self._metadata_index_paths:
            self._metadata_index_timer.start(120)
        else:
            self.update_metadata_indexing_status()

    def _metadata_index_step(self):
        request_id = self._metadata_index_request_id
        if not self._metadata_index_paths:
            return

        processed = 0
        changed = False
        while self._metadata_index_pos < len(self._metadata_index_paths) and processed < 2:
            if request_id != self._metadata_index_request_id:
                return
            path = self._metadata_index_paths[self._metadata_index_pos]
            self._metadata_index_pos += 1
            processed += 1
            if not os.path.exists(path) or self.metadata_search_index.has_full_record(path):
                continue
            try:
                metadata = self._load_detail_metadata(path)
                self.metadata_search_index.update_from_metadata(path, metadata)
                changed = True
            except Exception:
                self.metadata_search_index.update_from_metadata(path, {})
                changed = True

        if changed:
            self.rebuild_metadata_filter_options()
            if self.metadata_filters_active():
                if self._metadata_index_pos >= len(self._metadata_index_paths) or self._metadata_index_pos % 24 == 0:
                    self.apply_metadata_filters()
                else:
                    self._metadata_search_debounce_timer.start(300)
            else:
                self.update_metadata_result_count()

        if self._metadata_index_pos < len(self._metadata_index_paths):
            self.update_metadata_indexing_status()
            self._metadata_index_timer.start(30)
        else:
            self.update_metadata_indexing_status()


    # ---------- Grid View ----------
    def setup_grid_view(self):
        self.grid_page = QWidget()
        layout = QVBoxLayout(self.grid_page)
        layout.setContentsMargins(16, 16, 16, 0)
        layout.setSpacing(0)

        self.grid_body_stack = QStackedWidget(self.grid_page)
        layout.addWidget(self.grid_body_stack)

        self.empty_page = QWidget(self.grid_body_stack)
        empty_page_layout = QVBoxLayout(self.empty_page)
        empty_page_layout.setContentsMargins(24, 24, 24, 40)
        empty_page_layout.setSpacing(0)
        empty_page_layout.addStretch(1)

        self.empty_state_container = QWidget(self.empty_page)
        self.empty_state_container.setMaximumWidth(1200)
        self.empty_state_layout = QVBoxLayout(self.empty_state_container)
        self.empty_state_layout.setContentsMargins(0, 0, 0, 0)
        self.empty_state_layout.setSpacing(18)

        self.hint_label = QLabel(self.tr('drag_hint'))
        self.hint_label.setObjectName("empty_hint_label")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setWordWrap(True)
        self.hint_label.setTextFormat(Qt.TextFormat.PlainText)
        self.hint_label.setMinimumHeight(64)
        self.hint_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.empty_state_layout.addWidget(self.hint_label)

        self.empty_subhint_label = QLabel("Drag is the fastest way to start", self.empty_state_container)
        self.empty_subhint_label.setObjectName("empty_subhint_label")
        self.empty_subhint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state_layout.addWidget(self.empty_subhint_label)

        self.empty_button_row = QWidget(self.empty_state_container)
        button_row_layout = QHBoxLayout(self.empty_button_row)
        button_row_layout.setContentsMargins(0, 10, 0, 0)
        button_row_layout.setSpacing(22)

        self.empty_open_file_btn = QPushButton(self.empty_button_row)
        self.empty_open_file_btn.setObjectName("empty_action_btn")
        self.empty_open_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.empty_open_file_btn.setIcon(self.action_file.icon())
        self.empty_open_file_btn.setIconSize(QSize(18, 18))
        self.empty_open_file_btn.clicked.connect(self.open_files_dialog)
        button_row_layout.addWidget(self.empty_open_file_btn)

        self.empty_open_folder_btn = QPushButton(self.empty_button_row)
        self.empty_open_folder_btn.setObjectName("empty_action_btn")
        self.empty_open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.empty_open_folder_btn.setIcon(self.action_folder.icon())
        self.empty_open_folder_btn.setIconSize(QSize(18, 18))
        self.empty_open_folder_btn.clicked.connect(self.open_folder_dialog)
        button_row_layout.addWidget(self.empty_open_folder_btn)

        self.empty_state_layout.addWidget(self.empty_button_row, 0, Qt.AlignmentFlag.AlignHCenter)

        self.recent_folders_widget = RecentFoldersWidget(self.empty_state_container)
        self.recent_folders_widget.folder_clicked.connect(self.open_recent_folder)
        self.recent_folders_widget.folder_removed.connect(self.remove_recent_folder)
        self.recent_folders_widget.clear_requested.connect(self.clear_recent_folders)
        self.empty_state_layout.addWidget(self.recent_folders_widget, 0, Qt.AlignmentFlag.AlignHCenter)
        self.update_recent_folders_ui()

        empty_page_layout.addWidget(self.empty_state_container, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_page_layout.addStretch(1)
        self.grid_body_stack.addWidget(self.empty_page)

        self.list_page = QWidget(self.grid_body_stack)
        list_page_layout = QVBoxLayout(self.list_page)
        list_page_layout.setContentsMargins(0, 0, 0, 0)
        list_page_layout.setSpacing(0)

        self.list_widget = GridListWidget()
        self.list_widget.setViewMode(QListWidget.ViewMode.IconMode)
        self.list_widget.setIconSize(QSize(220, 220))
        self.list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list_widget.setSpacing(3)
        self.list_widget.setUniformItemSizes(True)
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.setGridSize(QSize(self.grid_item_min_width, self.grid_item_height))
        self.list_widget.setWordWrap(False)
        self.list_widget.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.list_widget.itemDoubleClicked.connect(self.on_thumbnail_clicked)
        self.list_widget.currentItemChanged.connect(self.on_grid_current_item_changed)
        self.list_widget.itemSelectionChanged.connect(self.update_action_states)
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self.show_grid_context_menu)
        list_page_layout.addWidget(self.list_widget)
        self.grid_body_stack.addWidget(self.list_page)
        self.grid_body_stack.setCurrentWidget(self.empty_page)
        self.stacked_widget.addWidget(self.grid_page)

        self.fab_container = QFrame(self.grid_page)
        self.fab_container.setObjectName("fab_container")
        self.fab_layout = QVBoxLayout(self.fab_container)
        self.fab_layout.setContentsMargins(3, 3, 3, 3)
        self.fab_layout.setSpacing(3)

        self.sort_fab = QToolButton(self.fab_container)
        self.sort_fab.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.sort_fab.setText("")
        self.sort_fab.setToolTip(self.tr('sort'))
        self.sort_fab.setFixedSize(32, 32)
        self.sort_fab.setIconSize(QSize(18, 18))
        self.sort_fab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sort_fab.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.sort_fab.setObjectName("fab_btn")

        self.refresh_fab = QToolButton(self.fab_container)
        self.refresh_fab.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.refresh_fab.setText("")
        self.refresh_fab.setToolTip(self.tr('refresh'))
        self.refresh_fab.setFixedSize(32, 32)
        self.refresh_fab.setIconSize(QSize(18, 18))
        self.refresh_fab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_fab.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.refresh_fab.setObjectName("fab_btn")
        self.refresh_fab.clicked.connect(self.refresh_folder)

        self.fab_layout.addWidget(self.sort_fab)
        self.fab_separator = QFrame(self.fab_container)
        self.fab_separator.setFixedHeight(1)
        self.fab_separator.setObjectName("fab_separator")
        self.fab_layout.addWidget(self.fab_separator)
        self.fab_layout.addWidget(self.refresh_fab)
        self.fab_container.hide()

        self.sort_menu = QMenu(self)
        self.sort_group = QActionGroup(self)
        self.sort_name_action = QAction(self.tr('sort_name'), self, checkable=True)
        self.sort_mtime_action = QAction(self.tr('sort_mtime'), self, checkable=True)
        self.sort_group.addAction(self.sort_name_action)
        self.sort_group.addAction(self.sort_mtime_action)

        if self.sort_mode == "mtime":
            self.sort_mtime_action.setChecked(True)
        else:
            self.sort_name_action.setChecked(True)

        self.sort_name_action.triggered.connect(lambda: self.set_sort_mode("name_natural"))
        self.sort_mtime_action.triggered.connect(lambda: self.set_sort_mode("mtime"))
        self.sort_menu.addAction(self.sort_name_action)
        self.sort_menu.addAction(self.sort_mtime_action)

        import time
        self._sort_menu_last_hide_time = 0.0
        self.sort_menu.aboutToHide.connect(lambda: setattr(self, '_sort_menu_last_hide_time', time.time()))
        self.sort_fab.clicked.connect(self.show_sort_menu)
        self.fab_container.hide()

        QTimer.singleShot(0, self.update_grid_for_width)
        QTimer.singleShot(0, self.position_sort_fab)



    def _load_recent_folders(self) -> list[str]:
        raw = self.settings.value("recent_folders", "[]", type=str)
        try:
            items = json.loads(raw) if raw else []
        except Exception:
            items = []
        if not isinstance(items, list):
            return []
        cleaned = []
        seen = set()
        for item in items:
            if not isinstance(item, str) or not item.strip():
                continue
            norm = os.path.normpath(item.strip())
            key = os.path.normcase(norm)
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(norm)
            if len(cleaned) >= self._recent_folders_limit:
                break
        return cleaned

    def _save_recent_folders(self):
        try:
            self.settings.setValue("recent_folders", json.dumps(self.recent_folders, ensure_ascii=False))
        except Exception:
            pass

    def record_recent_folder(self, folder_path: str):
        if not folder_path or not os.path.isdir(folder_path):
            return
        norm = os.path.normpath(folder_path)
        key = os.path.normcase(norm)
        updated = [norm]
        for existing in self.recent_folders:
            if os.path.normcase(os.path.normpath(existing)) != key:
                updated.append(existing)
            if len(updated) >= self._recent_folders_limit:
                break
        self.recent_folders = updated
        self._save_recent_folders()
        self.update_recent_folders_ui()

    def remove_recent_folder(self, folder_path: str):
        key = os.path.normcase(os.path.normpath(folder_path))
        self.recent_folders = [
            p for p in self.recent_folders if os.path.normcase(os.path.normpath(p)) != key
        ]
        self._save_recent_folders()
        self.update_recent_folders_ui()

    def clear_recent_folders(self):
        self.recent_folders = []
        self._save_recent_folders()
        self.update_recent_folders_ui()

    def open_recent_folder(self, folder_path: str):
        if not folder_path or not os.path.isdir(folder_path):
            self.remove_recent_folder(folder_path)
            self.show_toast(self.tr("recent_folder_missing"))
            return
        self.load_from_folder_path(folder_path)

    def update_recent_folders_ui(self):
        if not hasattr(self, "recent_folders_widget"):
            return
        self.recent_folders_widget.set_texts(
            self.tr("recent_folders"),
            self.tr("recent_folders_clear"),
            self.tr("recent_folder_remove"),
        )
        self.recent_folders_widget.set_folders(self.recent_folders)
        showing_search_empty = self.metadata_filters_active() and bool(self._all_loaded_file_list) and not bool(self.current_file_list)
        self.recent_folders_widget.setVisible(bool(self.recent_folders) and not showing_search_empty)

    def set_grid_placeholder_state(self, show_empty: bool):
        if not hasattr(self, 'grid_body_stack'):
            return
        if show_empty and self.metadata_filters_active() and self._all_loaded_file_list:
            self.hint_label.setText(self.tr("search_no_results"))
            self.hint_label.setWordWrap(False)
            self.hint_label.setMinimumHeight(44)
            self.empty_state_layout.setSpacing(14)
            self.empty_subhint_label.setText(self.tr("search_no_results_hint"))
            self.empty_button_row.hide()
            if hasattr(self, 'recent_folders_widget'):
                self.recent_folders_widget.hide()
        else:
            self.hint_label.setText(self.tr("drag_hint"))
            self.hint_label.setWordWrap(True)
            self.hint_label.setMinimumHeight(64)
            self.empty_state_layout.setSpacing(18)
            if hasattr(self, 'empty_subhint_label'):
                subhint_map = {
                    'en': '✨ Drag is the fastest way to start ✨',
                    'cn': '✨ 拖拽是最快的开始方式 ✨',
                    'tc': '✨ 拖曳是最快的開始方式 ✨',
                    'jp': '✨ ドラッグ操作が最も素早く始められます ✨',
                    'kr': '✨ 드래그가 가장 빠른 시작 방법입니다 ✨',
                }
                self.empty_subhint_label.setText(subhint_map.get(self.lang, subhint_map['en']))
            self.empty_button_row.show()
            if hasattr(self, 'recent_folders_widget'):
                self.recent_folders_widget.setVisible(bool(self.recent_folders))
        self.grid_body_stack.setCurrentWidget(self.empty_page if show_empty else self.list_page)




    # ---------- Detail View ----------

    def setup_detail_view(self):
        self.detail_page = QWidget()
        layout = QVBoxLayout(self.detail_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(1)

        self.image_container = QWidget()
        self.image_container.setMouseTracking(True)
        img_layout = QHBoxLayout(self.image_container)
        img_layout.setContentsMargins(0, 0, 0, 0)
        img_layout.setSpacing(0)

        self.image_scroll = ImageScrollArea(owner=self)
        self.image_scroll.setWidgetResizable(False)
        self.image_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.image_scroll.setMouseTracking(True)
        self.image_scroll.viewport().setMouseTracking(True)
        self.image_label = QLabel("")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMouseTracking(True)
        self.image_label.installEventFilter(self.image_scroll)
        self.image_scroll.viewport().installEventFilter(self.image_scroll)
        self.image_label.installEventFilter(self)
        self.image_label.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.image_label.customContextMenuRequested.connect(self.show_detail_context_menu_from_image)
        self.image_scroll.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.image_scroll.customContextMenuRequested.connect(self.show_detail_context_menu_from_scroll)
        self.image_scroll.setWidget(self.image_label)
        self.zoom_overview = ZoomOverview(self.image_scroll.viewport())
        self.zoom_overview.raise_()
        self.image_scroll.horizontalScrollBar().valueChanged.connect(self.update_zoom_overview)
        self.image_scroll.verticalScrollBar().valueChanged.connect(self.update_zoom_overview)
        img_layout.addWidget(self.image_scroll)

        self.detail_nav_hide_timer = QTimer(self)
        self.detail_nav_hide_timer.setSingleShot(True)
        self.detail_nav_hide_timer.timeout.connect(self.hide_detail_nav_buttons)
        self.detail_nav_hovering_button = False
        self.btn_prev = self.create_detail_nav_button("prev")
        self.btn_next = self.create_detail_nav_button("next")
        self.update_detail_nav_button_style()
        self.btn_prev.clicked.connect(self.show_prev_image)
        self.btn_next.clicked.connect(self.show_next_image)
        self.btn_metadata_toggle = self.create_metadata_toggle_button()
        self.btn_metadata_toggle.clicked.connect(self.toggle_metadata_panel)
        self.update_metadata_toggle_button_style()
        for widget in (
            self.image_container,
            self.image_scroll,
            self.image_scroll.viewport(),
            self.btn_prev,
            self.btn_next,
            self.btn_metadata_toggle,
        ):
            widget.installEventFilter(self)
        self.hide_detail_nav_buttons()

        self.splitter.addWidget(self.image_container)

        self.info_scroll = QScrollArea()
        self.info_scroll.setObjectName("metadata_scroll")
        self.info_scroll.setWidgetResizable(True)
        self.info_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.info_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.info_scroll.setMinimumWidth(300)
        self.metadata_panel = MetadataPanel(
            self.tr,
            self.copy_to_clipboard,
            self.info_scroll,
            close_callback=lambda: self.set_metadata_panel_visible(False),
        )
        self.info_scroll.setWidget(self.metadata_panel)
        self.splitter.addWidget(self.info_scroll)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(0, 5)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.splitterMoved.connect(lambda *_: self.refresh_metadata_text_layouts())
        self.info_scroll.setVisible(self.metadata_panel_visible)
        self.splitter.setHandleWidth(1 if self.metadata_panel_visible else 0)
        layout.addWidget(self.splitter, 1)

        self.detail_status_bar = DetailStatusBar(self.detail_page)
        self.detail_status_bar.zoom_changed.connect(self.set_zoom_factor_from_bar)
        self.detail_status_bar.zoom_step_requested.connect(self.step_zoom_from_bar)
        self.detail_status_bar.zoom_fit_requested.connect(self.reset_zoom_to_fit)
        self.detail_status_bar.rotate_requested.connect(self.rotate_current_image)
        layout.addWidget(self.detail_status_bar)

        self.stacked_widget.addWidget(self.detail_page)
        QTimer.singleShot(0, self.update_detail_splitter_sizes)

    # ---------- Shortcuts ----------
    def setup_shortcuts(self):
        # Left/right keys: previous/next image, disabled by default.
        self.shortcut_prev = QShortcut(QKeySequence(Qt.Key.Key_Left), self)
        self.shortcut_prev.activated.connect(self._shortcut_prev)
        self.shortcut_prev.setEnabled(False)

        self.shortcut_next = QShortcut(QKeySequence(Qt.Key.Key_Right), self)
        self.shortcut_next.activated.connect(self._shortcut_next)
        self.shortcut_next.setEnabled(False)

        self.shortcut_space = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self.shortcut_space.activated.connect(self.toggle_slideshow)

        # Enter: toggle between grid and detail views.
        self.shortcut_enter = QShortcut(QKeySequence(Qt.Key.Key_Return), self)
        self.shortcut_enter.activated.connect(self._shortcut_enter)

        self.shortcut_enter2 = QShortcut(QKeySequence(Qt.Key.Key_Enter), self)
        self.shortcut_enter2.activated.connect(self._shortcut_enter)

        # Delete: remove the current image in detail view or selected images in grid view.
        self.shortcut_delete = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        self.shortcut_delete.activated.connect(self.delete_current_image)

        # I: toggle collapsible metadata panel in detail view.
        self.shortcut_metadata = QShortcut(QKeySequence(Qt.Key.Key_I), self)
        self.shortcut_metadata.activated.connect(self._shortcut_toggle_metadata)

        # Escape: collapse metadata panel first, then return to grid view.
        self.shortcut_escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.shortcut_escape.activated.connect(self._shortcut_escape)

        # Ctrl+C / Ctrl+Shift+C: copy current image / file path(s).
        self.shortcut_copy_image = QShortcut(QKeySequence("Ctrl+C"), self)
        self.shortcut_copy_image.activated.connect(self._shortcut_copy_image)

        self.shortcut_copy_path = QShortcut(QKeySequence("Ctrl+Shift+C"), self)
        self.shortcut_copy_path.activated.connect(self._shortcut_copy_path)

        # R / Shift+R: rotate current detail view 90 deg CW / CCW.
        self.shortcut_rotate_right = QShortcut(QKeySequence(Qt.Key.Key_R), self)
        self.shortcut_rotate_right.activated.connect(self._shortcut_rotate_right)

        self.shortcut_rotate_left = QShortcut(QKeySequence("Shift+R"), self)
        self.shortcut_rotate_left.activated.connect(self._shortcut_rotate_left)

    def _shortcut_copy_image(self):
        focused = QApplication.focusWidget()
        if isinstance(focused, QLineEdit) and focused.hasSelectedText():
            focused.copy()
            return
        if isinstance(focused, (QTextEdit, QPlainTextEdit)) and focused.textCursor().hasSelection():
            focused.copy()
            return
        if self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            self.copy_image_to_clipboard(self.current_image_path)
        elif self.stacked_widget.currentIndex() == 0:
            selected = [it.data(Qt.ItemDataRole.UserRole) for it in self.list_widget.selectedItems()]
            paths = self.valid_export_image_paths(selected)
            if len(paths) == 1:
                self.copy_image_to_clipboard(paths[0])

    def _shortcut_copy_path(self):
        if isinstance(QApplication.focusWidget(), QLineEdit):
            return
        if self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            self.copy_paths_to_clipboard([self.current_image_path])
        elif self.stacked_widget.currentIndex() == 0:
            selected = [it.data(Qt.ItemDataRole.UserRole) for it in self.list_widget.selectedItems()]
            paths = self.valid_export_image_paths(selected)
            if paths:
                self.copy_paths_to_clipboard(paths)

    def _shortcut_rotate_right(self):
        if isinstance(QApplication.focusWidget(), QLineEdit):
            return
        if self.stacked_widget.currentIndex() == 1 and self.has_zoomable_image():
            self.rotate_current_image(90)

    def _shortcut_rotate_left(self):
        if isinstance(QApplication.focusWidget(), QLineEdit):
            return
        if self.stacked_widget.currentIndex() == 1 and self.has_zoomable_image():
            self.rotate_current_image(-90)

    def _shortcut_toggle_metadata(self):
        if isinstance(QApplication.focusWidget(), QLineEdit):
            return
        if self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            self.toggle_metadata_panel()

    def _shortcut_escape(self):
        if isinstance(QApplication.focusWidget(), QLineEdit):
            QApplication.focusWidget().clearFocus()
            return
        if self.stacked_widget.currentIndex() == 1:
            if self.metadata_panel_visible:
                self.set_metadata_panel_visible(False)
            elif self.current_file_list:
                self.show_grid()

    def _shortcut_prev(self):
        if self.stacked_widget.currentIndex() == 1:
            self.show_prev_image()

    def _shortcut_next(self):
        if self.stacked_widget.currentIndex() == 1:
            self.show_next_image()

    def create_detail_nav_button(self, direction: str) -> FloatingCircleButton:
        button = FloatingCircleButton(direction, diameter=50, parent=self.image_container)
        button.set_opacity_immediate(0.0)
        button.hide()
        return button

    def update_detail_nav_button_style(self):
        if not hasattr(self, "btn_prev"):
            return
        self.btn_prev.set_theme(self.dark_mode)
        self.btn_next.set_theme(self.dark_mode)

    def create_metadata_toggle_button(self) -> FloatingCircleButton:
        button = FloatingCircleButton("metadata", diameter=40, parent=self.image_container)
        button.set_opacity_immediate(0.55)
        return button

    def update_metadata_toggle_button_style(self):
        if not hasattr(self, "btn_metadata_toggle"):
            return
        expanded = self.metadata_panel_visible
        self.btn_metadata_toggle.set_theme(self.dark_mode, active=expanded)
        self.btn_metadata_toggle.setToolTip(
            self.tr("metadata_toggle_hide") if expanded else self.tr("metadata_toggle_show")
        )

    def _animate_metadata_toggle_opacity(self, target: float):
        if not hasattr(self, "btn_metadata_toggle"):
            return
        self.btn_metadata_toggle.animate_opacity(target)

    def toggle_metadata_panel(self):
        self.set_metadata_panel_visible(not self.metadata_panel_visible)

    def set_metadata_panel_visible(self, visible: bool, refit: bool = True):
        visible = bool(visible)
        changed = (visible != self.metadata_panel_visible)
        self.metadata_panel_visible = visible

        if hasattr(self, "info_scroll"):
            self.info_scroll.setVisible(visible)
        if hasattr(self, "splitter"):
            self.splitter.setHandleWidth(1 if visible else 0)

        self.update_metadata_toggle_button_style()
        if hasattr(self, "btn_metadata_toggle"):
            self._animate_metadata_toggle_opacity(1.0 if self._metadata_toggle_hovering else (0.85 if visible else 0.50))

        if visible and self.current_image_path:
            if self._rendered_metadata_path != self.current_image_path:
                self._populate_detail_metadata(self.current_image_path)
            QTimer.singleShot(0, self.update_detail_splitter_sizes)

        if refit and changed and self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            QTimer.singleShot(0, self._refit_after_metadata_toggle)
        else:
            QTimer.singleShot(0, self.position_detail_nav_buttons)

    def _refit_after_metadata_toggle(self):
        self.position_detail_nav_buttons()
        if not self.current_image_path or self.stacked_widget.currentIndex() != 1:
            return
        if self.zoom_factor <= 1.001:
            self.display_image_fit(self.current_image_path)
        else:
            self.reapply_current_zoom()
        if self.metadata_panel_visible:
            self.refresh_metadata_text_layouts()

    def _populate_detail_metadata(self, path: str):
        try:
            metadata = self._load_detail_metadata(path)
            self.metadata_search_index.update_from_metadata(path, metadata)
            self.rebuild_metadata_filter_options()
            self.metadata_panel.set_metadata(metadata)
            self.metadata_panel.set_search_highlight(self.metadata_highlight_terms())
            self._rendered_metadata_path = path
            if self.metadata_panel_visible:
                self.refresh_metadata_text_layouts()
        except Exception:
            self.metadata_panel.clear_metadata()
            self._rendered_metadata_path = None

    def position_detail_nav_buttons(self):
        if not hasattr(self, "btn_prev"):
            return
        margin = 22
        y = max(0, (self.image_container.height() - self.btn_prev.height()) // 2)
        self.btn_prev.move(margin, y)
        self.btn_next.move(max(margin, self.image_container.width() - self.btn_next.width() - margin), y)
        self.btn_prev.raise_()
        self.btn_next.raise_()
        if hasattr(self, "btn_metadata_toggle"):
            toggle_x = max(margin, self.image_container.width() - self.btn_metadata_toggle.width() - 20)
            self.btn_metadata_toggle.move(toggle_x, 18)
            self.btn_metadata_toggle.raise_()

    def show_detail_nav_buttons(self):
        if not hasattr(self, "btn_prev") or self.stacked_widget.currentIndex() != 1:
            return
        self.position_detail_nav_buttons()
        can_prev = self.current_index > 0
        can_next = self.current_index < len(self.current_file_list) - 1
        self.btn_prev.setEnabled(can_prev)
        self.btn_next.setEnabled(can_next)
        self.btn_prev.setVisible(can_prev)
        self.btn_next.setVisible(can_next)
        for button, visible in ((self.btn_prev, can_prev), (self.btn_next, can_next)):
            if visible:
                if button.get_button_opacity() < 0.01:
                    button.set_opacity_immediate(0.01)
                button.animate_opacity(1.0)
        if hasattr(self, "btn_metadata_toggle"):
            self.btn_metadata_toggle.setVisible(bool(self.current_image_path))
            self._animate_metadata_toggle_opacity(1.0)
        if self.detail_nav_hovering_button or self._metadata_toggle_hovering:
            self.detail_nav_hide_timer.stop()
        else:
            self.detail_nav_hide_timer.start(1700)

    def sync_detail_nav_buttons_after_navigation(self):
        if not hasattr(self, "btn_prev") or self.stacked_widget.currentIndex() != 1:
            return
        self.position_detail_nav_buttons()
        can_prev = self.current_index > 0
        can_next = self.current_index < len(self.current_file_list) - 1
        for button, visible in ((self.btn_prev, can_prev), (self.btn_next, can_next)):
            button.setEnabled(visible)
            button.setVisible(visible)
            button.set_opacity_immediate(1.0 if visible else 0.0)
        if hasattr(self, "btn_metadata_toggle"):
            self.btn_metadata_toggle.setVisible(bool(self.current_image_path))

    def hide_detail_nav_buttons(self):
        if hasattr(self, "btn_prev"):
            for button in (self.btn_prev, self.btn_next):
                button.animate_opacity(0.0, hide_when_zero=True)
        if hasattr(self, "btn_metadata_toggle") and not self._metadata_toggle_hovering:
            resting = 0.88 if self.metadata_panel_visible else 0.55
            self._animate_metadata_toggle_opacity(resting)

    def eventFilter(self, watched, event):
        if watched is getattr(self, "toolbar_center_spacer", None):
            if event.type() == QEvent.Type.Resize:
                self.update_toolbar_overlays()
            return super().eventFilter(watched, event)

        if watched is getattr(self, "btn_win_close", None):
            if event.type() == QEvent.Type.Enter:
                self._close_btn_hovered = True
                self.update_window_control_icons()
            elif event.type() == QEvent.Type.Leave:
                self._close_btn_hovered = False
                self.update_window_control_icons()
            return super().eventFilter(watched, event)

        if watched is getattr(self, "btn_metadata_toggle", None):
            if event.type() == QEvent.Type.Enter:
                self._metadata_toggle_hovering = True
                self.detail_nav_hide_timer.stop()
                self._animate_metadata_toggle_opacity(1.0)
            elif event.type() == QEvent.Type.Leave:
                self._metadata_toggle_hovering = False
                self.detail_nav_hide_timer.start(700)
            return super().eventFilter(watched, event)

        detail_nav_widgets = (
            getattr(self, "image_container", None),
            getattr(self, "image_scroll", None),
            getattr(self, "image_label", None),
            self.image_scroll.viewport() if hasattr(self, "image_scroll") else None,
            getattr(self, "btn_prev", None),
            getattr(self, "btn_next", None),
        )
        if watched in detail_nav_widgets:
            if event.type() in (
                QEvent.Type.Enter,
                QEvent.Type.MouseMove,
                QEvent.Type.MouseButtonPress,
                QEvent.Type.MouseButtonRelease,
                QEvent.Type.Wheel,
            ):
                if watched in (getattr(self, "btn_prev", None), getattr(self, "btn_next", None)):
                    self.detail_nav_hovering_button = True
                    self.detail_nav_hide_timer.stop()
                self.show_detail_nav_buttons()
            elif event.type() == QEvent.Type.Leave and watched in (getattr(self, "btn_prev", None), getattr(self, "btn_next", None)):
                self.detail_nav_hovering_button = False
                self.detail_nav_hide_timer.start(700)
            elif event.type() == QEvent.Type.Leave and watched is getattr(self, "image_container", None):
                if not self.detail_nav_hovering_button and not self._metadata_toggle_hovering:
                    self.detail_nav_hide_timer.start(260)
        return super().eventFilter(watched, event)

    def _shortcut_enter(self):
        # Grid -> open the currently selected image.
        if self.stacked_widget.currentIndex() == 0:
            if self.list_widget.count() == 0:
                return
            item = self.list_widget.currentItem()
            if item is None:
                item = self.list_widget.item(0)
                self.list_widget.setCurrentItem(item)
            self.show_image_detail(item.data(Qt.ItemDataRole.UserRole))
        # Detail -> return to the grid.
        else:
            self.show_grid()
    def keyPressEvent(self, event):
        if self.stacked_widget.currentIndex() == 1:
            if event.key() == Qt.Key.Key_Left:
                self.show_prev_image()
                event.accept()
                return
            elif event.key() == Qt.Key.Key_Right:
                self.show_next_image()
                event.accept()
                return
        super().keyPressEvent(event)

    # ---------- Navigation ----------
    def show_prev_image(self):
        if self.current_index > 0:
            self.show_image_detail(self.current_file_list[self.current_index - 1])
            QTimer.singleShot(0, self.sync_detail_nav_buttons_after_navigation)

    def show_next_image(self):
        if self.current_index < len(self.current_file_list) - 1:
            self.show_image_detail(self.current_file_list[self.current_index + 1])
            QTimer.singleShot(0, self.sync_detail_nav_buttons_after_navigation)

    def update_nav_buttons(self):
        can_prev = self.current_index > 0
        can_next = self.current_index < len(self.current_file_list) - 1
        self.btn_prev.setEnabled(can_prev)
        self.btn_next.setEnabled(can_next)
        nav_visible = (
            self.detail_nav_hide_timer.isActive()
            or self.btn_prev.get_button_opacity() > 0.01
            or self.btn_next.get_button_opacity() > 0.01
        )
        if not nav_visible:
            self.btn_prev.setVisible(False)
            self.btn_next.setVisible(False)
        else:
            self.btn_prev.setVisible(can_prev)
            self.btn_next.setVisible(can_next)

    def set_slideshow_mode(self, mode: str):
        if mode not in ("detail", "fullscreen"):
            return
        self.slideshow_mode = mode
        self.settings.setValue("slideshow_mode", mode)
        self.update_slideshow_mode_actions()

    def update_slideshow_mode_actions(self):
        if hasattr(self, "action_slideshow_detail"):
            self.action_slideshow_detail.setChecked(self.slideshow_mode == "detail")
        if hasattr(self, "action_slideshow_fullscreen"):
            self.action_slideshow_fullscreen.setChecked(self.slideshow_mode == "fullscreen")
        if hasattr(self, "slideshow_button"):
            self.slideshow_button.set_menu_tooltip(self.tr("slideshow_mode_tooltip"))

    def update_slideshow_action_icon(self):
        if hasattr(self, "slideshow_button"):
            kind = "slideshow_pause" if self.slideshow_running and self.slideshow_timer.isActive() else "slideshow_play"
            self.slideshow_button.set_icon_kind(kind)

    def stop_slideshow(self, show_feedback: bool = False, sync_fullscreen_detail: bool = True):
        was_fullscreen = self.fullscreen_slideshow is not None
        final_path = self.current_image_path
        return_view = self.fullscreen_slideshow_return_view
        if self.slideshow_running:
            self.slideshow_timer.stop()
            self.slideshow_running = False
            if show_feedback:
                self.show_toast(self.tr('slide_off'))
        if self.fullscreen_slideshow is not None:
            window = self.fullscreen_slideshow
            self.fullscreen_slideshow = None
            window.close()
        self.update_slideshow_action_icon()
        if sync_fullscreen_detail and was_fullscreen and final_path in self.current_file_list:
            QTimer.singleShot(0, lambda p=final_path, v=return_view: self.sync_after_fullscreen_slideshow_exit(p, v))

    def sync_after_fullscreen_slideshow_exit(self, path: str, return_view: str):
        if not path or path not in self.current_file_list:
            return
        self.current_image_path = path
        self.current_index = self.current_file_list.index(path)
        self._pending_restore_path = path
        self._grid_current_path = path
        if return_view == "grid":
            if self.stacked_widget.currentIndex() != 0:
                self.show_grid()
            else:
                self._select_grid_index(self.current_index)
                self.schedule_grid_restore(delay=0)
            return
        self.show_image_detail(path)

    def toggle_slideshow(self):
        if not self._all_loaded_file_list:
            return

        if self.slideshow_running:
            self.stop_slideshow(show_feedback=True)
            return

        if self.slideshow_mode == "fullscreen":
            self.start_fullscreen_slideshow()
        else:
            self.start_detail_slideshow()

    def start_detail_slideshow(self):
        if not self.current_file_list:
            return

        if self.stacked_widget.currentIndex() == 0:
            if self.list_widget.count() == 0:
                return
            item = self.list_widget.currentItem()
            if item is None:
                item = self.list_widget.item(0)
                self.list_widget.setCurrentItem(item)
            if item is None:
                return
            self.show_image_detail(item.data(Qt.ItemDataRole.UserRole))

        self.slideshow_timer.start(self.slideshow_interval_ms)
        self.slideshow_running = True
        self.show_toast(self.tr('slide_on'))
        self.update_slideshow_action_icon()

    def start_fullscreen_slideshow(self):
        self.fullscreen_slideshow_return_view = "grid" if self.stacked_widget.currentIndex() == 0 else "detail"
        path = self.current_image_path if self.stacked_widget.currentIndex() == 1 else None
        if self.stacked_widget.currentIndex() == 0:
            if self.list_widget.count() == 0:
                return
            item = self.list_widget.currentItem()
            if item is None:
                item = self.list_widget.item(0)
                self.list_widget.setCurrentItem(item)
            if item is None:
                return
            path = item.data(Qt.ItemDataRole.UserRole)

        if not path or path not in self.current_file_list:
            return

        self.current_image_path = path
        self.current_index = self.current_file_list.index(path)
        self._pending_restore_path = path
        self._grid_current_path = path

        self.fullscreen_slideshow = FullscreenSlideshowWindow(self)
        self.fullscreen_slideshow.set_image_path(path)
        self.fullscreen_slideshow.showFullScreen()
        self.fullscreen_slideshow.activateWindow()
        self.fullscreen_slideshow.raise_()

        self.slideshow_timer.start(self.slideshow_interval_ms)
        self.slideshow_running = True
        self.fullscreen_slideshow.update_play_pause_button()
        self.show_slideshow_feedback(self.tr('slide_on'))
        self.update_slideshow_action_icon()

    def toggle_fullscreen_slideshow_pause(self):
        if not self.slideshow_running or self.slideshow_mode != "fullscreen":
            return
        if self.slideshow_timer.isActive():
            self.slideshow_timer.stop()
            self.show_slideshow_feedback(self.tr('slide_paused'))
        else:
            self.slideshow_timer.start(self.slideshow_interval_ms)
            self.show_slideshow_feedback(self.tr('slide_resumed'))
        self.update_slideshow_action_icon()
        if self.fullscreen_slideshow:
            self.fullscreen_slideshow.update_play_pause_button()

    def _slideshow_step(self):
        if not self.current_file_list:
            self.stop_slideshow()
            return
        if self.slideshow_mode == "fullscreen":
            self.show_next_slideshow_image()
            return
        if self.current_index < len(self.current_file_list) - 1:
            self.show_next_image()
        else:
            self.show_image_detail(self.current_file_list[0])

    def show_prev_slideshow_image(self):
        if not self.current_file_list:
            self.stop_slideshow()
            return
        if self.current_index > 0:
            self.show_slideshow_image_at(self.current_index - 1)

    def show_next_slideshow_image(self):
        if not self.current_file_list:
            self.stop_slideshow()
            return
        next_index = self.current_index + 1 if self.current_index < len(self.current_file_list) - 1 else 0
        self.show_slideshow_image_at(next_index)

    def show_slideshow_image_at(self, index: int):
        if index < 0 or index >= len(self.current_file_list):
            return
        path = self.current_file_list[index]
        self.current_index = index
        self.current_image_path = path
        self._pending_restore_path = path
        self._grid_current_path = path
        if self.fullscreen_slideshow is not None:
            self.fullscreen_slideshow.set_image_path(path)
        self.update_nav_buttons()
        self.update_action_states()

    def update_action_states(self):
        has_images = bool(self.current_file_list)
        has_current = has_images and self.current_index >= 0 and self.current_index < len(self.current_file_list)
        has_grid_selection = self.stacked_widget.currentIndex() == 0 and bool(self.list_widget.selectedItems())
        self.action_clear.setEnabled(bool(self._all_loaded_file_list))
        self.action_delete.setEnabled(has_grid_selection or (self.stacked_widget.currentIndex() == 1 and has_current))
        if hasattr(self, 'action_slideshow'):
            self.action_slideshow.setEnabled(has_images)
        self.update_metadata_search_visibility()

    # ---------- Delete current/selected images ----------
    def delete_current_image(self):
        """Delete selected grid items or the current detail image from disk."""
        if not self.current_file_list:
            return
        self.stop_slideshow(sync_fullscreen_detail=False)

        paths = []
        if self.stacked_widget.currentIndex() == 1:
            self.stop_detail_animation()
        if self.stacked_widget.currentIndex() == 0:
            selected_items = self.list_widget.selectedItems()
            if not selected_items:
                return
            for item in selected_items:
                path = item.data(Qt.ItemDataRole.UserRole)
                if path:
                    paths.append(path)
        else:
            if self.current_index < 0 or self.current_index >= len(self.current_file_list):
                return
            paths.append(self.current_file_list[self.current_index])

        paths = list(dict.fromkeys(paths))
        if not paths:
            return

        if len(paths) == 1:
            message = self.tr('delete_confirm_one').format(os.path.basename(paths[0]))
        else:
            message = self.tr('delete_confirm_multi').format(len(paths))
        if not self.confirm_delete_action(message):
            return

        deleted_norm = {os.path.normpath(p) for p in paths}
        if self._pending_rotation_path and os.path.normpath(self._pending_rotation_path) in deleted_norm:
            self._pending_rotation_path = None
            self._pending_rotation_deg = 0
        self.flush_pending_rotation_save(show_feedback=False, wait=True)

        error = False
        for path in paths:
            try:
                self._invalidate_detail_prefetch_for_path(path)
                self.remove_thumbnail_cache_for_path(path)
                if os.path.exists(path):
                    send2trash.send2trash(path)
            except Exception:
                error = True

        old_index = self.current_index if self.current_index >= 0 else 0
        removed_set = set(paths)
        self._all_loaded_file_list = [path for path in self._all_loaded_file_list if path not in removed_set]
        self.current_file_list = [path for path in self.current_file_list if path not in removed_set]
        self.metadata_search_index.remove_paths(removed_set)
        self.update_metadata_result_count()
        self.rebuild_metadata_filter_options()

        i = 0
        while i < self.list_widget.count():
            item = self.list_widget.item(i)
            if item.data(Qt.ItemDataRole.UserRole) in removed_set:
                self.list_widget.takeItem(i)
            else:
                i += 1

        if not self.current_file_list:
            self.current_index = -1
            self.current_image_path = None
            self.image_label.clear()
            self.metadata_panel.clear_metadata()
            self.set_grid_placeholder_state(True)
            self.show_grid()
        else:
            new_index = min(old_index, len(self.current_file_list) - 1)
            self.current_index = new_index
            if self.stacked_widget.currentIndex() == 0:
                self._select_grid_index(new_index)
            else:
                self.show_image_detail(self.current_file_list[new_index])

        self.update_action_states()
        if error:
            self.show_toast(self.tr('delete_error'))
        else:
            self.show_toast(self.tr('deleted'))

    def delete_current_fullscreen_image(self):
        """Delete the current fullscreen slideshow image without leaving fullscreen."""
        if (
            not self.current_file_list
            or self.current_index < 0
            or self.current_index >= len(self.current_file_list)
        ):
            return

        path = self.current_file_list[self.current_index]
        if not path:
            return

        was_playing = self.slideshow_timer.isActive()
        if was_playing:
            self.slideshow_timer.stop()
            self.update_slideshow_action_icon()
            if self.fullscreen_slideshow:
                self.fullscreen_slideshow.update_play_pause_button()

        message = self.tr('delete_confirm_one').format(os.path.basename(path))
        if not self.confirm_delete_action(message, self.fullscreen_slideshow):
            if was_playing and self.slideshow_running:
                self.slideshow_timer.start(self.slideshow_interval_ms)
                self.update_slideshow_action_icon()
                if self.fullscreen_slideshow:
                    self.fullscreen_slideshow.update_play_pause_button()
            return

        error = False
        try:
            self.remove_thumbnail_cache_for_path(path)
            if os.path.exists(path):
                send2trash.send2trash(path)
        except Exception:
            error = True

        old_index = self.current_index
        removed_set = {path}
        self._all_loaded_file_list = [p for p in self._all_loaded_file_list if p not in removed_set]
        self.current_file_list = [p for p in self.current_file_list if p not in removed_set]
        self.metadata_search_index.remove_paths(removed_set)
        self.update_metadata_result_count()
        self.rebuild_metadata_filter_options()

        i = 0
        while i < self.list_widget.count():
            item = self.list_widget.item(i)
            if item.data(Qt.ItemDataRole.UserRole) in removed_set:
                self.list_widget.takeItem(i)
            else:
                i += 1

        if not self.current_file_list:
            self.current_index = -1
            self.current_image_path = None
            self.stop_slideshow(sync_fullscreen_detail=False)
            self.image_label.clear()
            self.metadata_panel.clear_metadata()
            self.set_grid_placeholder_state(True)
            self.show_grid()
        else:
            new_index = min(old_index, len(self.current_file_list) - 1)
            self.current_index = new_index
            self.current_image_path = self.current_file_list[new_index]
            self._select_grid_index(new_index)
            if self.fullscreen_slideshow is not None:
                self.fullscreen_slideshow.set_image_path(self.current_image_path)
            if was_playing and self.slideshow_running:
                self.slideshow_timer.start(self.slideshow_interval_ms)
                self.update_slideshow_action_icon()
                if self.fullscreen_slideshow:
                    self.fullscreen_slideshow.update_play_pause_button()

        self.update_action_states()
        if error:
            self.show_slideshow_feedback(self.tr('delete_error'))
        else:
            self.show_slideshow_feedback(self.tr('deleted'))


    # ---------- Clear all ----------
    def clear_all(self):
        self.flush_pending_rotation_save(show_feedback=False)
        self.cancel_thumbnail_loading()
        self._clear_detail_prefetch_cache()
        self._grid_thumbnails_deferred = False
        self.loader_thread = None
        self.stop_slideshow(sync_fullscreen_detail=False)
        self.stop_detail_animation()
        self._metadata_index_request_id += 1
        self._metadata_index_timer.stop()
        self._metadata_index_paths = []
        self._metadata_index_pos = 0

        self._all_loaded_file_list = []
        self.current_file_list = []
        self.current_index = -1
        self.current_image_path = None
        self.current_loaded_folder = None
        self.current_pos_text = ""
        self.current_neg_text = ""
        self._pending_restore_path = None
        self._pending_restore_selected_paths = []
        self._grid_items_by_path = {}
        self._grid_restore_anchor_valid = False
        self._grid_restore_anchor_path = None
        self._grid_resize_restore_active = False
        self.metadata_search_index.reset([])
        self.clear_metadata_filters()
        self.update_metadata_search_visibility()

        self.list_widget.clear()
        self.set_grid_placeholder_state(True)
        self.update_fab_visibility()

        self.reset_zoom_state()
        self.metadata_panel.clear_metadata()
        self._rendered_metadata_path = None
        if hasattr(self, "detail_status_bar"):
            self.detail_status_bar.set_file_info(None)
        self.set_metadata_panel_visible(self.default_metadata_open, refit=False)
        self.hide_toast()

        self.stacked_widget.setCurrentIndex(0)
        self.back_action.setEnabled(False)
        self.shortcut_prev.setEnabled(False)
        self.shortcut_next.setEnabled(False)

        self.update_action_states()
        self.update_toolbar_overlays()
        self.show_toast(self.tr('cleared'))



    # ---------- Localization / UI text ----------
    def set_language(self, lang_code):
        self.lang = lang_code
        self.settings.setValue("language", lang_code)
        self.update_ui_text()

    def update_ui_text(self):
        self.setWindowTitle(self.tr('title'))
        self.action_file.setText(self.tr('open_file'))
        self.action_folder.setText(self.tr('open_folder'))
        self.action_clear.setText(self.tr('clear'))
        self.back_action.setText(self.tr('back'))
        self.theme_action.setText(self.tr('theme'))
        self.lang_action.setText(self.tr('lang_btn'))
        if hasattr(self, 'settings_action'):
            self.settings_action.setText(self.tr('settings'))
        if hasattr(self, 'metadata_search_edit'):
            self.update_metadata_indexing_status()
            self.filter_button.setToolTip(self.tr("filter"))
            self.model_filter_label.setText(self.tr("model"))
            self.lora_filter_label.setText(self.tr("lora"))
            self.metadata_status_label.setText(self.tr("metadata_status"))
            self.clear_filters_btn.setText(self.tr("clear_filters"))
            self.rebuild_metadata_filter_options()

        if hasattr(self, 'sort_fab'):
            self.sort_fab.setToolTip(self.tr('sort'))
            if hasattr(self, 'refresh_fab'):
                self.refresh_fab.setToolTip(self.tr('refresh'))
            self.sort_name_action.setText(self.tr('sort_name'))
            self.sort_mtime_action.setText(self.tr('sort_mtime'))

        if hasattr(self, 'empty_open_file_btn'):
            self.empty_open_file_btn.setText(self.tr('open_file'))
            self.empty_open_folder_btn.setText(self.tr('open_folder'))
        if self.metadata_filters_active() and self._all_loaded_file_list and not self.current_file_list:
            self.hint_label.setText(self.tr("search_no_results"))
            self.hint_label.setWordWrap(False)
            self.hint_label.setMinimumHeight(44)
            self.empty_state_layout.setSpacing(14)
            self.empty_subhint_label.setText(self.tr("search_no_results_hint"))
        else:
            self.hint_label.setText(self.tr('drag_hint'))
            self.hint_label.setWordWrap(True)
            self.hint_label.setMinimumHeight(64)
            self.empty_state_layout.setSpacing(18)
        if hasattr(self, 'empty_subhint_label') and not (self.metadata_filters_active() and self._all_loaded_file_list and not self.current_file_list):
            subhint_map = {
                'en': '✨ Drag is the fastest way to start ✨',
                'cn': '✨ 拖拽是最快的开始方式 ✨',
                'tc': '✨ 拖曳是最快的開始方式 ✨',
                'jp': '✨ ドラッグ操作が最も素早く始められます ✨',
                'kr': '✨ 드래그가 가장 빠른 시작 방법입니다 ✨',
            }
            self.empty_subhint_label.setText(subhint_map.get(self.lang, subhint_map['en']))

        self.metadata_panel.retranslate(self.tr)
        if hasattr(self, 'action_slideshow'):
            self.action_slideshow.setText(self.tr('slideshow'))
            self.action_slideshow_detail.setText(self.tr("slideshow_mode_detail"))
            self.action_slideshow_fullscreen.setText(self.tr("slideshow_mode_fullscreen"))
            self.update_slideshow_mode_actions()
        self.action_delete.setText(self.tr('delete'))
        self.update_window_control_icons()
        self.update_metadata_toggle_button_style()
        self.update_recent_folders_ui()
        if hasattr(self, "detail_status_bar"):
            self.detail_status_bar.set_tooltips(
                self.tr("zoom_fit"),
                self.tr("zoom_out"),
                self.tr("zoom_in"),
                self.tr("rotate_left"),
                self.tr("rotate_right"),
            )
        self.update_toolbar_overlays()
        if self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            self.show_image_detail(self.current_image_path, keep_view=True)




    def copy_to_clipboard(self, text: str):
        if not text:
            return
        QApplication.clipboard().setText(text)
        self.show_toast(self.tr('copied'))

    def confirm_delete_action(self, message: str, parent=None):
        if not self.settings.value("confirm_delete", True, type=bool):
            return True

        dialog = DeleteConfirmDialog(
            self.tr,
            self.get_theme(),
            self.dark_mode,
            self.tr('delete_confirm_title'),
            message,
            self.tr('delete'),
            parent or self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if dialog.skip_future():
                self.settings.setValue("confirm_delete", False)
            return True
        return False

    def show_grid_context_menu(self, pos: QPoint):
        item = self.list_widget.itemAt(pos)
        paths = []

        if item and item.isSelected() and len(self.list_widget.selectedItems()) > 1:
            paths = [selected.data(Qt.ItemDataRole.UserRole) for selected in self.list_widget.selectedItems()]
        elif item:
            if not item.isSelected():
                self.list_widget.clearSelection()
                item.setSelected(True)
                self.list_widget.setCurrentItem(item)
            paths = [item.data(Qt.ItemDataRole.UserRole)]
        elif self.list_widget.selectedItems():
            paths = [selected.data(Qt.ItemDataRole.UserRole) for selected in self.list_widget.selectedItems()]

        paths = self.valid_export_image_paths(paths)
        if not paths:
            return

        menu = QMenu(self)
        copy_image_action = menu.addAction(self.tr("copy_image")) if len(paths) == 1 else None
        copy_path_action = menu.addAction(self.tr("copy_path"))
        reveal_action = menu.addAction(self.tr("reveal_in_explorer")) if len(paths) == 1 else None
        menu.addSeparator()
        export_action = menu.addAction(self.tr("export_clean_grid"))
        selected_action = menu.exec(self.list_widget.viewport().mapToGlobal(pos))
        if selected_action is None:
            return
        if selected_action == copy_image_action:
            self.copy_image_to_clipboard(paths[0])
        elif selected_action == copy_path_action:
            self.copy_paths_to_clipboard(paths)
        elif selected_action == reveal_action:
            self.reveal_in_explorer(paths[0])
        elif selected_action == export_action:
            self.export_clean_images(paths)

    def show_detail_context_menu_from_image(self, pos: QPoint):
        self.show_detail_context_menu(self.image_label.mapToGlobal(pos))

    def show_detail_context_menu_from_scroll(self, pos: QPoint):
        self.show_detail_context_menu(self.image_scroll.mapToGlobal(pos))

    def show_detail_context_menu(self, global_pos: QPoint):
        paths = self.valid_export_image_paths([self.current_image_path])
        if not paths:
            return

        menu = QMenu(self)
        toggle_label = self.tr("metadata_toggle_hide") if self.metadata_panel_visible else self.tr("metadata_toggle_show")
        toggle_metadata_action = menu.addAction(toggle_label)
        menu.addSeparator()
        rotate_left_action = menu.addAction(self.tr("rotate_left"))
        rotate_right_action = menu.addAction(self.tr("rotate_right"))
        menu.addSeparator()
        copy_image_action = menu.addAction(f"{self.tr('copy_image')} (Ctrl+C)")
        copy_path_action = menu.addAction(f"{self.tr('copy_path')} (Ctrl+Shift+C)")
        reveal_action = menu.addAction(self.tr("reveal_in_explorer"))
        menu.addSeparator()
        export_action = menu.addAction(self.tr("export_clean_detail"))
        selected_action = menu.exec(global_pos)
        if selected_action is None:
            return
        if selected_action == toggle_metadata_action:
            self.toggle_metadata_panel()
        elif selected_action == rotate_left_action:
            self.rotate_current_image(-90)
        elif selected_action == rotate_right_action:
            self.rotate_current_image(90)
        elif selected_action == copy_image_action:
            self.copy_image_to_clipboard(paths[0])
        elif selected_action == copy_path_action:
            self.copy_paths_to_clipboard(paths)
        elif selected_action == reveal_action:
            self.reveal_in_explorer(paths[0])
        elif selected_action == export_action:
            self.export_clean_images(paths)

    def copy_image_to_clipboard(self, path: str | None = None):
        target = path or self.current_image_path
        if not target or not os.path.isfile(target):
            return
        try:
            pixmap = None
            if (
                self.stacked_widget.currentIndex() == 1
                and self.current_image_path
                and os.path.normpath(target) == os.path.normpath(self.current_image_path)
                and self.has_zoomable_image()
            ):
                pixmap = self.original_pixmap
            else:
                with Image.open(target) as img:
                    if not getattr(img, "is_animated", False):
                        img = ImageOps.exif_transpose(img)
                    pixmap = pil2pixmap(img)
            if pixmap is not None and not pixmap.isNull():
                QApplication.clipboard().setImage(pixmap.toImage())
                self.show_toast(self.tr("copied_image"))
        except Exception:
            pass

    def copy_paths_to_clipboard(self, paths):
        valid = [os.path.normpath(p) for p in paths if p]
        if not valid:
            return
        QApplication.clipboard().setText("\n".join(valid))
        self.show_toast(self.tr("copied_path"))

    def reveal_in_explorer(self, path: str | None):
        if not path:
            return
        norm = os.path.normpath(path)
        if not os.path.exists(norm):
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", norm])
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(norm)))
        except Exception:
            pass

    def rotate_current_image(self, delta_deg: int):
        if self.stacked_widget.currentIndex() != 1 or not self.has_zoomable_image():
            return
        step = int(delta_deg)
        self.detail_rotation = (self.detail_rotation + step) % 360
        if self.detail_animation_image is not None:
            self.base_scale = 0.0
            self.zoom_factor = 1.0
            self._render_animation_frame()
            self.show_toast(self.tr("rotate_animated_preview"), duration=1800)
            return
        base_pm = self._unrotated_pixmap or self.original_pixmap
        if base_pm is None or base_pm.isNull():
            return
        if self.detail_rotation == 0:
            self.original_pixmap = base_pm
        else:
            self.original_pixmap = base_pm.transformed(
                QTransform().rotate(self.detail_rotation),
                Qt.TransformationMode.SmoothTransformation,
            )
        viewport = self.image_scroll.viewport()
        fit_w = max(1, viewport.width() - self.zoom_padding)
        fit_h = max(1, viewport.height() - self.zoom_padding)
        self.base_scale = min(fit_w / max(1, self.original_pixmap.width()), fit_h / max(1, self.original_pixmap.height()))
        self.zoom_factor = 1.0
        self.render_current_zoom()

        if self.current_image_path and os.path.isfile(self.current_image_path):
            norm_path = os.path.normpath(self.current_image_path)
            if hasattr(self, "detail_status_bar"):
                self.detail_status_bar.set_file_info(
                    norm_path,
                    self.original_pixmap.width(),
                    self.original_pixmap.height(),
                )
            if not is_rotation_autosave_supported(norm_path):
                self.show_toast(self.tr("rotate_preview_only"), duration=2200)
                return
            if self._pending_rotation_path and self._pending_rotation_path != norm_path:
                self.flush_pending_rotation_save(show_feedback=False)
            self._pending_rotation_path = norm_path
            self._pending_rotation_deg = (self._pending_rotation_deg + step) % 360
            if self._pending_rotation_deg == 0:
                self._pending_rotation_path = None

    def _refresh_single_grid_thumbnail(self, path: str):
        norm = os.path.normpath(path)
        self.remove_thumbnail_cache_for_path(norm)
        if not os.path.isfile(norm):
            return
        try:
            render_size, dpr = self._thumbnail_render_params()
            signature = self._get_file_signature(norm)
            cache_key = self._make_thumbnail_cache_key(norm, signature, render_size[0])
            with Image.open(norm) as img:
                if not getattr(img, "is_animated", False):
                    img = ImageOps.exif_transpose(img)
                img.thumbnail(render_size, Image.Resampling.LANCZOS)
                pixmap = pil2pixmap(img)
                has_alpha = img.mode in ("RGBA", "LA") or "transparency" in img.info
                pil_thumb = img.convert("RGBA" if has_alpha else "RGB")
            if pixmap.isNull():
                return
            max_side = max(pixmap.width(), pixmap.height())
            logical_max = max(THUMBNAIL_ICON_SIZE.width(), THUMBNAIL_ICON_SIZE.height())
            eff_dpr = min(dpr, max(1.0, max_side / float(logical_max)))
            pixmap.setDevicePixelRatio(eff_dpr)
            if cache_key:
                self._put_memory_thumbnail(cache_key, norm, pixmap)
                cache_file = self._thumbnail_cache_file(cache_key)
                if self._thumbnail_disk_cache_enabled and cache_file:
                    try:
                        os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                        tmp_path = f"{cache_file}.{os.getpid()}.rot.tmp"
                        if cache_file.lower().endswith(".webp"):
                            pil_thumb.save(tmp_path, "WEBP", quality=82, method=4)
                        else:
                            pil_thumb.save(tmp_path, "PNG")
                        os.replace(tmp_path, cache_file)
                        self._register_thumbnail_cache_entry(cache_key, norm, signature, cache_file)
                    except Exception:
                        pass
            self.add_thumbnail_item(norm, pixmap)
        except Exception:
            pass

    def _on_rotation_save_finished(self, path: str, ok: bool, new_size, status: str, show_feedback: bool):
        if ok and status == "saved":
            self._invalidate_detail_prefetch_for_path(path)
            is_current = (
                self.current_image_path
                and os.path.normpath(self.current_image_path) == os.path.normpath(path)
            )
            if is_current and not (self._pending_rotation_path == os.path.normpath(path) and self._pending_rotation_deg):
                if self.original_pixmap is not None and not self.original_pixmap.isNull():
                    self._unrotated_pixmap = self.original_pixmap
                    self.detail_rotation = 0
                if hasattr(self, "detail_status_bar") and new_size:
                    self.detail_status_bar.set_file_info(path, new_size[0], new_size[1])
            self._refresh_single_grid_thumbnail(path)
            if show_feedback:
                self.show_toast(self.tr("rotated_saved"), duration=1400)
        elif status == "preview_only" and show_feedback:
            self.show_toast(self.tr("rotate_preview_only"), duration=2200)
        elif not ok and status not in ("animated", "preview_only", "noop") and show_feedback:
            self.show_toast(self.tr("rotate_save_failed"), duration=2200)

    def flush_pending_rotation_save(self, show_feedback: bool = True, wait: bool = False):
        path = getattr(self, "_pending_rotation_path", None)
        deg = getattr(self, "_pending_rotation_deg", 0) % 360
        self._pending_rotation_path = None
        self._pending_rotation_deg = 0
        if path and deg != 0 and os.path.isfile(path):
            if wait:
                self._rotation_save_pool.waitForDone(10000)
                ok, new_size, status = rotate_image_file_preserving_metadata(path, deg)
                self._on_rotation_save_finished(path, ok, new_size, status, show_feedback)
            else:
                task = _RotationSaveTask(path, deg, show_feedback)
                task.signals.finished.connect(self._on_rotation_save_finished)
                self._rotation_save_pool.start(task)
        elif wait and hasattr(self, "_rotation_save_pool"):
            self._rotation_save_pool.waitForDone(10000)

    def valid_export_image_paths(self, paths):
        valid_paths = []
        for path in paths:
            if not path:
                continue
            path = os.path.normpath(path)
            if (
                os.path.isfile(path)
                and os.path.splitext(path)[1].lower() in VALID_EXTENSIONS
                and path not in valid_paths
            ):
                valid_paths.append(path)
        return valid_paths

    def show_export_message(self, message_key: str):
        dialog = ExportCleanMessageDialog(
            self.tr,
            self.get_theme(),
            self.dark_mode,
            self.tr("export_clean_title"),
            self.tr(message_key),
            self,
        )
        dialog.exec()

    def export_clean_images(self, paths):
        paths = self.valid_export_image_paths(paths)
        if not paths:
            return

        remembered_folder = self.settings.value("export_clean_last_folder", "", type=str)
        if not remembered_folder or not os.path.isdir(remembered_folder):
            remembered_folder = self.clean_exporter.default_export_dir(paths)

        dialog = ExportCleanDialog(
            self.tr,
            self.get_theme(),
            self.dark_mode,
            len(paths),
            remembered_folder,
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        export_dir = dialog.export_folder()
        if not export_dir:
            self.show_export_message("export_clean_empty_folder")
            return

        self.settings.setValue("export_clean_last_folder", export_dir)
        result = self.clean_exporter.export(paths, export_dir, dialog.suffix())
        self.show_export_clean_summary(result, export_dir)

    def show_export_clean_summary(self, result, export_dir: str):
        failed_count = len(result.failed_paths) + len(result.skipped_paths)
        message_key = "export_clean_done_with_failures" if failed_count else "export_clean_done"
        message = (
            self.tr(message_key).format(len(result.exported_paths), failed_count)
            if failed_count
            else self.tr(message_key).format(len(result.exported_paths))
        )
        dialog = ExportCleanSummaryDialog(
            self.tr,
            self.get_theme(),
            self.dark_mode,
            message,
            bool(result.exported_paths),
            self,
        )
        dialog.exec()

        if dialog.open_folder_requested():
            self.open_export_location(export_dir, result.exported_paths)

    def open_export_location(self, export_dir: str, exported_paths=None):
        exported_paths = exported_paths or []
        first_export = next((path for path in exported_paths if path and os.path.exists(path)), None)
        if first_export and sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(first_export)])
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(export_dir)))

    def has_zoomable_image(self):
        return self.original_pixmap is not None and not self.original_pixmap.isNull()

    def is_pan_available(self):
        return self.has_zoomable_image() and self.zoom_factor > 1.001

    def sync_zoom_cursor(self):
        if not hasattr(self, 'image_scroll'):
            return
        viewport = self.image_scroll.viewport()
        if getattr(self.image_scroll, '_dragging', False):
            viewport.setCursor(Qt.CursorShape.ClosedHandCursor)
            if hasattr(self, 'image_label'):
                self.image_label.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self.is_pan_available():
            viewport.setCursor(Qt.CursorShape.OpenHandCursor)
            if hasattr(self, 'image_label'):
                self.image_label.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            viewport.unsetCursor()
            if hasattr(self, 'image_label'):
                self.image_label.unsetCursor()

    def reset_zoom_state(self):
        self.stop_detail_animation()
        self.original_pixmap = None
        self._unrotated_pixmap = None
        self.detail_rotation = 0
        self.base_scale = 1.0
        self.zoom_factor = 1.0
        self.view_center_ratio = QPointF(0.5, 0.5)
        if hasattr(self, 'image_label'):
            self.image_label.clear()
            self.image_label.resize(0, 0)
        if hasattr(self, 'zoom_overview'):
            self.zoom_overview.hide()
        self.sync_zoom_cursor()
        self.sync_detail_status_zoom()

    def sync_detail_status_zoom(self):
        if not hasattr(self, "detail_status_bar"):
            return
        self.detail_status_bar.set_zoom_state(self.zoom_factor, enabled=self.has_zoomable_image())

    def set_zoom_factor_from_bar(self, factor: float):
        if not self.has_zoomable_image():
            return
        clamped = max(1.0, min(self.max_zoom_factor, float(factor)))
        if abs(clamped - self.zoom_factor) < 1e-4:
            return
        self.zoom_factor = clamped
        self.render_current_zoom()

    def step_zoom_from_bar(self, direction: int):
        if not self.has_zoomable_image():
            return
        step = 1.25 if direction > 0 else 1 / 1.25
        target = max(1.0, min(self.max_zoom_factor, self.zoom_factor * step))
        if abs(target - 1.0) < 0.03 and direction < 0:
            target = 1.0
        self.zoom_factor = target
        self.render_current_zoom()

    def position_zoom_overview(self):
        if not hasattr(self, 'zoom_overview'):
            return
        viewport = self.image_scroll.viewport()
        margin = 16
        x = margin
        y = max(margin, viewport.height() - self.zoom_overview.height() - margin)
        self.zoom_overview.move(x, y)
        self.zoom_overview.raise_()

    def update_zoom_overview(self):
        if not hasattr(self, 'zoom_overview') or not self.has_zoomable_image():
            return

        content_w = max(1, self.image_label.width())
        content_h = max(1, self.image_label.height())
        viewport_w = max(1, self.image_scroll.viewport().width())
        viewport_h = max(1, self.image_scroll.viewport().height())
        hbar = self.image_scroll.horizontalScrollBar()
        vbar = self.image_scroll.verticalScrollBar()

        rect = QRectF(
            max(0.0, min(1.0, hbar.value() / content_w)),
            max(0.0, min(1.0, vbar.value() / content_h)),
            max(0.0, min(1.0, viewport_w / content_w)),
            max(0.0, min(1.0, viewport_h / content_h)),
        )
        self.view_center_ratio = QPointF(
            max(0.0, min(1.0, (hbar.value() + viewport_w / 2) / content_w)),
            max(0.0, min(1.0, (vbar.value() + viewport_h / 2) / content_h)),
        )
        self.zoom_overview.update_state(self.original_pixmap, rect, self.zoom_factor)
        self.position_zoom_overview()
        self.sync_zoom_cursor()

    def render_current_zoom(self, anchor: QPointF | None = None):
        if not self.has_zoomable_image():
            return

        viewport = self.image_scroll.viewport()
        viewport_w = max(1, viewport.width())
        viewport_h = max(1, viewport.height())
        hbar = self.image_scroll.horizontalScrollBar()
        vbar = self.image_scroll.verticalScrollBar()
        old_w = self.image_label.width()
        old_h = self.image_label.height()

        if anchor is None:
            anchor = QPointF(viewport_w / 2, viewport_h / 2)

        if old_w <= 1 or old_h <= 1:
            scene_x_ratio = 0.5
            scene_y_ratio = 0.5
        else:
            scene_x_ratio = (hbar.value() + anchor.x()) / old_w
            scene_y_ratio = (vbar.value() + anchor.y()) / old_h

        scale = max(0.02, self.base_scale * self.zoom_factor)
        dpr = max(1.0, self.devicePixelRatioF())
        target_w = max(1, int(self.original_pixmap.width() * scale * dpr))
        target_h = max(1, int(self.original_pixmap.height() * scale * dpr))
        scaled = self.original_pixmap.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self.image_label.setPixmap(scaled)
        logical_size = scaled.deviceIndependentSize().toSize()
        self.image_label.resize(logical_size)

        new_w = max(1, logical_size.width())
        new_h = max(1, logical_size.height())
        hbar.setValue(max(0, int(scene_x_ratio * new_w - anchor.x())))
        vbar.setValue(max(0, int(scene_y_ratio * new_h - anchor.y())))
        self.update_zoom_overview()
        self.sync_detail_status_zoom()

    def stop_detail_animation(self):
        if hasattr(self, 'detail_animation_timer'):
            self.detail_animation_timer.stop()
        image = getattr(self, 'detail_animation_image', None)
        if image is not None:
            try:
                image.close()
            except Exception:
                pass
        self.detail_animation_image = None
        self.detail_animation_path = None
        self.detail_animation_frame = 0

    def _animation_frame_duration(self, image):
        try:
            duration = int(image.info.get('duration', 100) or 100)
        except Exception:
            duration = 100
        return max(20, min(1000, duration))

    def _render_animation_frame(self):
        image = self.detail_animation_image
        if image is None or self.detail_animation_path != self.current_image_path:
            return False
        try:
            frame = image.convert('RGBA')
            pm = pil2pixmap(frame)
            if self.detail_rotation and not pm.isNull():
                pm = pm.transformed(
                    QTransform().rotate(self.detail_rotation),
                    Qt.TransformationMode.SmoothTransformation,
                )
            self.original_pixmap = pm
            if self.original_pixmap.isNull():
                return False
            if self.base_scale <= 0:
                viewport = self.image_scroll.viewport()
                fit_w = max(1, viewport.width() - self.zoom_padding)
                fit_h = max(1, viewport.height() - self.zoom_padding)
                self.base_scale = min(fit_w / self.original_pixmap.width(), fit_h / self.original_pixmap.height())
            self.render_current_zoom()
            return True
        except Exception:
            return False

    def start_detail_animation(self, path, image):
        self.stop_detail_animation()
        if not getattr(image, 'is_animated', False) or getattr(image, 'n_frames', 1) <= 1:
            return False
        try:
            image.seek(0)
        except Exception:
            return False
        self.detail_animation_image = image
        self.detail_animation_path = os.path.normpath(path)
        self.detail_animation_frame = 0
        if not self._render_animation_frame():
            self.stop_detail_animation()
            return False
        self.detail_animation_timer.start(self._animation_frame_duration(image))
        return True

    def advance_detail_animation_frame(self):
        image = self.detail_animation_image
        if image is None or self.detail_animation_path != self.current_image_path:
            self.stop_detail_animation()
            return
        try:
            frame_count = max(1, getattr(image, 'n_frames', 1))
            self.detail_animation_frame = (self.detail_animation_frame + 1) % frame_count
            image.seek(self.detail_animation_frame)
            if self._render_animation_frame():
                self.detail_animation_timer.start(self._animation_frame_duration(image))
            else:
                self.stop_detail_animation()
        except Exception:
            self.stop_detail_animation()

    def reset_zoom_to_fit(self):
        if not self.has_zoomable_image():
            return
        self.zoom_factor = 1.0
        self.render_current_zoom()

    def reapply_current_zoom(self):
        if not self.has_zoomable_image():
            return
        viewport = self.image_scroll.viewport()
        viewport_w = max(1, viewport.width())
        viewport_h = max(1, viewport.height())
        hbar = self.image_scroll.horizontalScrollBar()
        vbar = self.image_scroll.verticalScrollBar()
        center_ratio = QPointF(self.view_center_ratio)

        fit_w = max(1, viewport_w - self.zoom_padding)
        fit_h = max(1, viewport_h - self.zoom_padding)
        self.base_scale = min(fit_w / self.original_pixmap.width(), fit_h / self.original_pixmap.height())
        self.render_current_zoom(QPointF(viewport_w / 2, viewport_h / 2))

        new_w = max(1, self.image_label.width())
        new_h = max(1, self.image_label.height())
        hbar.setValue(max(0, int(center_ratio.x() * new_w - viewport_w / 2)))
        vbar.setValue(max(0, int(center_ratio.y() * new_h - viewport_h / 2)))
        self.update_zoom_overview()

    def open_settings_dialog(self):
        dialog = SettingsDialog(
            self.tr,
            self.get_theme(),
            self.dark_mode,
            wheel_action=self.wheel_action,
            default_metadata_open=self.default_metadata_open,
            slideshow_interval_ms=self.slideshow_interval_ms,
            confirm_delete=self.settings.value("confirm_delete", True, type=bool),
            cache_limit_mb=self.thumbnail_cache_limit_mb,
            cache_stats_fn=self.get_thumbnail_cache_stats,
            clear_cache_fn=self._clear_cache_from_settings,
            parent=self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            vals = dialog.values()
            self.wheel_action = vals["wheel_action"]
            self.default_metadata_open = vals["default_metadata_open"]
            self.slideshow_interval_ms = vals["slideshow_interval_ms"]
            self.apply_thumbnail_cache_limit(vals["thumbnail_cache_limit_mb"])
            self.settings.setValue("wheel_action", self.wheel_action)
            self.settings.setValue("default_metadata_open", self.default_metadata_open)
            self.settings.setValue("slideshow_interval_ms", self.slideshow_interval_ms)
            self.settings.setValue("confirm_delete", vals["confirm_delete"])
            self.settings.setValue("thumbnail_cache_limit_mb", self.thumbnail_cache_limit_mb)
            if self.slideshow_running and self.slideshow_timer.isActive():
                self.slideshow_timer.start(self.slideshow_interval_ms)
            if self.stacked_widget.currentIndex() == 1 and self.current_image_path:
                self.set_metadata_panel_visible(self.default_metadata_open)
            self.show_toast(self.tr("settings_saved"))

    def apply_thumbnail_cache_limit(self, limit_mb: int):
        if limit_mb not in (0, 256, 512, 1024):
            limit_mb = 512
        self.thumbnail_cache_limit_mb = int(limit_mb)
        self._thumbnail_disk_max_bytes = self.thumbnail_cache_limit_mb * 1024 * 1024
        self._thumbnail_disk_cache_enabled = bool(self._thumbnail_cache_dir) and self.thumbnail_cache_limit_mb > 0
        if self._thumbnail_disk_cache_enabled:
            self.load_thumbnail_cache_index()
            self.schedule_thumbnail_cache_cleanup(delay_ms=1000)

    def _clear_cache_from_settings(self):
        self.clear_all_thumbnail_cache()
        self.show_toast(self.tr("settings_cache_cleared"))

    def handle_image_wheel(self, event):
        if not self.has_zoomable_image():
            event.ignore()
            return

        delta = event.angleDelta().y()
        if delta == 0:
            event.ignore()
            return

        ctrl_pressed = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if self.wheel_action == "navigate" and not ctrl_pressed and self.zoom_factor <= 1.01:
            now = time.monotonic()
            if now - self._last_wheel_nav_ts >= 0.09:
                self._last_wheel_nav_ts = now
                if delta > 0:
                    self.show_prev_image()
                else:
                    self.show_next_image()
            event.accept()
            return

        factor_step = 1.15 if delta > 0 else (1 / 1.15)
        next_zoom = max(1.0, min(self.max_zoom_factor, self.zoom_factor * factor_step))
        if abs(next_zoom - self.zoom_factor) < 0.001:
            event.accept()
            return

        self.zoom_factor = next_zoom
        self.render_current_zoom(event.position())
        self.show_toast(f"Zoom {int(round(self.zoom_factor * 100))}%", duration=900)
        event.accept()

    def update_detail_splitter_sizes(self):
        if not hasattr(self, 'splitter') or not hasattr(self, 'info_scroll'):
            return
        if not self.metadata_panel_visible or not self.info_scroll.isVisible():
            return

        total_w = self.splitter.size().width() or self.width()
        if total_w <= 0:
            return

        if total_w >= 1600:
            right_w = int(total_w * 0.34)
        elif total_w >= 1200:
            right_w = int(total_w * 0.37)
        elif total_w >= 900:
            right_w = int(total_w * 0.42)
        else:
            right_w = int(total_w * 0.48)

        right_w = max(320, min(680, right_w))
        left_w = max(360, total_w - right_w)

        self.info_scroll.setMinimumWidth(max(280, min(360, right_w)))
        self.splitter.setSizes([left_w, right_w])
        self.refresh_metadata_text_layouts()

    def refresh_metadata_text_layouts(self):
        if hasattr(self, 'metadata_panel'):
            if hasattr(self, 'info_scroll'):
                viewport_width = self.info_scroll.viewport().width()
                if viewport_width > 0:
                    self.metadata_panel.setFixedWidth(viewport_width)
            QTimer.singleShot(0, self.metadata_panel.refresh_text_layouts)
            QTimer.singleShot(80, self.metadata_panel.refresh_text_layouts)


    def _refit_detail_on_resize(self):
        if self.stacked_widget.currentIndex() != 1 or not self.current_image_path:
            return
        if self.has_zoomable_image():
            self.reapply_current_zoom()
        else:
            self.display_image_fit(self.current_image_path)

    # ---------- Resize ----------
    def resizeEvent(self, event: QResizeEvent):
        if self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            QTimer.singleShot(0, self.update_detail_splitter_sizes)
            QTimer.singleShot(50, self._refit_detail_on_resize)
            QTimer.singleShot(80, self.refresh_metadata_text_layouts)
            QTimer.singleShot(0, self.position_detail_nav_buttons)
        else:
            if not self._grid_resize_restore_active:
                self.capture_grid_restore_anchor()
                self._grid_resize_restore_active = True
            self.schedule_grid_restore(160)
            QTimer.singleShot(320, lambda: self.ensure_current_grid_item_visible(top=False, delay=0))
        QTimer.singleShot(0, self.update_grid_for_width)
        QTimer.singleShot(0, self.position_toast)
        QTimer.singleShot(0, self.update_toolbar_overlays)
        self.position_sort_fab()
        super().resizeEvent(event)

    # ---------- Drag & Drop ----------
    def dragEnterEvent(self, event: QDragEnterEvent):
        # Keep drag-enter extremely cheap. Some Windows shell drag sources can be
        # slow when queried repeatedly; validate actual files only on drop.
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dragMoveEvent(self, event: QDragMoveEvent):
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dropEvent(self, event: QDropEvent):
        try:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            mime = event.mimeData()
            raw_uri_list = bytes(mime.data("text/uri-list")).decode("utf-8", errors="ignore")
            QTimer.singleShot(0, lambda raw_uri_list=raw_uri_list: self.handle_dropped_uri_list(raw_uri_list))
        except Exception as e:
            print("Drop error:", e)

    def _paths_from_uri_list(self, raw_uri_list: str):
        paths = []
        for line in (raw_uri_list or "").splitlines():
            uri = line.strip()
            if not uri or uri.startswith("#"):
                continue
            if uri.lower().startswith("file:"):
                parsed = urlparse(uri)
                path = unquote(parsed.path or "")
                if parsed.netloc:
                    path = f"//{parsed.netloc}{path}"
                elif re.match(r"^/[A-Za-z]:/", path):
                    path = path[1:]
                path = path.replace("/", os.sep)
            else:
                path = unquote(uri)
            if path:
                paths.append(os.path.normpath(path))
        return paths

    def handle_dropped_uri_list(self, raw_uri_list: str):
        self.handle_dropped_paths(self._paths_from_uri_list(raw_uri_list))

    def handle_dropped_paths(self, paths):
        self._drop_handling = True
        opened = False
        try:
            dropped_dirs = []
            dropped_files = []

            for p in paths:
                if os.path.isdir(p):
                    dropped_dirs.append(p)
                elif os.path.isfile(p) and p.lower().endswith(VALID_EXTENSIONS):
                    dropped_files.append(p)

            if dropped_dirs:
                self.load_from_folder_path(dropped_dirs[0])
                opened = True
                return
            if not dropped_files:
                return
            if len(dropped_files) == 1:
                p = dropped_files[0]
                self.open_single_image_fast(p)
                opened = True
            else:
                self.current_loaded_folder = None
                self.load_images_list(dropped_files)
                if self.current_file_list:
                    self.show_image_detail(self.current_file_list[0])
                    opened = True
        except Exception as e:
            print("Drop error:", e)
        finally:
            self._drop_handling = False
            if opened:
                QTimer.singleShot(0, self.restore_after_external_open)


    def open_startup_paths(self, raw_paths):
        """Open files or folders passed on the command line (e.g. double-clicking an image in Windows Explorer)."""
        if not raw_paths:
            return
        valid_paths = []
        for raw in raw_paths:
            if not raw:
                continue
            path = os.path.normpath(os.path.abspath(raw))
            if os.path.exists(path):
                valid_paths.append(path)
        if valid_paths:
            self.handle_dropped_paths(valid_paths)

    def open_single_image_fast(self, target_path: str):
        """Immediately open a single image in full detail view while preparing its sibling folder in the background."""
        if not target_path or not os.path.isfile(target_path):
            return

        target_norm = os.path.normpath(os.path.abspath(target_path))
        folder_path = os.path.normpath(os.path.dirname(target_norm))
        self.stop_slideshow(sync_fullscreen_detail=False)
        self.cancel_thumbnail_loading()

        try:
            files = [
                os.path.normpath(os.path.join(folder_path, f))
                for f in os.listdir(folder_path)
                if f.lower().endswith(VALID_EXTENSIONS)
            ]
        except OSError:
            files = [target_norm]

        if not any(os.path.normcase(p) == os.path.normcase(target_norm) for p in files):
            files.append(target_norm)

        sorted_files = self.apply_sort(files)
        # Ensure exact canonical match for current_index lookup
        matched_target = next(
            (p for p in sorted_files if os.path.normcase(p) == os.path.normcase(target_norm)),
            target_norm,
        )

        self._updating_filter_widgets = True
        try:
            if hasattr(self, "metadata_search_edit"):
                self.metadata_search_edit.clear()
                self.model_filter_combo.setCurrentIndex(0)
                self.lora_filter_combo.setCurrentIndex(0)
                self.metadata_status_combo.setCurrentIndex(0)
        finally:
            self._updating_filter_widgets = False

        self.current_loaded_folder = folder_path
        self.record_recent_folder(folder_path)
        self._all_loaded_file_list = sorted_files
        self.current_file_list = list(sorted_files)
        self._pending_restore_path = matched_target
        self._grid_current_path = matched_target

        self.list_widget.clear()
        self._grid_items_by_path = {}
        self._blank_thumbnail_icon = QIcon()
        self._clear_detail_prefetch_cache()
        self._grid_thumbnails_deferred = True
        self.set_grid_placeholder_state(False)
        self.show_image_detail(matched_target)

    def _activate_deferred_grid_loading(self):
        if not self._grid_thumbnails_deferred:
            return
        self._grid_thumbnails_deferred = False
        if self.current_loaded_folder and self._all_loaded_file_list:
            self.prune_thumbnail_cache_for_folder(self.current_loaded_folder, self._all_loaded_file_list)
        self.reset_metadata_search_index(self._all_loaded_file_list)
        self.list_widget.clear()
        self._grid_items_by_path = {}
        self._blank_thumbnail_icon = QIcon()
        self._populate_grid_placeholders()
        self.update_metadata_result_count()
        self.update_grid_for_width()
        if 0 <= self.current_index < self.list_widget.count():
            self._select_grid_index(self.current_index, scroll=False)
        self._suppress_thumbnail_toast = False
        self.start_thumbnail_loader()

    def _clear_detail_prefetch_cache(self):
        self._detail_prefetch_request_id += 1
        self._detail_prefetch_cache.clear()
        self._detail_prefetch_inflight.clear()

    def _invalidate_detail_prefetch_for_path(self, path: str | None):
        if not path:
            return
        norm = os.path.normcase(os.path.normpath(path))
        stale_keys = [k for k in self._detail_prefetch_cache if k[0] == norm]
        for k in stale_keys:
            self._detail_prefetch_cache.pop(k, None)
        self._detail_prefetch_inflight = {k for k in self._detail_prefetch_inflight if k[0] != norm}

    def _detail_prefetch_key(self, path: str, signature=None):
        if not path:
            return None
        sig = signature if signature is not None else self._get_file_signature(path)
        if not sig:
            return None
        return (os.path.normcase(os.path.normpath(path)), sig[0], sig[1])

    def _get_prefetched_detail_image(self, path: str):
        key = self._detail_prefetch_key(path)
        if not key:
            return None
        entry = self._detail_prefetch_cache.get(key)
        if entry is None:
            return None
        self._detail_prefetch_cache.move_to_end(key)
        return entry

    def _put_prefetched_detail_image(self, path: str, signature, qimg: QImage, w: int, h: int):
        if qimg is None or qimg.isNull():
            return
        key = self._detail_prefetch_key(path, signature)
        if not key:
            return
        self._detail_prefetch_cache[key] = (qimg, w, h)
        self._detail_prefetch_cache.move_to_end(key)
        while len(self._detail_prefetch_cache) > self._detail_prefetch_max_items:
            self._detail_prefetch_cache.popitem(last=False)

    def _on_detail_prefetch_ready(self, request_id: int, path: str, signature, qimg: QImage, w: int, h: int):
        key = self._detail_prefetch_key(path, signature)
        if key:
            self._detail_prefetch_inflight.discard(key)
        if request_id != self._detail_prefetch_request_id:
            return
        self._put_prefetched_detail_image(path, signature, qimg, w, h)

    def _schedule_detail_prefetch(self):
        if self.stacked_widget.currentIndex() != 1 or not self.current_file_list or self.current_index < 0:
            return
        self._detail_prefetch_request_id += 1
        req_id = self._detail_prefetch_request_id
        total = len(self.current_file_list)
        candidate_indices = []
        for offset in (1, -1, 2):
            idx = self.current_index + offset
            if 0 <= idx < total:
                candidate_indices.append(idx)
        for idx in candidate_indices:
            neighbor_path = self.current_file_list[idx]
            sig = self._get_file_signature(neighbor_path)
            key = self._detail_prefetch_key(neighbor_path, sig)
            if not key or key in self._detail_prefetch_cache or key in self._detail_prefetch_inflight:
                continue
            self._detail_prefetch_inflight.add(key)
            task = _DetailPrefetchTask(
                req_id,
                neighbor_path,
                sig,
                lambda rid: rid != self._detail_prefetch_request_id,
            )
            task.signals.ready.connect(self._on_detail_prefetch_ready)
            self._detail_prefetch_pool.start(task)

    # ---------- Open files / folders ----------
    def open_files_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Images",
            "",
            IMAGE_FILE_DIALOG_FILTER
        )
        if not files:
            return
        if len(files) == 1:
            self.open_single_image_fast(files[0])
        else:
            self.current_loaded_folder = None
            self.load_images_list(files)
            self.show_image_detail(files[0])
        QTimer.singleShot(0, self.restore_after_external_open)

    def open_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder:
            self.load_from_folder_path(folder)

    def update_fab_visibility(self):
        if not hasattr(self, "fab_container"):
            return
        if self.stacked_widget.currentIndex() == 0 and len(self.current_file_list) > 0:
            self.fab_container.show()
            self.sort_fab.show()
            if getattr(self, "current_loaded_folder", None):
                self.refresh_fab.show()
                self.fab_separator.show()
            else:
                self.refresh_fab.hide()
                self.fab_separator.hide()
            self.fab_container.adjustSize()
            self.position_sort_fab()
        else:
            self.fab_container.hide()


    def position_sort_fab(self):
        if not hasattr(self, "fab_container"):
            return
        if self.stacked_widget.currentIndex() != 0:
            return

        rect = self.list_widget.geometry()
        sb = self.list_widget.verticalScrollBar()
        sb_w = sb.sizeHint().width() if sb and sb.isVisible() else 0

        self.fab_container.adjustSize()
        margin = 16
        x = rect.x() + rect.width() - sb_w - self.fab_container.width() - margin
        x += 8
        y = rect.y() + margin

        x = max(0, x)
        y = max(0, y)
        self.fab_container.move(x, y)

    def refresh_folder(self):
        if getattr(self, "current_loaded_folder", None) and os.path.isdir(self.current_loaded_folder):
            self.capture_grid_restore_anchor()
            selected_paths = [it.data(Qt.ItemDataRole.UserRole) for it in self.list_widget.selectedItems()]
            cur_item = self.list_widget.currentItem()
            current_path = cur_item.data(Qt.ItemDataRole.UserRole) if cur_item else None

            self._pending_restore_selected_paths = list(selected_paths)
            self._pending_restore_path = current_path
            self.load_from_folder_path(self.current_loaded_folder)





    def set_sort_mode(self, mode):
        if mode not in ("name_natural", "mtime"):
            return
        if self.sort_mode == mode:
            return
        self.sort_mode = mode
        self.settings.setValue("sort_mode", mode)

        if self.sort_mode == "mtime":
            self.sort_mtime_action.setChecked(True)
        else:
            self.sort_name_action.setChecked(True)

        if not self.current_file_list:
            return

        selected_paths = [it.data(Qt.ItemDataRole.UserRole) for it in self.list_widget.selectedItems()]
        cur_item = self.list_widget.currentItem()
        selected_path = cur_item.data(Qt.ItemDataRole.UserRole) if cur_item else None

        self.capture_grid_restore_anchor()
        self._pending_restore_selected_paths = list(selected_paths)
        self._pending_restore_path = selected_path
        self._all_loaded_file_list = self.apply_sort(self._all_loaded_file_list)
        self.current_file_list = self.metadata_search_index.filter(
            self._all_loaded_file_list,
            query=self.metadata_search_edit.text(),
            model=self._combo_current_data(self.model_filter_combo),
            lora=self._combo_current_data(self.lora_filter_combo),
            metadata_status=self._combo_current_data(self.metadata_status_combo),
        )
        self.current_index = self.current_file_list.index(selected_path) if selected_path in self.current_file_list else -1

        self.list_widget.clear()
        self._grid_items_by_path = {}
        self._blank_thumbnail_icon = QIcon()
        self.set_grid_placeholder_state(False)
        self.update_metadata_result_count()
        self.update_fab_visibility()
        if self.current_file_list:
            self._populate_grid_placeholders()
            if self.current_index >= 0:
                self._select_grid_index(self.current_index, scroll=False)
            self.start_thumbnail_loader()
        else:
            self.set_grid_placeholder_state(True)
        if self._loading_in_progress:
            self.show_toast(self.tr('loading'), duration=0)
        else:
            self.hide_toast()





    def _select_grid_index(self, idx, scroll=True):
        if 0 <= idx < self.list_widget.count():
            self.current_index = idx
            item = self.list_widget.item(idx)
            self.list_widget.setCurrentItem(item)
            if scroll:
                self.list_widget.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtTop)

    def on_grid_current_item_changed(self, current, previous):
        if current is None:
            return
        path = current.data(Qt.ItemDataRole.UserRole)
        if not path:
            return
        normalized = os.path.normpath(path)
        self._grid_current_path = normalized
        if self.stacked_widget.currentIndex() == 0:
            try:
                self.current_index = self.current_file_list.index(normalized)
            except ValueError:
                pass

    def _find_current_grid_item(self):
        if not hasattr(self, 'list_widget') or self.list_widget.count() <= 0:
            return None

        if self._pending_restore_path:
            normalized_pending = os.path.normpath(self._pending_restore_path)
            item = self._grid_items_by_path.get(normalized_pending)
            if item is not None:
                try:
                    self.current_index = self.current_file_list.index(normalized_pending)
                except ValueError:
                    pass
                return item

        if self.current_image_path:
            normalized = os.path.normpath(self.current_image_path)
            item = self._grid_items_by_path.get(normalized)
            if item is not None:
                try:
                    self.current_index = self.current_file_list.index(normalized)
                except ValueError:
                    pass
                return item

        if self.stacked_widget.currentIndex() == 0:
            current_item = self.list_widget.currentItem()
            if current_item is not None:
                current_path = current_item.data(Qt.ItemDataRole.UserRole)
                if current_path:
                    normalized_current = os.path.normpath(current_path)
                    try:
                        self.current_index = self.current_file_list.index(normalized_current)
                    except ValueError:
                        pass
                    return current_item

        if self._grid_current_path:
            normalized_grid_current = os.path.normpath(self._grid_current_path)
            item = self._grid_items_by_path.get(normalized_grid_current)
            if item is not None:
                try:
                    self.current_index = self.current_file_list.index(normalized_grid_current)
                except ValueError:
                    pass
                return item

        if 0 <= self.current_index < self.list_widget.count():
            item = self.list_widget.item(self.current_index)
            if item is not None:
                return item

        return self.list_widget.currentItem()

    def _grid_column_count(self):
        if not hasattr(self, 'list_widget'):
            return 1
        viewport_width = max(1, self.list_widget.viewport().width())
        spacing = max(0, self.list_widget.spacing())
        grid_width = self.list_widget.gridSize().width()
        if grid_width <= 0:
            grid_width = self.grid_item_min_width
        return max(1, (viewport_width + spacing) // max(1, grid_width + spacing))

    def capture_grid_restore_anchor(self):
        if self.stacked_widget.currentIndex() != 0:
            return
        if not hasattr(self, 'list_widget') or self.list_widget.count() <= 0:
            return
        item = self.list_widget.currentItem() or self._find_current_grid_item()
        if item is None:
            return
        rect = self.list_widget.visualItemRect(item)
        viewport = self.list_widget.viewport()
        if not rect.isValid() or rect.height() <= 0:
            return
        viewport_rect = viewport.rect()
        if rect.bottom() < viewport_rect.top() or rect.top() > viewport_rect.bottom():
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        if not path:
            return
        row_height = max(1, self.list_widget.gridSize().height() or rect.height())
        row = max(0, rect.top() // row_height)
        self._grid_restore_anchor_valid = True
        self._grid_restore_anchor_path = os.path.normpath(path)
        self._grid_restore_anchor_row = row
        self._grid_restore_anchor_row_offset = rect.top() - (row * row_height)
        self._grid_restore_anchor_cols = self._grid_column_count()

    def schedule_grid_restore(self, delay=80):
        if self.stacked_widget.currentIndex() != 0:
            return
        if hasattr(self, '_grid_restore_timer'):
            self._grid_restore_timer.start(max(0, delay))

    def _finalize_grid_anchor_adjust(self, item, expected_top, top=True):
        if self.stacked_widget.currentIndex() != 0:
            self._grid_resize_restore_active = False
            return
        rect = self.list_widget.visualItemRect(item)
        if not rect.isValid() or rect.height() <= 0:
            if top:
                self.list_widget.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtTop)
            self._grid_resize_restore_active = False
            return
        delta = rect.top() - expected_top
        if delta:
            sb = self.list_widget.verticalScrollBar()
            sb.setValue(sb.value() + delta)
        self.list_widget.scrollToItem(item, QAbstractItemView.ScrollHint.EnsureVisible)
        self._ensure_grid_item_still_visible(item, top=top)
        self._grid_resize_restore_active = False

    def _ensure_grid_item_still_visible(self, item, top=False):
        if item is None or self.stacked_widget.currentIndex() != 0:
            return
        rect = self.list_widget.visualItemRect(item)
        viewport_rect = self.list_widget.viewport().rect()
        if not rect.isValid() or rect.height() <= 0:
            hint = QAbstractItemView.ScrollHint.PositionAtTop if top else QAbstractItemView.ScrollHint.EnsureVisible
            self.list_widget.scrollToItem(item, hint)
            return
        if rect.bottom() < viewport_rect.top() or rect.top() > viewport_rect.bottom():
            hint = QAbstractItemView.ScrollHint.PositionAtTop if top else QAbstractItemView.ScrollHint.EnsureVisible
            self.list_widget.scrollToItem(item, hint)

    def ensure_current_grid_item_visible(self, top=True, delay=0):
        def apply_visibility():
            if self.stacked_widget.currentIndex() != 0:
                self._grid_resize_restore_active = False
                return
            item = self._find_current_grid_item()
            if item is None:
                self._grid_resize_restore_active = False
                return
            previous = self.list_widget.blockSignals(True)
            self.list_widget.setCurrentItem(item)
            self.list_widget.blockSignals(previous)

            target_path = item.data(Qt.ItemDataRole.UserRole)
            use_anchor = (
                self._grid_restore_anchor_valid and
                target_path and
                os.path.normpath(target_path) == self._grid_restore_anchor_path
            )

            if not use_anchor:
                hint = (
                    QAbstractItemView.ScrollHint.PositionAtTop
                    if top else
                    QAbstractItemView.ScrollHint.EnsureVisible
                )
                self.list_widget.scrollToItem(item, hint)
                self._grid_resize_restore_active = False
                return

            try:
                target_index = self.current_file_list.index(os.path.normpath(target_path))
            except ValueError:
                target_index = self.list_widget.row(item)

            cols = max(1, self._grid_column_count())
            target_row = max(0, target_index // cols)
            anchor_row = max(0, int(self._grid_restore_anchor_row))
            row_height = max(1, self.list_widget.gridSize().height() or item.sizeHint().height())
            desired_top_row = max(0, target_row - anchor_row)
            reference_index = min(max(0, desired_top_row * cols), self.list_widget.count() - 1)
            reference_item = self.list_widget.item(reference_index)
            if reference_item is None:
                self.list_widget.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtTop)
                return

            self.list_widget.scrollToItem(reference_item, QAbstractItemView.ScrollHint.PositionAtTop)
            expected_top = anchor_row * row_height + self._grid_restore_anchor_row_offset

            def adjust_anchor():
                if self.stacked_widget.currentIndex() != 0:
                    return
                rect = self.list_widget.visualItemRect(item)
                if not rect.isValid() or rect.height() <= 0:
                    if top:
                        self.list_widget.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtTop)
                    self._grid_resize_restore_active = False
                    return
                sb = self.list_widget.verticalScrollBar()
                delta = rect.top() - expected_top
                if delta:
                    sb.setValue(sb.value() + delta)
                self.list_widget.scrollToItem(item, QAbstractItemView.ScrollHint.EnsureVisible)
                self._ensure_grid_item_still_visible(item, top=top)
                QTimer.singleShot(0, lambda: self._finalize_grid_anchor_adjust(item, expected_top, top))

            QTimer.singleShot(0, adjust_anchor)

        if delay > 0:
            QTimer.singleShot(delay, apply_visibility)
        else:
            apply_visibility()

    def show_sort_menu(self):
        if not hasattr(self, "sort_menu"):
            return
            
        import time
        # If the menu just closed within 200 ms due to focus loss, this click was for closing it, so do not reopen it.
        if time.time() - getattr(self, '_sort_menu_last_hide_time', 0.0) < 0.2:
            return
        
        
        self.sort_name_action.setChecked(self.sort_mode == "name_natural")
        self.sort_mtime_action.setChecked(self.sort_mode == "mtime")

        br = self.sort_fab.mapToGlobal(self.sort_fab.rect().bottomRight())
        menu_size = self.sort_menu.sizeHint()
        
        x = br.x() - menu_size.width()
        y = br.y() + 6

        x = max(0, x)
        y = max(0, y)

        self.sort_menu.popup(QPoint(x, y))

    def load_from_folder_path(self, folder_path):
        if not os.path.isdir(folder_path):
            return
        files = [
            os.path.normpath(os.path.join(folder_path, f))
            for f in os.listdir(folder_path)
            if f.lower().endswith(VALID_EXTENSIONS)
        ]
        self.current_loaded_folder = os.path.normpath(folder_path)
        self.record_recent_folder(self.current_loaded_folder)
        self.prune_thumbnail_cache_for_folder(self.current_loaded_folder, files)
        self.load_images_list(files)
    def apply_sort(self, files):
        if not files:
            return []
        if self.sort_mode == "mtime":
            def safe_mtime(p):
                try: return os.path.getctime(p)
                except: return 0
            return sorted(files, key=safe_mtime, reverse=True)
        else: # "name_natural"
            def natural_key(p):
                basename = os.path.basename(p).lower()
                return [int(text) if text.isdigit() else text for text in re.split(r'(\d+)', basename)]
            return sorted(files, key=natural_key)

    def start_thumbnail_loader(self):
        self.cancel_thumbnail_loading()
        self._loading_request_id += 1
        self._pending_thumbnail_updates = []
        self.loader_thread = None

        if not self.current_file_list:
            self._thumbnail_session = None
            self._loading_in_progress = False
            return

        session = ThumbnailLoadSession(self._loading_request_id)
        self._thumbnail_session = session
        self._thumbnail_tasks_remaining = 0

        render_size, dpr = self._thumbnail_render_params()
        ordered_indices = self._prioritized_thumbnail_indices()
        for idx in ordered_indices:
            path = self.current_file_list[idx]
            signature = self._get_file_signature(path)
            cache_key = self._make_thumbnail_cache_key(path, signature, render_size[0])
            memory_pixmap = self._get_memory_thumbnail(cache_key)
            if memory_pixmap is not None:
                self.add_thumbnail_item(path, memory_pixmap)
                self._touch_thumbnail_cache_entry(cache_key)
                continue

            cache_file = self._thumbnail_cache_file(cache_key)
            task = ThumbnailTask(session, idx, path, cache_key, cache_file, signature, render_size=render_size, dpr=dpr)
            task.signals.result.connect(self.queue_thumbnail_update)
            task.signals.finished.connect(self.on_thumbnail_task_finished)
            self._thumbnail_tasks_remaining += 1
            self.thumbnail_pool.start(task)

        self._loading_in_progress = self._thumbnail_tasks_remaining > 0
        if not self._loading_in_progress:
            self.on_thumbnails_load_finished()


    # ---------- Load image list ----------
    def load_images_list(self, file_paths):
        self.stop_slideshow(sync_fullscreen_detail=False)
        self._grid_thumbnails_deferred = False
        self._clear_detail_prefetch_cache()
        normalized = [os.path.normpath(p) for p in file_paths]
        seen = set()
        unique_paths = []
        for p in normalized:
            if p not in seen:
                seen.add(p)
                unique_paths.append(p)

        previous_current = None
        cur_item = self.list_widget.currentItem() if hasattr(self, 'list_widget') else None
        if cur_item:
            previous_current = cur_item.data(Qt.ItemDataRole.UserRole)
        elif self.current_image_path:
            previous_current = self.current_image_path

        self._all_loaded_file_list = self.apply_sort(unique_paths)
        self.reset_metadata_search_index(self._all_loaded_file_list)
        self.list_widget.set_highlight_query(self.metadata_search_edit.text() if hasattr(self, "metadata_search_edit") else "")
        self.current_file_list = self.metadata_search_index.filter(
            self._all_loaded_file_list,
            query=self.metadata_search_edit.text() if hasattr(self, "metadata_search_edit") else "",
            model=self._combo_current_data(self.model_filter_combo) if hasattr(self, "model_filter_combo") else "",
            lora=self._combo_current_data(self.lora_filter_combo) if hasattr(self, "lora_filter_combo") else "",
            metadata_status=self._combo_current_data(self.metadata_status_combo) if hasattr(self, "metadata_status_combo") else "all",
        )
        self.list_widget.clear()
        self._grid_items_by_path = {}
        self._blank_thumbnail_icon = QIcon()

        if self._pending_restore_path is None and previous_current in self.current_file_list:
            self._pending_restore_path = previous_current
        if self._pending_restore_selected_paths:
            self._pending_restore_selected_paths = [p for p in self._pending_restore_selected_paths if p in self.current_file_list]

        if self._pending_restore_path in self.current_file_list:
            self.current_index = self.current_file_list.index(self._pending_restore_path)
        else:
            self.current_index = -1

        if self._grid_restore_anchor_valid:
            anchor_target = self._pending_restore_path or self.current_image_path
            if anchor_target and anchor_target in self.current_file_list:
                self._grid_restore_anchor_path = os.path.normpath(anchor_target)
            else:
                self._grid_restore_anchor_valid = False
                self._grid_restore_anchor_path = None

        self.set_grid_placeholder_state(not bool(self.current_file_list))
        self.update_metadata_result_count()
        self.update_fab_visibility()
        self.update_metadata_search_visibility()

        if not self.current_file_list:
            self.cancel_thumbnail_loading()
            self.loader_thread = None
            self.hide_toast()
            self.show_grid()
            self.update_action_states()
            QTimer.singleShot(0, self.update_grid_for_width)
            return

        self._populate_grid_placeholders()
        self.show_grid()
        self.update_fab_visibility()
        self.update_action_states()
        QTimer.singleShot(0, self.update_grid_for_width)

        self.start_thumbnail_loader()
        if self._loading_in_progress:
            self.show_toast(self.tr('loading'), duration=0)
        else:
            self.hide_toast()


    def on_thumbnails_load_finished(self, thread=None):
        if self._thumbnail_session is not None and self._thumbnail_session.cancelled:
            return

        self._loading_in_progress = False
        self.loader_thread = None
        restored_item = None
        restore_path = self._pending_restore_path
        if restore_path is None and self.current_image_path in self.current_file_list:
            restore_path = self.current_image_path

        if restore_path and restore_path in self.current_file_list:
            idx = self.current_file_list.index(restore_path)
            if 0 <= idx < self.list_widget.count():
                self.current_index = idx
                restored_item = self.list_widget.item(idx)
                self.list_widget.setCurrentItem(restored_item)

        if self._pending_restore_selected_paths:
            selected_set = set(self._pending_restore_selected_paths)
            for idx in range(self.list_widget.count()):
                item = self.list_widget.item(idx)
                item.setSelected(item.data(Qt.ItemDataRole.UserRole) in selected_set)
                if restored_item is None and item.isSelected():
                    restored_item = item

        self._pending_restore_path = None
        self._pending_restore_selected_paths = []
        self._thumbnail_session = None
        self.save_thumbnail_cache_index()
        self.schedule_thumbnail_cache_cleanup(THUMBNAIL_IDLE_CLEANUP_DELAY_MS)

        if self.stacked_widget.currentIndex() == 0:
            if restored_item is not None:
                self.schedule_grid_restore(80)
            if self._suppress_thumbnail_toast:
                self.hide_toast()
            else:
                self.show_toast(self.tr('load_done'), duration=2000)
        else:
            self.hide_toast()
        self._suppress_thumbnail_toast = False


    def add_thumbnail_item(self, path, pixmap):
        item = self._grid_items_by_path.get(path)
        if item is None:
            return
        item.setIcon(QIcon(pixmap))

    def on_thumbnail_clicked(self, item):
        self.show_image_detail(item.data(Qt.ItemDataRole.UserRole))

    def _detail_metadata_cache_key(self, path):
        signature = self._get_file_signature(path)
        if not signature:
            return None
        return (os.path.normpath(path), signature[0], signature[1])

    def _remember_detail_metadata(self, cache_key, metadata):
        if not cache_key:
            return metadata
        self._detail_metadata_cache[cache_key] = metadata
        if len(self._detail_metadata_cache) > 64:
            oldest_key = next(iter(self._detail_metadata_cache))
            self._detail_metadata_cache.pop(oldest_key, None)
        return metadata

    def _load_detail_metadata(self, path, pil_image=None):
        cache_key = self._detail_metadata_cache_key(path)
        if pil_image is None and cache_key in self._detail_metadata_cache:
            return self._detail_metadata_cache[cache_key]
        if pil_image is not None:
            metadata = self.parse_metadata(pil_image, path, pil_image.width, pil_image.height)
            return self._remember_detail_metadata(cache_key, metadata)
        with Image.open(path) as img:
            metadata = self.parse_metadata(img, path, img.width, img.height)
        return self._remember_detail_metadata(cache_key, metadata)

    def _render_detail_fit_pixmap(self, pil_image):
        view_w = self.image_scroll.viewport().width()
        view_h = self.image_scroll.viewport().height()
        if view_w <= 50:
            return None
        dpr = self.image_label.devicePixelRatio()
        target_w = int((view_w - 40) * dpr)
        target_h = int((view_h - 40) * dpr)
        pixmap = pil2pixmap(pil_image)
        scaled = pixmap.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        return scaled

    def _load_detail_bundle(self, path):
        try:
            with Image.open(path) as img:
                metadata = self._load_detail_metadata(path, pil_image=img)
                scaled = self._render_detail_fit_pixmap(img)
            return metadata, scaled
        except Exception:
            return None, None

    # ---------- Show detail ----------
    def show_image_detail(self, path, keep_view=False):
        if not path or not os.path.exists(path):
            return
        norm_next = os.path.normpath(path)
        if not keep_view or (self._pending_rotation_path and self._pending_rotation_path != norm_next):
            self.flush_pending_rotation_save(show_feedback=False)

        if hasattr(self, 'fab_container'):
            self.fab_container.hide()
        path = os.path.normpath(path)
        if self.stacked_widget.currentIndex() == 0:
            self.capture_grid_restore_anchor()
        elif self._grid_restore_anchor_valid and path in self.current_file_list:
            self._grid_restore_anchor_path = path
        self.current_image_path = path
        if self._loading_in_progress and path in self.current_file_list and self._pending_restore_path is None:
            self._pending_restore_path = path
        if not keep_view:
            self.reset_zoom_state()

        self.stacked_widget.setCurrentIndex(1)
        self.update_metadata_search_visibility()
        self.hide_toast()
        self.back_action.setEnabled(True)
        QTimer.singleShot(0, self.update_detail_splitter_sizes)

        self.shortcut_prev.setEnabled(True)
        self.shortcut_next.setEnabled(True)

        if path in self.current_file_list:
            self.current_index = self.current_file_list.index(path)
        else:
            self.current_index = -1
        self.update_nav_buttons()
        self.update_action_states()

        if not keep_view:
            QTimer.singleShot(50, lambda: self.display_image_fit(path))
        else:
            self.stop_detail_animation()

        self.update_toolbar_title()
        QTimer.singleShot(0, self.position_detail_nav_buttons)
        if hasattr(self, "btn_metadata_toggle"):
            self.btn_metadata_toggle.setVisible(True)
            self._animate_metadata_toggle_opacity(0.85 if self.metadata_panel_visible else 0.50)

        if self.metadata_panel_visible:
            self._populate_detail_metadata(path)
        else:
            self._rendered_metadata_path = None


    def display_image_fit(self, path):
        try:
            if hasattr(self, "_rotation_save_pool"):
                self._rotation_save_pool.waitForDone(10000)
            view_w = self.image_scroll.viewport().width()
            view_h = self.image_scroll.viewport().height()
            if view_w <= 50:
                QTimer.singleShot(100, lambda: self.display_image_fit(path))
                return

            self.stop_detail_animation()
            self.detail_rotation = 0
            self._unrotated_pixmap = None

            prefetched = self._get_prefetched_detail_image(path)
            if prefetched is not None:
                qimg, img_w, img_h = prefetched
                if hasattr(self, "detail_status_bar"):
                    self.detail_status_bar.set_file_info(path, img_w, img_h)
                self._unrotated_pixmap = QPixmap.fromImage(qimg)
                self.original_pixmap = self._unrotated_pixmap
                if not self.original_pixmap.isNull():
                    fit_w = max(1, view_w - self.zoom_padding)
                    fit_h = max(1, view_h - self.zoom_padding)
                    self.base_scale = min(fit_w / self.original_pixmap.width(), fit_h / self.original_pixmap.height())
                    self.zoom_factor = 1.0
                    self.render_current_zoom()
                    QTimer.singleShot(0, self._schedule_detail_prefetch)
                    return

            img = Image.open(path)
            if getattr(img, 'is_animated', False) and getattr(img, 'n_frames', 1) > 1:
                img_w, img_h = img.size
                if hasattr(self, "detail_status_bar"):
                    self.detail_status_bar.set_file_info(path, img_w, img_h)
                fit_w = max(1, view_w - self.zoom_padding)
                fit_h = max(1, view_h - self.zoom_padding)
                self.zoom_factor = 1.0
                try:
                    frame_w, frame_h = img.size
                    self.base_scale = min(fit_w / max(1, frame_w), fit_h / max(1, frame_h))
                except Exception:
                    self.base_scale = 1.0
                self.sync_detail_status_zoom()
                if self.start_detail_animation(path, img):
                    QTimer.singleShot(0, self._schedule_detail_prefetch)
                    return
                img.close()
                return

            with img:
                oriented = ImageOps.exif_transpose(img)
                img_w, img_h = oriented.size
                if hasattr(self, "detail_status_bar"):
                    self.detail_status_bar.set_file_info(path, img_w, img_h)
                qimg = pil2qimage(oriented)
                self._put_prefetched_detail_image(path, self._get_file_signature(path), qimg, img_w, img_h)
                self._unrotated_pixmap = QPixmap.fromImage(qimg)
                self.original_pixmap = self._unrotated_pixmap

            if self.original_pixmap.isNull():
                return

            fit_w = max(1, view_w - self.zoom_padding)
            fit_h = max(1, view_h - self.zoom_padding)
            self.base_scale = min(fit_w / self.original_pixmap.width(), fit_h / self.original_pixmap.height())
            self.zoom_factor = 1.0
            self.render_current_zoom()
            QTimer.singleShot(0, self._schedule_detail_prefetch)
        except:
            pass

    # ---------- Return to grid ----------
    def show_grid(self):
        self.flush_pending_rotation_save(show_feedback=False)
        restore_path = os.path.normpath(self.current_image_path) if self.current_image_path else None
        if restore_path and restore_path in self.current_file_list:
            self._pending_restore_path = restore_path
            self._grid_current_path = restore_path
            self.current_index = self.current_file_list.index(restore_path)

        self.stop_slideshow(sync_fullscreen_detail=False)
        self.stop_detail_animation()
        self.reset_zoom_state()
        self.stacked_widget.setCurrentIndex(0)
        self.update_metadata_search_visibility()
        QTimer.singleShot(0, self.update_detail_splitter_sizes)
        self.back_action.setEnabled(False)

        if self._grid_thumbnails_deferred and self.current_file_list:
            self._activate_deferred_grid_loading()

        if not self.current_file_list:
            self.set_grid_placeholder_state(True)
            self.hide_toast()
        elif self._loading_in_progress:
            self.set_grid_placeholder_state(False)
            self.show_toast(self.tr('loading'), duration=0)
        else:
            self.set_grid_placeholder_state(False)
            self.hide_toast()

        self.shortcut_prev.setEnabled(False)
        self.shortcut_next.setEnabled(False)

        self.update_action_states()
        if 0 <= self.current_index < self.list_widget.count():
            previous = self.list_widget.blockSignals(True)
            self.list_widget.setCurrentRow(self.current_index)
            self.list_widget.blockSignals(previous)
        QTimer.singleShot(0, self.update_grid_for_width)
        self.schedule_grid_restore(120)


    # ---------- Adaptive grid sizing ----------
    def update_grid_for_width(self):
        self.update_fab_visibility()

        if not hasattr(self, "list_widget"):
            return

        viewport_width = self.list_widget.viewport().width()
        if viewport_width <= 0:
            return

        spacing = self.list_widget.spacing()
        min_unit = self.grid_item_min_width + spacing
        cols = max(1, viewport_width // min_unit)

        total_spacing = (cols + 1) * spacing
        available = max(50, viewport_width - total_spacing)
        item_w = available // cols
        item_w = max(self.grid_item_min_width, item_w)

        new_size = QSize(item_w, self.grid_item_height)
        self.list_widget.setGridSize(new_size)
        for i in range(self.list_widget.count()):
            self.list_widget.item(i).setSizeHint(new_size)

        if self.stacked_widget.currentIndex() == 0:
            self.schedule_grid_restore(80)


    # ---------- Theme + metadata parsing ----------
    def get_theme(self):
        return NativeTheme.DARK if self.dark_mode else NativeTheme.LIGHT



    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.settings.setValue("theme", self.dark_mode)
        self.apply_style()
        if self.stacked_widget.currentIndex() == 1 and self.current_image_path:
            self.show_image_detail(self.current_image_path, keep_view=True)

    def apply_style(self):
        t = self.get_theme()
        btn_color = "rgba(237,240,244,0.78)" if self.dark_mode else "rgba(31,36,48,0.58)"
        btn_hover = "rgba(122,162,199,0.14)" if self.dark_mode else "rgba(44,93,138,0.08)"
        empty_button_bg = t['bg_panel'] if self.dark_mode else "#ffffff"
        empty_button_border = t['border']

        self.setStyleSheet(f"""
            QMainWindow, QWidget {{
                background-color: {t['bg_main']};
                color: {t['text_main']};
                font-family: {NativeTheme.FONT_FAMILY};
            }}
            QWidget#unified_titlebar_container {{
                background-color: {t['bg_main']};
                border-bottom: 1px solid {t['border']};
            }}
            QToolBar {{
                background-color: transparent;
                border: none;
                padding: 2px 2px 2px 2px;
                spacing: 6px;
            }}
            QWidget#toolbar_center_spacer {{
                background-color: transparent;
            }}
            QLabel#toolbar_app_icon {{
                background-color: transparent;
                padding: 0 2px;
            }}
            QLabel#toolbar_title_label {{
                background-color: transparent;
                color: {t['text_sub']};
                font-size: 13px;
                font-weight: 500;
            }}
            QFrame#win_ctrl_separator {{
                background-color: {t['border']};
                margin: 0 4px;
            }}
            QWidget#win_ctrl_container {{
                background-color: transparent;
            }}
            QToolButton#win_ctrl_btn,
            QToolButton#win_close_btn {{
                background-color: transparent;
                border: none;
                border-radius: 7px;
                padding: 0;
            }}
            QToolButton#win_ctrl_btn:hover {{
                background-color: {t['hover']};
            }}
            QToolButton#win_close_btn:hover {{
                background-color: #e81123;
            }}
            QToolButton#win_close_btn:pressed {{
                background-color: #c50f1f;
            }}
            QToolButton {{
                background-color: transparent;
                border-radius: 9px;
                padding: 7px 12px;
                color: {t['text_main']};
                font-size: 13px;
            }}
            QToolButton:hover {{
                background-color: {t['hover']};
            }}
            QToolButton#toolbar_menu_button::menu-button:open {{
                background-color: {t['hover']};
            }}
            QWidget#metadata_search_container {{
                background-color: transparent;
            }}
            QToolButton#metadata_filter_button {{
                background-color: {t['bg_panel']};
                border: 1px solid {t['border']};
                border-radius: 12px;
                padding: 4px;
            }}
            QToolButton#metadata_filter_button:hover {{
                background-color: {t['hover']};
                border: 1px solid {t['accent']};
            }}
            QToolButton#metadata_filter_button::menu-indicator {{
                image: none;
            }}
            QWidget#metadata_filter_panel {{
                background-color: {t['bg_panel']};
            }}
            QLabel#metadata_filter_label {{
                background-color: transparent;
                color: {t['text_sub']};
                font-size: 12px;
                font-weight: 700;
                padding: 2px 2px 0 2px;
            }}
            QLineEdit#metadata_search_edit {{
                background-color: {t['bg_panel']};
                color: {t['text_main']};
                border: 1px solid {t['border']};
                border-radius: 12px;
                padding: 7px 12px;
                font-size: 13px;
                selection-background-color: {t['accent']};
            }}
            QLineEdit#metadata_search_edit:focus {{
                border: 1px solid {t['accent']};
            }}
            QComboBox#metadata_filter_combo {{
                background-color: {t['bg_panel']};
                color: {t['text_main']};
                border: 1px solid {t['border']};
                border-radius: 11px;
                padding: 6px 10px;
                font-size: 13px;
            }}
            QComboBox#metadata_filter_combo:hover {{
                border: 1px solid {t['accent']};
            }}
            QComboBox#metadata_filter_combo::drop-down {{
                border: none;
                width: 18px;
            }}
            QPushButton#metadata_clear_btn {{
                background-color: {t['bg_panel']};
                color: {t['text_sub']};
                border: 1px solid {t['border']};
                border-radius: 11px;
                padding: 6px 12px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#metadata_clear_btn:hover {{
                background-color: {t['hover']};
                color: {t['accent']};
            }}
            QLabel#metadata_result_count {{
                color: {t['text_sub']};
                font-size: 13px;
                font-weight: 600;
                padding: 0 4px;
            }}
            QListWidget {{
                background-color: {t['bg_main']};
                border: none;
                outline: none;
            }}
            QListWidget::item {{
                border-radius: 10px;
                padding: 4px;
                margin: 3px;
                color: {t['text_main']};
            }}
            QListWidget::item:hover {{
                background-color: {t['hover']};
            }}
            QListWidget::item:selected {{
                background-color: {t['selected']};
                color: {t['accent']};
                border: 1px solid {t['accent']};
            }}
            QLabel#empty_hint_label {{
                color: {t['text_main']};
                font-size: 30px;
                font-weight: 300;
                padding: 0 12px;
            }}
            QLabel#empty_subhint_label {{
                color: {t['text_sub']};
                font-size: 14px;
                font-weight: 500;
                padding: 0 12px;
            }}
            QPushButton#empty_action_btn {{
                background-color: {empty_button_bg};
                color: {t['text_main']};
                border: 1px solid {empty_button_border};
                border-radius: 17px;
                padding: 14px 22px;
                min-width: 300px;
                font-size: 16px;
                font-weight: 600;
                text-align: center;
            }}
            QPushButton#empty_action_btn:hover {{
                background-color: {t['hover']};
                color: {t['accent']};
            }}
            QScrollArea#metadata_scroll {{
                background-color: {t['bg_panel']};
                border-left: 1px solid {t['border']};
            }}
            QScrollArea#metadata_scroll > QWidget > QWidget {{
                background-color: transparent;
            }}
            QSplitter::handle {{
                background-color: {t['border']};
            }}
            QScrollBar:vertical {{
                border: none;
                background: {t['bg_main']};
                width: 10px;
                margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: {t['border']};
                border-radius: 5px;
                min-height: 20px;
                margin: 2px;
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
            QPushButton {{
                color: {btn_color};
            }}
            QPushButton:hover {{
                background-color: {btn_hover};
                color: {t['accent']};
            }}
            QMenu {{
                background-color: {t['bg_panel']};
                border: 1px solid {t['border']};
                padding: 5px;
            }}
            QMenu::item {{
                padding: 6px 20px;
                border-radius: 4px;
                color: {t['text_main']};
            }}
            QMenu::item:selected {{
                background-color: {t['accent']};
                color: white;
            }}
        """)
        self.metadata_panel.apply_theme(t, self.dark_mode)
        if hasattr(self, 'zoom_overview'):
            self.zoom_overview.set_dark_mode(self.dark_mode)
            self.update_zoom_overview()
        self.apply_fab_style()
        if hasattr(self, "filter_button"):
            icon_color = "#8FB7DD" if self.dark_mode else "#2C5D8A"
            dpr = max(2.0, self.devicePixelRatioF() or 2.0)
            self.filter_button.setIcon(create_toolbar_icon("filter", icon_color, size=18, dpr=dpr))
            self.position_metadata_search_controls()
        self.update_detail_nav_button_style()
        self.update_metadata_toggle_button_style()
        self.update_window_control_icons()
        if hasattr(self, "theme_button"):
            self.theme_button.set_icon_kind("theme_sun" if self.dark_mode else "theme_moon")
        for btn in getattr(self, "toolbar_expand_buttons", []):
            btn.apply_theme(t, self.dark_mode)
        if hasattr(self, "detail_status_bar"):
            self.detail_status_bar.apply_theme(t, self.dark_mode)
        if hasattr(self, "recent_folders_widget"):
            self.recent_folders_widget.apply_theme(t, self.dark_mode)
        if self._frameless_initialized:
            update_windows_chrome_theme(int(self.winId()), self.dark_mode, t["border"])
        QTimer.singleShot(0, self.update_toolbar_overlays)




    def apply_fab_style(self):
        if not hasattr(self, 'fab_container'):
            return
        t = self.get_theme()

        icon_color = "#F5F6F8" if self.dark_mode else "#111111"
        fab_bg = "#2b3139" if self.dark_mode else "#f7f3eb"
        fab_hover = "#36404b" if self.dark_mode else "#ece4d7"
        dpr = max(2.0, self.devicePixelRatioF() or 2.0)
        self.sort_fab.setIconSize(QSize(18, 18))
        self.refresh_fab.setIconSize(QSize(18, 18))
        self.sort_fab.setIcon(create_toolbar_icon("sort", icon_color, size=18, dpr=dpr))
        self.sort_fab.setToolTip(self.tr('sort'))
        self.refresh_fab.setIcon(create_toolbar_icon("refresh", icon_color, size=18, dpr=dpr))
        self.refresh_fab.setToolTip(self.tr('refresh'))

        self.fab_container.setStyleSheet(
            f"""
            QFrame#fab_container {{
                background-color: {fab_bg};
                border: 1px solid {t['border']};
                border-radius: 16px;
            }}
            """
        )

        btn_style = f"""
            QToolButton#fab_btn {{
                background-color: transparent;
                border: none;
                border-radius: 12px;
                padding: 0px;
                color: {t['text_main']};
            }}
            QToolButton#fab_btn:hover {{
                background-color: {fab_hover};
            }}
            QToolButton#fab_btn:pressed {{
                background-color: {fab_hover};
            }}
            QToolButton#fab_btn::menu-indicator {{
                image: none;
            }}
        """
        self.sort_fab.setStyleSheet(btn_style)
        self.refresh_fab.setStyleSheet(btn_style)
        if hasattr(self, 'fab_separator'):
            self.fab_separator.setStyleSheet(f"background-color: {t['border']};")
