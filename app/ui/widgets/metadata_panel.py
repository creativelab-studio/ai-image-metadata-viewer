import html
import re

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QTextOption
from PyQt6.QtWidgets import (
    QAbstractScrollArea, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QSizePolicy, QTextEdit, QVBoxLayout, QWidget
)

from app.core.theme import NativeTheme


def _highlight_terms(query):
    if isinstance(query, (list, tuple, set)):
        terms = [str(item).strip() for item in query if str(item).strip()]
    else:
        term = str(query or "").strip()
        terms = [term] if term else []
    return sorted(set(terms), key=len, reverse=True)


def highlighted_html(text: str, query):
    text = text or ""
    terms = _highlight_terms(query)
    if not terms:
        return html.escape(text)
    pattern = re.compile("|".join(re.escape(term) for term in terms), re.IGNORECASE)
    pieces = []
    last = 0
    for match in pattern.finditer(text):
        pieces.append(html.escape(text[last:match.start()]))
        pieces.append(
            "<span style='background-color:#f2d36b; color:#111827; border-radius:3px;'>"
            f"{html.escape(match.group(0))}</span>"
        )
        last = match.end()
    pieces.append(html.escape(text[last:]))
    return "".join(pieces)


def _add_wrap_opportunities(escaped_text: str, max_token_length: int):
    break_html = "&#8203;"
    rendered = escaped_text.replace("\n", "<br>")
    for token in (",", ";", "|", ">"):
        rendered = rendered.replace(token, token + break_html)
    rendered = rendered.replace("&lt;lora:", break_html + "&lt;lora:")

    def split_long_word(match):
        word = match.group(0)
        return break_html.join(word[i:i + max_token_length] for i in range(0, len(word), max_token_length))

    return re.sub(r"[A-Za-z0-9_]{%d,}" % max_token_length, split_long_word, rendered)


def wrap_friendly_html(text: str, query="", max_token_length: int = 110):
    text = text or ""
    terms = _highlight_terms(query)
    if not terms:
        return _add_wrap_opportunities(html.escape(text), max_token_length)

    pattern = re.compile("|".join(re.escape(term) for term in terms), re.IGNORECASE)
    pieces = []
    last = 0
    for match in pattern.finditer(text):
        pieces.append(_add_wrap_opportunities(html.escape(text[last:match.start()]), max_token_length))
        pieces.append(
            "<span style='background-color:#f2d36b; color:#111827; border-radius:3px;'>"
            f"{_add_wrap_opportunities(html.escape(match.group(0)), max_token_length)}</span>"
        )
        last = match.end()
    pieces.append(_add_wrap_opportunities(html.escape(text[last:]), max_token_length))
    return "".join(pieces)


class AutoHeightTextEdit(QTextEdit):
    def __init__(self, object_name: str, line_height: float = 1.5, parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        self.document().setDocumentMargin(0)
        self.document().defaultTextOption().setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self._line_height = line_height
        self._raw_text = ""
        self._query = ""

    def set_rich_text(self, text: str, query=""):
        self._raw_text = text or ""
        self._query = query or ""
        self.refresh_height()

    def refresh_height(self):
        width = self._available_text_width()
        if width < 80:
            return
        self.document().setTextWidth(width)
        body = wrap_friendly_html(self._raw_text, self._query)
        self.setHtml(f"<div style='text-align:left; line-height:{self._line_height};'>{body}</div>")
        self.document().setTextWidth(width)
        height = int(self.document().size().height()) + 2
        self.setFixedHeight(max(24, height))
        self.updateGeometry()

    def _available_text_width(self):
        candidates = []
        inner_margin = 0
        widget = self.parentWidget()
        while widget is not None:
            width = widget.contentsRect().width()
            layout = QWidget.layout(widget)
            if layout:
                margins = layout.contentsMargins()
                margin_w = margins.left() + margins.right()
            else:
                margin_w = 0
            available = width - margin_w - inner_margin
            if widget.objectName() == "metadata_panel_root" and available >= 160:
                return max(80, available)
            if available >= 160:
                candidates.append(available)
            inner_margin += margin_w
            widget = widget.parentWidget()
        if candidates:
            return max(80, max(candidates))
        return max(80, self.viewport().width() or self.width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_height()


def is_long_parameter(key: str, value: str):
    key_lower = str(key).strip().lower()
    value_text = str(value or "").strip()
    if not value_text:
        return False
    long_keys = {
        "prompt",
        "positive prompt",
        "negative prompt",
        "hires prompt",
        "adetailer prompt",
        "adetailer negative prompt",
        "lora hashes",
        "details",
        "raw",
        "raw parameters",
    }
    if key_lower in long_keys:
        return True
    if len(value_text) > 110:
        return True
    prompt_markers = (",", "(", ")", "<lora:", "masterpiece", "best quality", "BREAK")
    return len(value_text) > 60 and sum(marker in value_text for marker in prompt_markers) >= 2


class PromptTextBox(QFrame):
    def __init__(self, object_name: str, parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(0)

        self.editor = AutoHeightTextEdit("prompt_text_editor", line_height=1.55, parent=self)
        layout.addWidget(self.editor)
        self._text = ""
        self._highlight_query = ""

    def set_text(self, text: str):
        self._text = text or ""
        self._render()

    def set_highlight_query(self, query: str):
        self._highlight_query = query or ""
        self._render()

    def _render(self):
        self.editor.set_rich_text(self._text, self._highlight_query)
        self.updateGeometry()

    def refresh_text_layout(self):
        self.editor.refresh_height()
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_text_layout()


class MetadataCard(QFrame):
    def __init__(self, title: str = "", action_text: str | None = None, action_callback=None, parent=None):
        super().__init__(parent)
        self.setObjectName("metadata_card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        root = QVBoxLayout(self)
        root.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        root.setContentsMargins(6, 8, 6, 8)
        root.setSpacing(10)

        self.header = QWidget(self)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)

        self.title_label = QLabel(title, self.header)
        self.title_label.setObjectName("card_title")
        header_layout.addWidget(self.title_label)
        header_layout.addStretch(1)

        self.action_button = None
        if action_text is not None:
            self.action_button = QPushButton(action_text, self.header)
            self.action_button.setObjectName("card_action_btn")
            self.action_button.setCursor(Qt.CursorShape.PointingHandCursor)
            if action_callback:
                self.action_button.clicked.connect(action_callback)
            header_layout.addWidget(self.action_button)

        root.addWidget(self.header)

        self.body = QWidget(self)
        self.body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(10)
        root.addWidget(self.body)

    def set_title(self, title: str):
        self.title_label.setText(title)

    def set_action_text(self, text: str):
        if self.action_button:
            self.action_button.setText(text)

    def clear_body(self):
        while self.body_layout.count():
            item = self.body_layout.takeAt(0)
            widget = item.widget()
            layout = item.layout()
            if widget:
                widget.deleteLater()
            elif layout:
                while layout.count():
                    child = layout.takeAt(0)
                    child_widget = child.widget()
                    if child_widget:
                        child_widget.deleteLater()


class SummaryCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("summary_card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(10)

        self.filename_label = QLabel("", self)
        self.filename_label.setObjectName("summary_filename")
        self.filename_label.setWordWrap(True)
        self.filename_label.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.filename_label)
        self._filename = ""
        self._highlight_query = ""

        meta_row = QWidget(self)
        meta_layout = QHBoxLayout(meta_row)
        meta_layout.setContentsMargins(0, 0, 0, 0)
        meta_layout.setSpacing(8)

        self.resolution_label = QLabel("", meta_row)
        self.resolution_label.setObjectName("summary_pill")
        meta_layout.addWidget(self.resolution_label)

        self.index_label = QLabel("", meta_row)
        self.index_label.setObjectName("summary_pill")
        meta_layout.addWidget(self.index_label)
        meta_layout.addStretch(1)
        layout.addWidget(meta_row)

    def set_summary(self, filename: str, resolution: str, index_text: str):
        self._filename = filename or ""
        self._render_filename()
        self.resolution_label.setVisible(bool(resolution))
        self.index_label.setVisible(bool(index_text))
        self.resolution_label.setText(resolution or "")
        self.index_label.setText(index_text or "")

    def set_highlight_query(self, query: str):
        self._highlight_query = query or ""
        self._render_filename()

    def _render_filename(self):
        self.filename_label.setText(highlighted_html(self._filename, self._highlight_query))

    def clear_summary(self):
        self._filename = ""
        self.filename_label.clear()
        self.resolution_label.clear()
        self.index_label.clear()


class InfoRow(QFrame):
    def __init__(self, key: str, value: str, parent=None, highlight_query: str = ""):
        super().__init__(parent)
        self.setObjectName("info_row")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        key_label = QLabel(key, self)
        key_label.setObjectName("info_row_key")
        layout.addWidget(key_label)

        value_label = QLabel(value, self)
        value_label.setObjectName("info_row_value")
        value_label.setWordWrap(True)
        value_label.setTextFormat(Qt.TextFormat.RichText)
        value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        value_label.setText(highlighted_html(value, highlight_query))
        layout.addWidget(value_label)


class MetricChip(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("metric_chip")
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)


class TextListCard(MetadataCard):
    def __init__(self, title: str = "", action_text: str | None = None, action_callback=None, parent=None):
        super().__init__(title, action_text, action_callback, parent)
        self._lines = []
        self._highlight_query = ""

    def set_highlight_query(self, query: str):
        self._highlight_query = query or ""
        self.set_lines(self._lines)

    def set_lines(self, lines, placeholder: str = ""):
        self._lines = list(lines or [])
        self.clear_body()
        if not lines:
            if placeholder:
                label = QLabel(placeholder, self.body)
                label.setObjectName("empty_label")
                label.setWordWrap(True)
                self.body_layout.addWidget(label)
            return

        for line in lines:
            text = str(line).strip()
            if not text:
                continue
            key, sep, value = text.partition(":")
            if sep and value.strip():
                self.body_layout.addWidget(InfoRow(key.strip(), value.strip(), self.body, self._highlight_query))
            else:
                label = QLabel(text, self.body)
                label.setObjectName("content_block")
                label.setWordWrap(True)
                label.setTextFormat(Qt.TextFormat.RichText)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                label.setText(highlighted_html(text, self._highlight_query))
                self.body_layout.addWidget(label)


class TagChip(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("tag_chip")
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)


class LoraItem(QFrame):
    def __init__(self, text: str, parent=None, highlight_query: str = ""):
        super().__init__(parent)
        self.setObjectName("lora_item")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        parts = [part.strip() for part in str(text).split("|") if part.strip()]
        title = parts[0] if parts else str(text).strip()

        title_label = QLabel(title, self)
        title_label.setObjectName("lora_name")
        title_label.setWordWrap(True)
        title_label.setTextFormat(Qt.TextFormat.RichText)
        title_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        title_label.setText(highlighted_html(title, highlight_query))
        layout.addWidget(title_label)

        metrics = []
        for part in parts[1:]:
            key, sep, value = part.partition(":")
            if sep and value.strip():
                metrics.append(f"{key.strip()}: {value.strip()}")
            elif part:
                metrics.append(part)

        if metrics:
            metric_row = QWidget(self)
            metric_layout = QHBoxLayout(metric_row)
            metric_layout.setContentsMargins(0, 0, 0, 0)
            metric_layout.setSpacing(8)
            for metric in metrics:
                metric_layout.addWidget(MetricChip(metric, metric_row))
            metric_layout.addStretch(1)
            layout.addWidget(metric_row)


class LoraCard(MetadataCard):
    def __init__(self, title: str = "", action_text: str | None = None, action_callback=None, parent=None):
        super().__init__(title, action_text, action_callback, parent)
        self._loras = []
        self._highlight_query = ""

    def set_highlight_query(self, query: str):
        self._highlight_query = query or ""
        self.set_loras(self._loras)

    def set_loras(self, loras):
        self._loras = list(loras or [])
        self.clear_body()
        for item in loras or []:
            self.body_layout.addWidget(LoraItem(str(item), self.body, self._highlight_query))


class PromptCard(MetadataCard):
    def __init__(self, title: str, copy_text: str, copy_callback, object_name: str, parent=None):
        super().__init__(title, action_text="Copy", action_callback=self.copy_content, parent=parent)
        self.editor = PromptTextBox(object_name, self.body)
        self.body_layout.addWidget(self.editor)
        self._copy_callback = copy_callback
        self._content = copy_text

    def copy_content(self):
        if self._copy_callback and self._content:
            self._copy_callback(self._content)

    def set_text(self, text: str):
        self._content = text or ""
        self.editor.set_text(self._content)
        if self.action_button:
            self.action_button.setEnabled(bool(self._content.strip()))

    def set_highlight_query(self, query: str):
        self.editor.set_highlight_query(query)


class KeyValueItem(QFrame):
    def __init__(self, key: str, value: str, parent=None):
        super().__init__(parent)
        self.setObjectName("kv_item")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QGridLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(4)
        layout.setColumnStretch(0, 5)
        layout.setColumnStretch(1, 5)

        key_label = QLabel(key, self)
        key_label.setObjectName("kv_key")
        key_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        key_label.setWordWrap(True)
        key_label.setMinimumWidth(0)
        layout.addWidget(key_label, 0, 0)

        value_label = QLabel(value, self)
        value_label.setObjectName("kv_value")
        value_label.setWordWrap(True)
        value_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        value_label.setMinimumWidth(0)
        layout.addWidget(value_label, 0, 1)


class LongParameterItem(QFrame):
    def __init__(self, key: str, value: str, parent=None):
        super().__init__(parent)
        self.setObjectName("long_param_item")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        key_label = QLabel(key, self)
        key_label.setObjectName("long_param_key")
        key_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(key_label)

        self.value_editor = AutoHeightTextEdit("long_param_editor", line_height=1.45, parent=self)
        self.value_editor.set_rich_text(value)
        layout.addWidget(self.value_editor)

    def refresh_text_layout(self):
        self.value_editor.refresh_height()
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_text_layout()


class ParametersCard(MetadataCard):
    def __init__(self, title: str, parent=None):
        super().__init__(title, parent=parent)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_widget = QWidget(self.body)
        self.grid_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.grid = QGridLayout(self.grid_widget)
        self.grid.setSizeConstraint(QGridLayout.SizeConstraint.SetMinimumSize)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(10)
        self.body_layout.addWidget(self.grid_widget)
        self._pairs = []
        self._current_cols = 2
        self._short_row_count = 0

    def _calc_cols(self):
        return 2

    def set_pairs(self, pairs):
        self._pairs = list(pairs or [])
        self._rebuild_grid(force=True)

    def _rebuild_grid(self, force=False):
        cols = self._calc_cols()
        if not force and cols == self._current_cols:
            return
        self._current_cols = cols

        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        for col in range(2):
            self.grid.setColumnStretch(col, 0)
        for col in range(cols):
            self.grid.setColumnStretch(col, 1)

        short_pairs = []
        long_pairs = []
        for key, value in self._pairs:
            if is_long_parameter(key, value):
                long_pairs.append((key, value))
            else:
                short_pairs.append((key, value))

        row = 0
        col = 0
        self._short_row_count = 0
        for key, value in short_pairs:
            item = KeyValueItem(str(key), str(value), self.grid_widget)
            self.grid.addWidget(item, row, col)
            col += 1
            if col >= cols:
                col = 0
                row += 1
                self._short_row_count += 1

        if col != 0:
            row += 1
            self._short_row_count += 1

        for key, value in long_pairs:
            item = LongParameterItem(str(key), str(value), self.grid_widget)
            self.grid.addWidget(item, row, 0, 1, cols)
            row += 1

        self.grid_widget.setMinimumHeight(0)
        self.body.setMinimumHeight(0)
        self.grid.invalidate()
        self.body_layout.invalidate()
        self.grid_widget.updateGeometry()
        self.body.updateGeometry()
        self.updateGeometry()
        QTimer.singleShot(0, self._sync_short_row_heights)
        QTimer.singleShot(80, self._sync_short_row_heights)

    def _sync_short_row_heights(self):
        if not self._short_row_count:
            return
        cols = self._current_cols
        for row in range(self._short_row_count):
            widgets = []
            for col in range(cols):
                item = self.grid.itemAtPosition(row, col)
                widget = item.widget() if item else None
                if isinstance(widget, KeyValueItem):
                    widget.setMinimumHeight(0)
                    widgets.append(widget)
            if not widgets:
                continue
            height = max(widget.sizeHint().height() for widget in widgets)
            for widget in widgets:
                widget.setMinimumHeight(height)
        self.grid.invalidate()
        self.grid_widget.updateGeometry()
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._pairs and self._calc_cols() != self._current_cols:
            self._rebuild_grid(force=True)
        else:
            QTimer.singleShot(0, self._sync_short_row_heights)
        for widget in self.findChildren(LongParameterItem):
            widget.refresh_text_layout()


class MessageCard(MetadataCard):
    def __init__(self, title: str, parent=None):
        super().__init__(title, parent=parent)
        self.message_label = QLabel("", self.body)
        self.message_label.setObjectName("empty_label")
        self.message_label.setWordWrap(True)
        self.body_layout.addWidget(self.message_label)

    def set_message(self, text: str):
        self.message_label.setText(text or "")


class MetadataPanel(QWidget):
    def __init__(self, translator, copy_callback, parent=None, close_callback=None):
        super().__init__(parent)
        self.setObjectName("metadata_panel_root")
        self._tr = translator

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(20, 16, 20, 36)
        self.layout.setSpacing(12)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.panel_header = QWidget(self)
        self.panel_header.setObjectName("metadata_panel_header")
        header_layout = QHBoxLayout(self.panel_header)
        header_layout.setContentsMargins(6, 2, 2, 6)
        header_layout.setSpacing(8)

        self.panel_title_label = QLabel("", self.panel_header)
        self.panel_title_label.setObjectName("metadata_panel_title")
        header_layout.addWidget(self.panel_title_label)
        header_layout.addStretch(1)

        self.panel_close_btn = QPushButton("×", self.panel_header)
        self.panel_close_btn.setObjectName("metadata_panel_close_btn")
        self.panel_close_btn.setFixedSize(28, 28)
        self.panel_close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.panel_close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if close_callback:
            self.panel_close_btn.clicked.connect(close_callback)
        else:
            self.panel_close_btn.hide()
        header_layout.addWidget(self.panel_close_btn)
        self.layout.addWidget(self.panel_header)

        self.summary_card = SummaryCard(self)
        self.summary_card.hide()
        self.model_card = TextListCard(parent=self)
        self.lora_card = LoraCard(parent=self)
        self.positive_card = PromptCard("", "", copy_callback, "prompt_view_positive", parent=self)
        self.negative_card = PromptCard("", "", copy_callback, "prompt_view_negative", parent=self)
        self.parameters_card = ParametersCard("", parent=self)
        self.exif_camera_card = TextListCard(parent=self)
        self.exif_params_card = ParametersCard("", parent=self)
        self.empty_card = MessageCard("", parent=self)

        for card in (
            self.positive_card,
            self.negative_card,
            self.model_card,
            self.lora_card,
            self.parameters_card,
            self.exif_camera_card,
            self.exif_params_card,
            self.empty_card,
        ):
            self.layout.addWidget(card)

        self.retranslate(translator)
        self.clear_metadata()

    def set_search_highlight(self, query: str):
        self.summary_card.set_highlight_query(query)
        self.model_card.set_highlight_query(query)
        self.lora_card.set_highlight_query(query)
        self.positive_card.set_highlight_query(query)
        self.negative_card.set_highlight_query("")
        self.exif_camera_card.set_highlight_query(query)

    def retranslate(self, translator):
        self._tr = translator
        positive_title = self._tr('positive')
        if positive_title == 'positive':
            positive_title = self._tr('prompt')

        parameters_title = self._tr('parameters_card')
        if parameters_title == 'parameters_card':
            parameters_title = self._tr('params')

        self.panel_title_label.setText(self._tr('file_info'))
        self.panel_close_btn.setToolTip(self._tr('metadata_toggle_hide'))
        self.model_card.set_title(self._tr('model'))
        self.lora_card.set_title(self._tr('lora'))
        self.positive_card.set_title(positive_title)
        self.negative_card.set_title(self._tr('negative'))
        self.parameters_card.set_title(parameters_title)
        self.exif_camera_card.set_title(self._tr('exif_camera'))
        self.exif_params_card.set_title(self._tr('exif_params'))
        self.empty_card.set_title(self._tr('file_info'))
        self.positive_card.set_action_text(self._tr('copy_btn'))
        self.negative_card.set_action_text(self._tr('copy_btn'))

    def clear_metadata(self):
        self.summary_card.clear_summary()
        for card in (
            self.model_card,
            self.lora_card,
            self.positive_card,
            self.negative_card,
            self.parameters_card,
            self.exif_camera_card,
            self.exif_params_card,
            self.empty_card,
        ):
            card.hide()
            if isinstance(card, (TextListCard, LoraCard)):
                card.clear_body()
            elif isinstance(card, PromptCard):
                card.set_text("")
            elif isinstance(card, ParametersCard):
                card.set_pairs([])
            elif isinstance(card, MessageCard):
                card.set_message("")

    def set_metadata(self, data: dict):
        summary = data.get('summary', {})
        self.summary_card.set_summary(
            summary.get('filename', ''),
            summary.get('resolution', ''),
            summary.get('index_text', ''),
        )

        models = data.get('models', [])
        loras = data.get('loras', [])
        positive = data.get('positive', '')
        negative = data.get('negative', '')
        parameters = data.get('parameters', [])
        exif_camera = data.get('exif_camera', [])
        exif_params = data.get('exif_params', [])
        empty_message = data.get('empty_message', '')

        self.model_card.setVisible(bool(models))
        if models:
            self.model_card.set_lines(models)

        self.lora_card.setVisible(bool(loras))
        if loras:
            self.lora_card.set_loras(loras)

        self.positive_card.setVisible(bool(positive))
        self.positive_card.set_text(positive)

        self.negative_card.setVisible(bool(negative))
        self.negative_card.set_text(negative)

        self.parameters_card.setVisible(bool(parameters))
        if parameters:
            self.parameters_card.set_pairs(parameters)

        self.exif_camera_card.setVisible(bool(exif_camera))
        if exif_camera:
            self.exif_camera_card.set_lines(exif_camera)

        self.exif_params_card.setVisible(bool(exif_params))
        if exif_params:
            self.exif_params_card.set_pairs(exif_params)

        has_metadata = any((models, loras, positive, negative, parameters, exif_camera, exif_params))
        self.empty_card.setVisible(not has_metadata and bool(empty_message))
        if not has_metadata:
            self.empty_card.set_message(empty_message)
        QTimer.singleShot(0, self.refresh_text_layouts)

    def refresh_text_layouts(self):
        for widget in self.findChildren(PromptTextBox):
            widget.refresh_text_layout()
        for widget in self.findChildren(LongParameterItem):
            widget.refresh_text_layout()
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.refresh_text_layouts)

    def apply_theme(self, t, dark_mode: bool):
        panel_bg = '#ebe5da' if not dark_mode else '#191d23'
        card_bg = '#f9f6f0' if not dark_mode else '#242a32'
        summary_bg = '#fcfaf5' if not dark_mode else '#2a313a'
        chip_bg = '#f2ece3' if not dark_mode else '#2b313a'
        chip_edge = '#d7cec1' if not dark_mode else '#3a4450'
        prompt_bg = '#f2f5f6' if not dark_mode else '#222b35'
        negative_bg = '#f5eeef' if not dark_mode else '#2c252a'
        button_bg = '#e2eaf0' if not dark_mode else '#2b3745'
        button_hover = '#d2dfe9' if not dark_mode else '#36485b'
        divider = '#d5ccbe' if not dark_mode else '#3a4450'
        strong_divider = '#c9bda9' if not dark_mode else '#495463'
        muted_fill = '#f6f2ea' if not dark_mode else '#20262d'

        self.setStyleSheet(f"""
            QWidget#metadata_panel_root {{
                background-color: {panel_bg};
            }}
            QWidget#metadata_panel_root, QWidget#metadata_panel_root * {{
                font-family: {NativeTheme.FONT_FAMILY};
            }}
            QWidget#metadata_panel_root QWidget {{
                background-color: transparent;
            }}
            QFrame#summary_card, QFrame#metadata_card {{
                background-color: transparent;
                border: none;
                border-radius: 0px;
            }}
            QFrame#summary_card {{
                background-color: transparent;
            }}
            QLabel#metadata_panel_title {{
                color: {t['text_main']};
                font-size: 16px;
                font-weight: 700;
            }}
            QPushButton#metadata_panel_close_btn {{
                background-color: transparent;
                border: none;
                border-radius: 8px;
                color: {t['text_sub']};
                font-size: 18px;
                font-weight: 500;
                padding: 0;
            }}
            QPushButton#metadata_panel_close_btn:hover {{
                background-color: {t['hover']};
                color: {t['text_main']};
            }}
            QLabel#summary_filename {{
                color: {t['text_main']};
                font-size: 18px;
                font-weight: 700;
            }}
            QLabel#summary_pill {{
                background-color: {muted_fill};
                color: {t['text_sub']};
                border: 1px solid {chip_edge};
                border-radius: 11px;
                padding: 5px 10px;
                font-size: 12px;
                font-weight: 600;
            }}
            QLabel#card_title {{
                color: {t['text_main']};
                font-size: 15px;
                font-weight: 700;
            }}
            QLabel#content_label {{
                color: {t['text_main']};
                font-size: 13px;
                font-weight: 500;
            }}
            QLabel#content_block {{
                background-color: {muted_fill};
                color: {t['text_main']};
                border: 1px solid {chip_edge};
                border-radius: 12px;
                padding: 10px 12px;
                font-size: 13px;
                font-weight: 500;
            }}
            QFrame#info_row, QFrame#lora_item {{
                background-color: {chip_bg};
                border: 1px solid {chip_edge};
                border-radius: 12px;
            }}
            QLabel#info_row_key {{
                color: {t['text_sub']};
                font-size: 11px;
                font-weight: 600;
                text-transform: uppercase;
            }}
            QLabel#info_row_value, QLabel#lora_name {{
                color: {t['text_main']};
                font-size: 13px;
                font-weight: 600;
            }}
            QLabel#metric_chip {{
                background-color: {button_bg};
                color: {t['text_sub']};
                border: 1px solid {chip_edge};
                border-radius: 10px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 600;
            }}
            QLabel#empty_label {{
                color: {t['text_sub']};
                font-size: 13px;
                font-weight: 400;
            }}
            QPushButton#card_action_btn {{
                background-color: {button_bg};
                color: {t['accent']};
                border: 1px solid {chip_edge};
                border-radius: 11px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#card_action_btn:hover {{
                background-color: {button_hover};
            }}
            QPushButton#card_action_btn:disabled {{
                color: {t['text_sub']};
                background-color: {t['hover']};
            }}
            QLabel#tag_chip {{
                background-color: {chip_bg};
                color: {t['text_main']};
                border: 1px solid {chip_edge};
                border-radius: 11px;
                padding: 8px 10px;
                font-size: 13px;
                font-weight: 500;
            }}
            QFrame#prompt_view_positive, QFrame#prompt_view_negative {{
                border: 1px solid {chip_edge};
                border-radius: 13px;
                background-color: {prompt_bg};
            }}
            QFrame#prompt_view_negative {{
                background-color: {negative_bg};
            }}
            QTextEdit#prompt_text_editor {{
                color: {t['text_main']};
                font-size: 13px;
                font-weight: 500;
                background: transparent;
                border: none;
                selection-background-color: {t['accent']};
            }}
            QFrame#kv_item {{
                background-color: {chip_bg};
                border: 1px solid {chip_edge};
                border-radius: 13px;
            }}
            QLabel#kv_key {{
                color: {t['text_sub']};
                font-size: 12px;
                font-weight: 600;
            }}
            QLabel#kv_value {{
                color: {t['text_main']};
                font-size: 13px;
                font-weight: 600;
            }}
            QFrame#long_param_item {{
                background-color: {chip_bg};
                border: 1px solid {chip_edge};
                border-radius: 13px;
            }}
            QLabel#long_param_key {{
                color: {t['text_sub']};
                font-size: 12px;
                font-weight: 700;
            }}
            QTextEdit#long_param_editor {{
                color: {t['text_main']};
                font-size: 13px;
                font-weight: 500;
                background: transparent;
                border: none;
            }}
        """)
