import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class _ElidedLabel(QLabel):
    def __init__(self, text: str = "", elide_mode=Qt.TextElideMode.ElideRight, parent=None):
        super().__init__(parent)
        self._full_text = text
        self._elide_mode = elide_mode
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._update_elided_text()

    def set_full_text(self, text: str):
        self._full_text = text or ""
        self._update_elided_text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_text()

    def _update_elided_text(self):
        avail = max(40, self.width() - 2)
        metrics = QFontMetrics(self.font())
        super().setText(metrics.elidedText(self._full_text, self._elide_mode, avail))


class RecentFolderCard(QFrame):
    clicked = pyqtSignal(str)
    removed = pyqtSignal(str)

    def __init__(self, folder_path: str, remove_tooltip: str = "", parent=None):
        super().__init__(parent)
        self.folder_path = os.path.normpath(folder_path)
        self.setObjectName("recent_folder_card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.folder_path)
        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.setSpacing(10)

        icon_label = QLabel("📁", self)
        icon_label.setObjectName("recent_folder_icon")
        icon_label.setFixedWidth(22)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_label)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        folder_name = os.path.basename(self.folder_path.rstrip("\\/")) or self.folder_path
        parent_dir = os.path.dirname(self.folder_path.rstrip("\\/")) or self.folder_path

        self.name_label = _ElidedLabel(folder_name, Qt.TextElideMode.ElideRight, self)
        self.name_label.setObjectName("recent_folder_name")
        text_col.addWidget(self.name_label)

        self.path_label = _ElidedLabel(parent_dir, Qt.TextElideMode.ElideMiddle, self)
        self.path_label.setObjectName("recent_folder_path")
        text_col.addWidget(self.path_label)

        layout.addLayout(text_col, 1)

        self.remove_btn = QPushButton("×", self)
        self.remove_btn.setObjectName("recent_folder_remove_btn")
        self.remove_btn.setFixedSize(24, 24)
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if remove_tooltip:
            self.remove_btn.setToolTip(remove_tooltip)
        self.remove_btn.clicked.connect(lambda: self.removed.emit(self.folder_path))
        layout.addWidget(self.remove_btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if not self.remove_btn.geometry().contains(event.position().toPoint()):
                self.clicked.emit(self.folder_path)
                event.accept()
                return
        super().mouseReleaseEvent(event)


class RecentFoldersWidget(QWidget):
    folder_clicked = pyqtSignal(str)
    folder_removed = pyqtSignal(str)
    clear_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("recent_folders_section")
        self._folders: list[str] = []
        self._remove_tooltip = ""
        self.setMaximumWidth(660)
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 14, 0, 0)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(4, 0, 4, 0)
        header.setSpacing(8)

        self.title_label = QLabel("Recent Folders", self)
        self.title_label.setObjectName("recent_folders_title")
        header.addWidget(self.title_label)
        header.addStretch(1)

        self.clear_btn = QPushButton("Clear", self)
        self.clear_btn.setObjectName("recent_folders_clear_btn")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_btn.clicked.connect(self.clear_requested.emit)
        header.addWidget(self.clear_btn)

        root.addLayout(header)

        self.cards_container = QWidget(self)
        self.cards_container.setObjectName("recent_folders_grid")
        self.cards_layout = QGridLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setHorizontalSpacing(12)
        self.cards_layout.setVerticalSpacing(10)
        self.cards_layout.setColumnStretch(0, 1)
        self.cards_layout.setColumnStretch(1, 1)
        root.addWidget(self.cards_container)

    def set_texts(self, title: str, clear_label: str, remove_tooltip: str):
        self.title_label.setText(title)
        self.clear_btn.setText(clear_label)
        self._remove_tooltip = remove_tooltip
        for i in range(self.cards_layout.count()):
            item = self.cards_layout.itemAt(i)
            widget = item.widget() if item else None
            if isinstance(widget, RecentFolderCard):
                widget.remove_btn.setToolTip(remove_tooltip)

    def set_folders(self, folders: list[str]):
        self._folders = list(folders)
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for idx, path in enumerate(self._folders):
            card = RecentFolderCard(path, self._remove_tooltip, self.cards_container)
            card.clicked.connect(self.folder_clicked.emit)
            card.removed.connect(self.folder_removed.emit)
            row = idx // 2
            col = idx % 2
            self.cards_layout.addWidget(card, row, col)

    def apply_theme(self, theme: dict, dark_mode: bool):
        card_bg = theme["bg_panel"] if dark_mode else "#ffffff"
        card_hover = theme["hover"]
        border = theme["border"]
        accent = theme["accent"]
        text_main = theme["text_main"]
        text_sub = theme["text_sub"]
        remove_hover_bg = "rgba(255, 77, 79, 0.16)" if dark_mode else "rgba(220, 53, 69, 0.12)"

        self.setStyleSheet(
            f"""
            QWidget#recent_folders_section,
            QWidget#recent_folders_grid {{
                background-color: transparent;
            }}
            QLabel#recent_folders_title {{
                background-color: transparent;
                color: {text_sub};
                font-size: 12px;
                font-weight: 700;
                letter-spacing: 0.4px;
            }}
            QPushButton#recent_folders_clear_btn {{
                background-color: transparent;
                border: none;
                border-radius: 6px;
                color: {text_sub};
                font-size: 12px;
                font-weight: 600;
                padding: 3px 8px;
            }}
            QPushButton#recent_folders_clear_btn:hover {{
                background-color: {card_hover};
                color: {accent};
            }}
            QFrame#recent_folder_card {{
                background-color: {card_bg};
                border: 1px solid {border};
                border-radius: 13px;
            }}
            QFrame#recent_folder_card:hover {{
                background-color: {card_hover};
                border: 1px solid {accent};
            }}
            QLabel#recent_folder_icon {{
                background-color: transparent;
                font-size: 16px;
            }}
            QLabel#recent_folder_name {{
                background-color: transparent;
                color: {text_main};
                font-size: 13px;
                font-weight: 600;
            }}
            QLabel#recent_folder_path {{
                background-color: transparent;
                color: {text_sub};
                font-size: 11px;
                font-weight: 400;
            }}
            QPushButton#recent_folder_remove_btn {{
                background-color: transparent;
                border: none;
                border-radius: 12px;
                color: {text_sub};
                font-size: 15px;
                font-weight: 600;
                padding: 0;
            }}
            QPushButton#recent_folder_remove_btn:hover {{
                background-color: {remove_hover_bg};
                color: #ff4d4f;
            }}
            """
        )
