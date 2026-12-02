from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout


class DeleteConfirmDialog(QDialog):
    def __init__(self, tr_func, theme, dark_mode: bool, title: str, message: str, action_text: str, parent=None):
        super().__init__(parent)
        self.tr = tr_func
        self.setModal(True)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setObjectName("delete_confirm_dialog")
        self.setMinimumWidth(360)
        self.setMaximumWidth(420)

        panel_bg = theme['bg_panel']
        card_bg = '#242a32' if dark_mode else '#fcfaf5'
        border = theme['border']
        text_main = theme['text_main']
        text_sub = theme['text_sub']
        accent = theme['accent']
        hover = theme['hover']

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)

        icon = QLabel("🗑", self)
        icon.setObjectName("delete_confirm_icon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(40, 40)
        top.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)

        title_label = QLabel(title, self)
        title_label.setObjectName("delete_confirm_title")
        text_col.addWidget(title_label)

        message_label = QLabel(message, self)
        message_label.setObjectName("delete_confirm_message")
        message_label.setWordWrap(True)
        message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text_col.addWidget(message_label)
        top.addLayout(text_col, 1)
        root.addLayout(top)

        self.skip_checkbox = QCheckBox(tr_func('delete_confirm_skip'), self)
        self.skip_checkbox.setObjectName("delete_confirm_skip")
        root.addWidget(self.skip_checkbox)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 2, 0, 0)
        buttons.setSpacing(10)

        self.cancel_btn = QPushButton(tr_func('cancel'), self)
        self.cancel_btn.setObjectName("delete_confirm_cancel")
        self.cancel_btn.clicked.connect(self.reject)
        self.cancel_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        buttons.addWidget(self.cancel_btn)

        self.confirm_btn = QPushButton(action_text, self)
        self.confirm_btn.setObjectName("delete_confirm_yes")
        self.confirm_btn.clicked.connect(self.accept)
        self.confirm_btn.setDefault(True)
        self.confirm_btn.setAutoDefault(True)
        self.confirm_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        buttons.addWidget(self.confirm_btn)
        root.addLayout(buttons)

        self.setStyleSheet(f"""
            QDialog#delete_confirm_dialog {{
                background-color: {panel_bg};
                border: 1px solid {border};
                border-radius: 18px;
            }}
            QDialog#delete_confirm_dialog QLabel,
            QDialog#delete_confirm_dialog QCheckBox {{
                color: {text_main};
                background: transparent;
            }}
            QLabel#delete_confirm_icon {{
                background-color: {card_bg};
                border: 1px solid {border};
                border-radius: 12px;
                color: {accent};
                font-size: 20px;
            }}
            QLabel#delete_confirm_title {{
                color: {text_main};
                font-size: 16px;
                font-weight: 700;
            }}
            QLabel#delete_confirm_message {{
                color: {text_main};
                font-size: 13px;
                line-height: 1.4;
            }}
            QCheckBox#delete_confirm_skip {{
                color: {text_main};
                font-size: 12px;
                spacing: 8px;
            }}
            QCheckBox#delete_confirm_skip::indicator {{
                width: 16px;
                height: 16px;
                border-radius: 5px;
                border: 1px solid {border};
                background-color: {card_bg};
            }}
            QCheckBox#delete_confirm_skip::indicator:checked {{
                background-color: {accent};
                border: 1px solid {accent};
            }}
            QPushButton#delete_confirm_cancel,
            QPushButton#delete_confirm_yes {{
                min-width: 120px;
                min-height: 30px;
                padding: 4px 14px;
                border-radius: 12px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#delete_confirm_cancel {{
                background-color: {card_bg};
                color: {text_main};
                border: 1px solid {border};
            }}
            QPushButton#delete_confirm_cancel:hover {{
                background-color: {hover};
            }}
            QPushButton#delete_confirm_yes {{
                background-color: {accent};
                color: white;
                border: 1px solid {accent};
            }}
            QPushButton#delete_confirm_yes:hover {{
                background-color: {accent};
                border: 1px solid {accent};
            }}
        """)

    def skip_future(self):
        return self.skip_checkbox.isChecked()
