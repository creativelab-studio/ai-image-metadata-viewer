import sys

from PyQt6.QtCore import QPointF, QRectF, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QVBoxLayout,
)

from app.utils.win_frameless import update_windows_chrome_theme


class _CrispComboBox(QComboBox):
    """QComboBox with a native HiDPI antialiased chevron."""

    def __init__(self, arrow_color: str, parent=None):
        super().__init__(parent)
        self._arrow_color = QColor(arrow_color)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(self._arrow_color, 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        cx = self.width() - 14.0
        cy = self.height() / 2.0
        painter.drawLine(QPointF(cx - 3.6, cy - 1.8), QPointF(cx, cy + 2.0))
        painter.drawLine(QPointF(cx, cy + 2.0), QPointF(cx + 3.6, cy - 1.8))
        painter.end()


class _CrispCheckBox(QCheckBox):
    """QCheckBox with a native HiDPI antialiased rounded box and crisp checkmark."""

    def __init__(self, text: str, fill_color: str, bg_color: str, border_color: str, parent=None):
        super().__init__(text, parent)
        self._fill_color = QColor(fill_color)
        self._bg_color = QColor(bg_color)
        self._border_color = QColor(border_color)

    def paintEvent(self, event):
        super().paintEvent(event)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        ind = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, opt, self)
        if not ind.isValid():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = QRectF(ind).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.isChecked():
            painter.setPen(QPen(self._fill_color, 1.0))
            painter.setBrush(self._fill_color)
            painter.drawRoundedRect(box, 5.0, 5.0)
            pen = QPen(QColor(255, 255, 255), 1.9)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            cx = box.center().x()
            cy = box.center().y()
            painter.drawLine(QPointF(cx - 3.6, cy + 0.2), QPointF(cx - 1.0, cy + 2.9))
            painter.drawLine(QPointF(cx - 1.0, cy + 2.9), QPointF(cx + 3.8, cy - 2.6))
        else:
            painter.setPen(QPen(self._border_color, 1.0))
            painter.setBrush(self._bg_color)
            painter.drawRoundedRect(box, 5.0, 5.0)
        painter.end()


def _format_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 * 1024 * 1024:
        val = num_bytes / (1024 * 1024)
        return f"{val:.1f} MB" if val < 100 else f"{val:.0f} MB"
    return f"{num_bytes / (1024 * 1024 * 1024):.2f} GB"


class SettingsDialog(QDialog):
    """Lightweight themed preferences dialog for viewing habits, confirmations, cache, and system defaults."""

    INTERVAL_OPTIONS_MS = (1500, 2000, 2500, 3000, 4000, 5000, 8000, 10000)
    CACHE_LIMIT_OPTIONS_MB = (0, 256, 512, 1024)

    def __init__(
        self,
        tr_func,
        theme: dict,
        dark_mode: bool,
        *,
        wheel_action: str,
        default_metadata_open: bool,
        slideshow_interval_ms: int,
        confirm_delete: bool,
        cache_limit_mb: int = 512,
        cache_stats_fn,
        clear_cache_fn,
        parent=None,
    ):
        super().__init__(parent)
        self._tr = tr_func
        self._theme = theme
        self._dark_mode = bool(dark_mode)
        self._cache_stats_fn = cache_stats_fn
        self._clear_cache_fn = clear_cache_fn
        self.cache_was_cleared = False

        self.setModal(True)
        self.setWindowTitle(self._tr("settings_title"))
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setObjectName("settings_dialog")
        self.setMinimumWidth(480)
        self.setMaximumWidth(540)

        panel_bg = theme["bg_panel"]
        card_bg = "#242a32" if dark_mode else "#fcfaf5"
        input_bg = "#1b2027" if dark_mode else "#ffffff"
        border = theme["border"]
        text_main = theme["text_main"]
        text_sub = theme["text_sub"]
        accent = theme["accent"]
        primary_btn_bg = "#2c5d8a" if dark_mode else accent
        primary_btn_hover = "#366ea2" if dark_mode else "#244e75"
        hover = theme["hover"]

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # --- Section 1: Viewing ---
        viewing_header = QLabel(self._tr("settings_section_viewing"), self)
        viewing_header.setObjectName("settings_section_title")
        root.addWidget(viewing_header)

        viewing_card = QFrame(self)
        viewing_card.setObjectName("settings_card")
        viewing_layout = QVBoxLayout(viewing_card)
        viewing_layout.setContentsMargins(16, 14, 16, 14)
        viewing_layout.setSpacing(12)

        # Mouse wheel behavior
        wheel_row = QHBoxLayout()
        wheel_row.setContentsMargins(0, 0, 0, 0)
        wheel_row.setSpacing(12)
        wheel_label = QLabel(self._tr("settings_wheel_action"), viewing_card)
        wheel_label.setObjectName("settings_label")
        wheel_row.addWidget(wheel_label, 1)

        self.wheel_combo = _CrispComboBox(text_sub, viewing_card)
        self.wheel_combo.setObjectName("settings_combo")
        self.wheel_combo.addItem(self._tr("settings_wheel_zoom"), "zoom")
        self.wheel_combo.addItem(self._tr("settings_wheel_navigate"), "navigate")
        idx_wheel = 1 if wheel_action == "navigate" else 0
        self.wheel_combo.setCurrentIndex(idx_wheel)
        self.wheel_combo.setMinimumWidth(220)
        wheel_row.addWidget(self.wheel_combo)
        viewing_layout.addLayout(wheel_row)

        # Slideshow default interval
        slide_row = QHBoxLayout()
        slide_row.setContentsMargins(0, 0, 0, 0)
        slide_row.setSpacing(12)
        slide_label = QLabel(self._tr("settings_slideshow_interval"), viewing_card)
        slide_label.setObjectName("settings_label")
        slide_row.addWidget(slide_label, 1)

        self.interval_combo = _CrispComboBox(text_sub, viewing_card)
        self.interval_combo.setObjectName("settings_combo")
        best_idx = 2
        best_diff = 10**9
        for i, ms in enumerate(self.INTERVAL_OPTIONS_MS):
            sec = ms / 1000.0
            label = f"{sec:g} s"
            self.interval_combo.addItem(label, ms)
            diff = abs(ms - int(slideshow_interval_ms))
            if diff < best_diff:
                best_diff = diff
                best_idx = i
        self.interval_combo.setCurrentIndex(best_idx)
        self.interval_combo.setMinimumWidth(120)
        slide_row.addWidget(self.interval_combo)
        viewing_layout.addLayout(slide_row)

        # Default metadata drawer state
        self.default_meta_cb = _CrispCheckBox(
            self._tr("settings_default_metadata_open"),
            primary_btn_bg,
            input_bg,
            border,
            viewing_card,
        )
        self.default_meta_cb.setObjectName("settings_checkbox")
        self.default_meta_cb.setChecked(bool(default_metadata_open))
        viewing_layout.addWidget(self.default_meta_cb)

        root.addWidget(viewing_card)

        # --- Section 2: Safety & Cache ---
        safety_header = QLabel(self._tr("settings_section_safety_cache"), self)
        safety_header.setObjectName("settings_section_title")
        root.addWidget(safety_header)

        safety_card = QFrame(self)
        safety_card.setObjectName("settings_card")
        safety_layout = QVBoxLayout(safety_card)
        safety_layout.setContentsMargins(16, 14, 16, 14)
        safety_layout.setSpacing(12)

        self.confirm_delete_cb = _CrispCheckBox(
            self._tr("settings_confirm_delete"),
            primary_btn_bg,
            input_bg,
            border,
            safety_card,
        )
        self.confirm_delete_cb.setObjectName("settings_checkbox")
        self.confirm_delete_cb.setChecked(bool(confirm_delete))
        safety_layout.addWidget(self.confirm_delete_cb)

        cache_limit_row = QHBoxLayout()
        cache_limit_row.setContentsMargins(0, 0, 0, 0)
        cache_limit_row.setSpacing(12)
        cache_limit_label = QLabel(self._tr("settings_cache_limit"), safety_card)
        cache_limit_label.setObjectName("settings_label")
        cache_limit_row.addWidget(cache_limit_label, 1)

        self.cache_limit_combo = _CrispComboBox(text_sub, safety_card)
        self.cache_limit_combo.setObjectName("settings_combo")
        selected_limit_idx = 2
        for idx, mb in enumerate(self.CACHE_LIMIT_OPTIONS_MB):
            if mb == 0:
                label = self._tr("settings_cache_off")
            elif mb >= 1024:
                label = f"{mb // 1024} GB"
            else:
                label = f"{mb} MB"
            self.cache_limit_combo.addItem(label, mb)
            if int(cache_limit_mb) == mb:
                selected_limit_idx = idx
        self.cache_limit_combo.setCurrentIndex(selected_limit_idx)
        self.cache_limit_combo.setMinimumWidth(160)
        cache_limit_row.addWidget(self.cache_limit_combo)
        safety_layout.addLayout(cache_limit_row)

        cache_row = QHBoxLayout()
        cache_row.setContentsMargins(0, 0, 0, 0)
        cache_row.setSpacing(12)

        cache_text_col = QVBoxLayout()
        cache_text_col.setContentsMargins(0, 0, 0, 0)
        cache_text_col.setSpacing(2)
        cache_title = QLabel(self._tr("settings_thumb_cache"), safety_card)
        cache_title.setObjectName("settings_label")
        self.cache_status_label = QLabel("", safety_card)
        self.cache_status_label.setObjectName("settings_sub_label")
        self.cache_status_label.setWordWrap(True)
        cache_text_col.addWidget(cache_title)
        cache_text_col.addWidget(self.cache_status_label)
        cache_row.addLayout(cache_text_col, 1)

        self.clear_cache_btn = QPushButton(self._tr("settings_clear_cache"), safety_card)
        self.clear_cache_btn.setObjectName("settings_secondary_btn")
        self.clear_cache_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_cache_btn.clicked.connect(self._on_clear_cache)
        cache_row.addWidget(self.clear_cache_btn)
        safety_layout.addLayout(cache_row)

        root.addWidget(safety_card)

        # --- Section 3: Windows System Integration ---
        if sys.platform == "win32":
            sys_card = QFrame(self)
            sys_card.setObjectName("settings_card")
            sys_layout = QHBoxLayout(sys_card)
            sys_layout.setContentsMargins(16, 12, 16, 12)
            sys_layout.setSpacing(12)

            sys_col = QVBoxLayout()
            sys_col.setContentsMargins(0, 0, 0, 0)
            sys_col.setSpacing(2)
            sys_title = QLabel(self._tr("settings_default_apps"), sys_card)
            sys_title.setObjectName("settings_label")
            sys_hint = QLabel(self._tr("settings_default_apps_hint"), sys_card)
            sys_hint.setObjectName("settings_sub_label")
            sys_hint.setWordWrap(True)
            sys_col.addWidget(sys_title)
            sys_col.addWidget(sys_hint)
            sys_layout.addLayout(sys_col, 1)

            default_apps_btn = QPushButton(self._tr("settings_open_default_apps"), sys_card)
            default_apps_btn.setObjectName("settings_secondary_btn")
            default_apps_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            default_apps_btn.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl("ms-settings:defaultapps"))
            )
            sys_layout.addWidget(default_apps_btn)
            root.addWidget(sys_card)

        # --- Bottom buttons ---
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 4, 0, 0)
        btn_row.setSpacing(10)
        btn_row.addStretch(1)

        self.cancel_btn = QPushButton(self._tr("cancel"), self)
        self.cancel_btn.setObjectName("settings_cancel_btn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)

        self.save_btn = QPushButton(self._tr("settings_save"), self)
        self.save_btn.setObjectName("settings_save_btn")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setDefault(True)
        self.save_btn.setAutoDefault(True)
        self.save_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.save_btn)
        root.addLayout(btn_row)

        self._refresh_cache_stats()

        self.setStyleSheet(
            f"""
            QDialog#settings_dialog {{
                background-color: {panel_bg};
                color: {text_main};
            }}
            QDialog#settings_dialog QLabel,
            QDialog#settings_dialog QCheckBox {{
                color: {text_main};
                background: transparent;
            }}
            QLabel#settings_section_title {{
                color: {text_sub};
                font-size: 12px;
                font-weight: 700;
                letter-spacing: 0.4px;
                padding-left: 4px;
            }}
            QFrame#settings_card {{
                background-color: {card_bg};
                border: 1px solid {border};
                border-radius: 14px;
            }}
            QLabel#settings_label {{
                font-size: 13px;
                font-weight: 500;
            }}
            QLabel#settings_sub_label {{
                color: {text_sub};
                font-size: 12px;
            }}
            QComboBox#settings_combo {{
                background-color: {input_bg};
                color: {text_main};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 5px 28px 5px 10px;
                font-size: 12px;
                min-height: 22px;
            }}
            QComboBox#settings_combo:hover {{
                border: 1px solid {accent};
            }}
            QComboBox#settings_combo::drop-down {{
                border: none;
                width: 24px;
            }}
            QComboBox#settings_combo::down-arrow {{
                image: none;
            }}
            QComboBox#settings_combo QAbstractItemView {{
                background-color: {card_bg};
                color: {text_main};
                border: 1px solid {border};
                selection-background-color: {primary_btn_bg};
                selection-color: #ffffff;
                outline: none;
            }}
            QCheckBox#settings_checkbox {{
                font-size: 13px;
                spacing: 10px;
            }}
            QCheckBox#settings_checkbox::indicator {{
                width: 17px;
                height: 17px;
                border: none;
                background: transparent;
            }}
            QPushButton#settings_secondary_btn {{
                background-color: {input_bg};
                color: {text_main};
                border: 1px solid {border};
                border-radius: 9px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#settings_secondary_btn:hover {{
                background-color: {hover};
                border: 1px solid {accent};
            }}
            QPushButton#settings_secondary_btn:disabled {{
                color: {text_sub};
            }}
            QPushButton#settings_cancel_btn,
            QPushButton#settings_save_btn {{
                min-width: 92px;
                min-height: 32px;
                padding: 4px 16px;
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#settings_cancel_btn {{
                background-color: {card_bg};
                color: {text_main};
                border: 1px solid {border};
            }}
            QPushButton#settings_cancel_btn:hover {{
                background-color: {hover};
            }}
            QPushButton#settings_save_btn {{
                background-color: {primary_btn_bg};
                color: #ffffff;
                border: 1px solid {primary_btn_bg};
            }}
            QPushButton#settings_save_btn:hover {{
                background-color: {primary_btn_hover};
                border: 1px solid {primary_btn_hover};
            }}
            """
        )

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "win32":
            update_windows_chrome_theme(int(self.winId()), self._dark_mode, self._theme["border"])

    def _refresh_cache_stats(self):
        count, total_bytes = self._cache_stats_fn() if self._cache_stats_fn else (0, 0)
        self.cache_status_label.setText(
            self._tr("settings_cache_usage").format(_format_bytes(total_bytes), count)
        )
        self.clear_cache_btn.setEnabled(count > 0 or total_bytes > 0)

    def _on_clear_cache(self):
        if self._clear_cache_fn:
            self._clear_cache_fn()
            self.cache_was_cleared = True
        self._refresh_cache_stats()

    def values(self) -> dict:
        return {
            "wheel_action": self.wheel_combo.currentData() or "zoom",
            "default_metadata_open": self.default_meta_cb.isChecked(),
            "slideshow_interval_ms": int(self.interval_combo.currentData() or 2500),
            "confirm_delete": self.confirm_delete_cb.isChecked(),
            "thumbnail_cache_limit_mb": int(
                self.cache_limit_combo.currentData()
                if self.cache_limit_combo.currentData() is not None
                else 512
            ),
        }
