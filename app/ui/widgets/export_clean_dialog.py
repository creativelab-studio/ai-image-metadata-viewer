from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QVBoxLayout
)


class ExportCleanDialog(QDialog):
    def __init__(self, tr_func, theme, dark_mode: bool, image_count: int, default_folder: str, parent=None):
        super().__init__(parent)
        self.tr = tr_func
        self.setModal(True)
        self.setWindowTitle(tr_func("export_clean_title"))
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setObjectName("export_clean_dialog")
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title = QLabel(tr_func("export_clean_title"), self)
        title.setObjectName("export_clean_title")
        root.addWidget(title)

        count_label = QLabel(tr_func("export_clean_count").format(image_count), self)
        count_label.setObjectName("export_clean_note")
        root.addWidget(count_label)

        folder_label = QLabel(tr_func("export_clean_folder"), self)
        folder_label.setObjectName("export_clean_label")
        root.addWidget(folder_label)

        folder_row = QHBoxLayout()
        folder_row.setContentsMargins(0, 0, 0, 0)
        folder_row.setSpacing(8)
        self.folder_edit = QLineEdit(default_folder, self)
        self.folder_edit.setObjectName("export_clean_input")
        self.folder_edit.setMinimumHeight(34)
        folder_row.addWidget(self.folder_edit, 1)
        self.browse_btn = QPushButton(tr_func("export_clean_browse"), self)
        self.browse_btn.setObjectName("export_clean_secondary")
        self.browse_btn.clicked.connect(self.browse_folder)
        folder_row.addWidget(self.browse_btn)
        root.addLayout(folder_row)

        suffix_label = QLabel(tr_func("export_clean_suffix"), self)
        suffix_label.setObjectName("export_clean_label")
        root.addWidget(suffix_label)

        self.suffix_edit = QLineEdit("_clean", self)
        self.suffix_edit.setObjectName("export_clean_input")
        self.suffix_edit.setMinimumHeight(34)
        root.addWidget(self.suffix_edit)

        conflict_label = QLabel(tr_func("export_clean_conflict"), self)
        conflict_label.setObjectName("export_clean_note")
        conflict_label.setWordWrap(True)
        root.addWidget(conflict_label)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 4, 0, 0)
        buttons.setSpacing(10)
        self.cancel_btn = QPushButton(tr_func("cancel"), self)
        self.cancel_btn.setObjectName("export_clean_secondary")
        self.cancel_btn.clicked.connect(self.reject)
        self.cancel_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        buttons.addWidget(self.cancel_btn)

        self.export_btn = QPushButton(tr_func("export_clean_confirm"), self)
        self.export_btn.setObjectName("export_clean_primary")
        self.export_btn.clicked.connect(self.accept)
        self.export_btn.setDefault(True)
        self.export_btn.setAutoDefault(True)
        self.export_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        buttons.addWidget(self.export_btn)
        root.addLayout(buttons)

        self.apply_theme(theme, dark_mode)

    def export_folder(self) -> str:
        return self.folder_edit.text().strip()

    def suffix(self) -> str:
        return self.suffix_edit.text().strip() or "_clean"

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            self.tr("export_clean_folder"),
            self.export_folder(),
        )
        if folder:
            self.folder_edit.setText(folder)

    def apply_theme(self, theme, dark_mode: bool):
        panel_bg = theme["bg_panel"]
        card_bg = "#242a32" if dark_mode else "#fcfaf5"
        border = theme["border"]
        text_main = theme["text_main"]
        text_sub = theme["text_sub"]
        accent = theme["accent"]
        hover = theme["hover"]

        self.setStyleSheet(f"""
            QDialog#export_clean_dialog {{
                background-color: {panel_bg};
                border: none;
                border-radius: 0px;
            }}
            QDialog#export_clean_dialog QLabel {{
                background: transparent;
                color: {text_main};
            }}
            QLabel#export_clean_title {{
                font-size: 16px;
                font-weight: 700;
            }}
            QLabel#export_clean_label {{
                color: {text_main};
                font-size: 12px;
                font-weight: 600;
            }}
            QLabel#export_clean_note {{
                color: {text_sub};
                font-size: 12px;
            }}
            QLineEdit#export_clean_input {{
                background-color: {card_bg};
                color: {text_main};
                border: 1px solid {border};
                border-radius: 10px;
                padding: 5px 10px;
                selection-background-color: {accent};
            }}
            QPushButton#export_clean_secondary,
            QPushButton#export_clean_primary {{
                min-height: 30px;
                padding: 4px 14px;
                border-radius: 12px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#export_clean_secondary {{
                background-color: {card_bg};
                color: {text_main};
                border: 1px solid {border};
            }}
            QPushButton#export_clean_secondary:hover {{
                background-color: {hover};
            }}
            QPushButton#export_clean_primary {{
                background-color: {accent};
                color: white;
                border: 1px solid {accent};
            }}
        """)


class ExportCleanSummaryDialog(QDialog):
    def __init__(self, tr_func, theme, dark_mode: bool, message: str, can_open_folder: bool, parent=None):
        super().__init__(parent)
        self._open_folder_requested = False
        self.setModal(True)
        self.setWindowTitle(tr_func("export_clean_done_title"))
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setObjectName("export_clean_summary_dialog")
        self.setMinimumWidth(400)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(12)

        icon = QLabel("✓", self)
        icon.setObjectName("export_clean_summary_icon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(38, 38)
        top.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)
        title = QLabel(tr_func("export_clean_done_title"), self)
        title.setObjectName("export_clean_summary_title")
        text_col.addWidget(title)
        body = QLabel(message, self)
        body.setObjectName("export_clean_summary_body")
        body.setWordWrap(True)
        text_col.addWidget(body)
        top.addLayout(text_col, 1)
        root.addLayout(top)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 2, 0, 0)
        buttons.setSpacing(10)
        buttons.addStretch(1)

        if can_open_folder:
            self.open_btn = QPushButton(tr_func("export_clean_open_folder"), self)
            self.open_btn.setObjectName("export_clean_secondary")
            self.open_btn.clicked.connect(self.request_open_folder)
            buttons.addWidget(self.open_btn)

        self.ok_btn = QPushButton("OK", self)
        self.ok_btn.setObjectName("export_clean_primary")
        self.ok_btn.clicked.connect(self.accept)
        self.ok_btn.setDefault(True)
        self.ok_btn.setAutoDefault(True)
        buttons.addWidget(self.ok_btn)
        root.addLayout(buttons)

        self.apply_theme(theme, dark_mode)

    def request_open_folder(self):
        self._open_folder_requested = True
        self.accept()

    def open_folder_requested(self) -> bool:
        return self._open_folder_requested

    def apply_theme(self, theme, dark_mode: bool):
        panel_bg = theme["bg_panel"]
        card_bg = "#242a32" if dark_mode else "#fcfaf5"
        border = theme["border"]
        text_main = theme["text_main"]
        text_sub = theme["text_sub"]
        accent = theme["accent"]
        hover = theme["hover"]

        self.setStyleSheet(f"""
            QDialog#export_clean_summary_dialog {{
                background-color: {panel_bg};
                border: none;
                border-radius: 0px;
            }}
            QDialog#export_clean_summary_dialog QLabel {{
                background: transparent;
                color: {text_main};
            }}
            QLabel#export_clean_summary_icon {{
                background-color: {accent};
                color: white;
                border: none;
                border-radius: 19px;
                font-size: 22px;
                font-weight: 700;
            }}
            QLabel#export_clean_summary_title {{
                font-size: 16px;
                font-weight: 700;
            }}
            QLabel#export_clean_summary_body {{
                color: {text_sub};
                font-size: 13px;
            }}
            QPushButton#export_clean_secondary,
            QPushButton#export_clean_primary {{
                min-width: 96px;
                min-height: 28px;
                padding: 3px 12px;
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#export_clean_secondary {{
                background-color: {card_bg};
                color: {text_main};
                border: 1px solid {border};
            }}
            QPushButton#export_clean_secondary:hover {{
                background-color: {hover};
            }}
            QPushButton#export_clean_primary {{
                background-color: {accent};
                color: white;
                border: 1px solid {accent};
            }}
        """)


class ExportCleanMessageDialog(QDialog):
    def __init__(self, tr_func, theme, dark_mode: bool, title: str, message: str, parent=None):
        super().__init__(parent)
        self.setModal(True)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setObjectName("export_clean_message_dialog")
        self.setMinimumWidth(380)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(12)

        icon = QLabel("!", self)
        icon.setObjectName("export_clean_message_icon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(38, 38)
        top.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)
        title_label = QLabel(title, self)
        title_label.setObjectName("export_clean_message_title")
        text_col.addWidget(title_label)
        body = QLabel(message, self)
        body.setObjectName("export_clean_message_body")
        body.setWordWrap(True)
        text_col.addWidget(body)
        top.addLayout(text_col, 1)
        root.addLayout(top)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 2, 0, 0)
        buttons.addStretch(1)
        ok_btn = QPushButton("OK", self)
        ok_btn.setObjectName("export_clean_primary")
        ok_btn.clicked.connect(self.accept)
        ok_btn.setDefault(True)
        ok_btn.setAutoDefault(True)
        buttons.addWidget(ok_btn)
        root.addLayout(buttons)

        self.apply_theme(theme, dark_mode)

    def apply_theme(self, theme, dark_mode: bool):
        panel_bg = theme["bg_panel"]
        text_main = theme["text_main"]
        text_sub = theme["text_sub"]
        accent = theme["accent"]
        warning = "#f2a93b" if dark_mode else "#c9821f"

        self.setStyleSheet(f"""
            QDialog#export_clean_message_dialog {{
                background-color: {panel_bg};
                border: none;
                border-radius: 0px;
            }}
            QDialog#export_clean_message_dialog QLabel {{
                background: transparent;
                color: {text_main};
            }}
            QLabel#export_clean_message_icon {{
                background-color: {warning};
                color: white;
                border: none;
                border-radius: 19px;
                font-size: 22px;
                font-weight: 700;
            }}
            QLabel#export_clean_message_title {{
                font-size: 16px;
                font-weight: 700;
            }}
            QLabel#export_clean_message_body {{
                color: {text_sub};
                font-size: 13px;
            }}
            QPushButton#export_clean_primary {{
                min-width: 96px;
                min-height: 28px;
                padding: 3px 12px;
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
                background-color: {accent};
                color: white;
                border: 1px solid {accent};
            }}
        """)
