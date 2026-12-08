"""SummaryTab — 多通道测试汇总页：网格卡片显示各通道 PASS/FAIL/Yield。"""

import time

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.views.theme import FONT_FAMILY, MARGIN, Colors


# 高饱和背景色上的状态文字（深色保证对比度）
_TEXT_RUNNING = "#7A6200"
_TEXT_PASS = "#1E6B22"
_TEXT_FAIL = "#9E2416"


class _ChannelCard(QFrame):
    """单通道状态卡片：显示通道名、PASS/FAIL、统计。"""

    clicked = Signal(str)  # channel_id

    def __init__(self, channel_id: str, parent=None):
        super().__init__(parent)
        self._channel_id = channel_id
        self._input_count = 0
        self._fail_count = 0
        self._overall_pass = True
        self._finished = False
        self._test_enabled = True
        self._start_ts: float | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick_time)
        self._build()
        self.setCursor(Qt.PointingHandCursor)

    def _build(self):
        self.setMinimumSize(300, 210)
        self._apply_state("idle")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)

        header = QHBoxLayout()
        header.setSpacing(6)
        self._name_lbl = QLabel(self._channel_id)
        self._name_lbl.setFont(QFont(FONT_FAMILY.split(",")[0].strip('"'), 14, QFont.Bold))
        self._name_lbl.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;")
        header.addWidget(self._name_lbl)
        header.addStretch()

        self._time_caption = QLabel("TestTime")
        self._time_caption.setFont(QFont(FONT_FAMILY.split(",")[0].strip('"'), 10))
        self._time_caption.setStyleSheet(
            f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;"
        )
        header.addWidget(self._time_caption, 0, Qt.AlignVCenter)

        self._time_lbl = QLabel("--:--.--")
        self._time_lbl.setFont(QFont(FONT_FAMILY.split(",")[0].strip('"'), 11))
        self._time_lbl.setStyleSheet(
            f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;"
        )
        self._time_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.addWidget(self._time_lbl)
        layout.addLayout(header)
        layout.addStretch()

        # 主页单通道卡片内的 SN 扫描框（多通道测试共用全局 Start）
        self.sn_input = QLineEdit()
        self.sn_input.setPlaceholderText("扫描 SN")
        self.sn_input.setFixedHeight(30)
        self.sn_input.setStyleSheet(f"""
            QLineEdit {{
                border: 1px solid {Colors.BORDER};
                border-radius: 5px;
                padding: 2px 8px;
                font-size: 13px;
                background: white;
            }}
            QLineEdit:focus {{
                border: 2px solid {Colors.PRIMARY};
                padding: 1px 7px;
            }}
            QLineEdit:disabled {{
                background: {Colors.WINDOW_BG};
                color: {Colors.TEXT_TERTIARY};
            }}
        """)
        layout.addWidget(self.sn_input)
        layout.addStretch()

        self._status_lbl = QLabel("等待中…")
        self._status_lbl.setFont(QFont(FONT_FAMILY.split(",")[0].strip('"'), 22, QFont.Bold))
        self._status_lbl.setStyleSheet(f"color: {Colors.WARNING}; background: transparent; border: none;")
        self._status_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._status_lbl)
        layout.addStretch()

        # 独立的 Input / Pass / Fail 统计（固定高度，贴卡片底部）
        metrics = QWidget()
        metrics.setStyleSheet("background: transparent;")
        metrics.setFixedHeight(40)
        metrics_layout = QHBoxLayout(metrics)
        metrics_layout.setContentsMargins(0, 0, 0, 0)
        metrics_layout.setSpacing(8)
        self._metric_values: dict[str, QLabel] = {}
        for key, label in (
            ("input", "Input"),
            ("pass", "Pass"),
            ("fail", "Fail"),
        ):
            col = QVBoxLayout()
            col.setSpacing(0)
            value = QLabel("0")
            value.setFont(QFont(FONT_FAMILY.split(",")[0].strip('"'), 16, QFont.Bold))
            value.setStyleSheet(
                f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;"
            )
            value.setAlignment(Qt.AlignCenter)
            value.setFixedHeight(22)
            caption = QLabel(label)
            caption.setFont(QFont(FONT_FAMILY.split(",")[0].strip('"'), 10))
            caption.setStyleSheet(
                f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;"
            )
            caption.setAlignment(Qt.AlignCenter)
            caption.setFixedHeight(14)
            col.addWidget(value)
            col.addWidget(caption)
            metrics_layout.addLayout(col, 1)
            self._metric_values[key] = value
        layout.addWidget(metrics)

    def _apply_state(self, state: str):
        """按测试状态切换卡片背景：等待/测试中/Pass/Fail，颜色保持低饱和。"""
        bg = {
            "idle": Colors.CONTROL_BG,
            "running": "#FBFE86",
            "pass": "#B8FF8A",
            "fail": "#FF7051",
            "disabled": "#EFF0EE",
        }.get(state, Colors.CONTROL_BG)
        self.setStyleSheet(f"""
            _ChannelCard {{
                background-color: {bg};
                border: none;
                border-radius: 10px;
            }}
        """)

    def mousePressEvent(self, event):
        self.clicked.emit(self._channel_id)

    def set_test_enabled(self, enabled: bool):
        """未勾选“是否测试”的通道仅展示，不参与测试。"""
        self._test_enabled = enabled
        self.sn_input.setEnabled(enabled)
        self.reset()

    def get_sn(self) -> str:
        return self.sn_input.text().strip()

    def clear_sn(self):
        self.sn_input.clear()

    @property
    def test_enabled(self) -> bool:
        return self._test_enabled

    def set_running(self):
        if not self._test_enabled:
            return
        self._finished = False
        self._apply_state("running")
        self._start_ts = time.monotonic()
        self._time_lbl.setText("00:00.00")
        self._timer.start()
        self._status_lbl.setText("RUNNING")
        self._status_lbl.setStyleSheet(f"color: {_TEXT_RUNNING}; font-weight: bold; background: transparent; border: none;")
        self._update_detail()

    def set_finished(self, overall_pass: bool):
        if not self._test_enabled:
            return
        self._finished = True
        self._overall_pass = overall_pass
        self._timer.stop()
        self._time_lbl.setText(self._format_elapsed())
        # 整个测试单元只统计一次
        self._input_count += 1
        if not overall_pass:
            self._fail_count += 1
        self._apply_state("pass" if overall_pass else "fail")
        if overall_pass:
            self._status_lbl.setText("PASS")
            self._status_lbl.setStyleSheet(f"color: {_TEXT_PASS}; font-weight: bold; background: transparent; border: none;")
        else:
            self._status_lbl.setText("FAIL")
            self._status_lbl.setStyleSheet(f"color: {_TEXT_FAIL}; font-weight: bold; background: transparent; border: none;")
        self._update_detail()

    def _tick_time(self):
        self._time_lbl.setText(self._format_elapsed())

    def _format_elapsed(self) -> str:
        if self._start_ts is None:
            return "--:--.--"
        elapsed = time.monotonic() - self._start_ts
        total = int(elapsed)
        centis = int((elapsed - total) * 100)
        hours, rem = divmod(total, 3600)
        minutes, seconds = divmod(rem, 60)
        if hours:
            return f"{hours}:{minutes:02d}:{seconds:02d}.{centis:02d}"
        return f"{minutes:02d}:{seconds:02d}.{centis:02d}"

    def _update_detail(self):
        pass_count = self._input_count - self._fail_count
        self._metric_values["input"].setText(str(self._input_count))
        self._metric_values["pass"].setText(str(pass_count))
        self._metric_values["fail"].setText(str(self._fail_count))

    def reset(self, clear_counts: bool = True):
        if clear_counts:
            self._input_count = 0
            self._fail_count = 0
        self._finished = False
        self._overall_pass = True
        self._timer.stop()
        self._start_ts = None
        self._time_lbl.setText("--:--.--")
        self._apply_state("idle" if self._test_enabled else "disabled")
        if not self._test_enabled:
            self._status_lbl.setText("不测试")
            self._status_lbl.setStyleSheet(
                f"color: {Colors.TEXT_TERTIARY}; font-weight: bold; background: transparent; border: none;"
            )
            for value in self._metric_values.values():
                value.setText("-")
            return
        self._status_lbl.setText("等待中…")
        self._status_lbl.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-weight: bold; background: transparent; border: none;")
        self._update_detail()


class SummaryTab(QWidget):
    """多通道测试汇总页。"""

    channel_selected = Signal(str)  # 请求切换到指定通道 Tab

    def __init__(self, channel_count: int, enabled_flags: list[bool] | None = None,
                 parent=None):
        super().__init__(parent)
        self._channel_count = channel_count
        self._enabled_flags = enabled_flags or [True] * channel_count
        self._cards: dict[str, _ChannelCard] = {}
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(12)

        title = QLabel("多通道测试总览")
        title.setFont(QFont(FONT_FAMILY.split(",")[0].strip('"'), 16, QFont.Bold))
        title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        layout.addWidget(title)

        self._grid = QGridLayout()
        self._grid.setSpacing(20)
        # 每行最多 4 个；通道少于 4 个时列数跟着减少，卡片按行等比拉伸
        self._columns = max(1, min(self._channel_count, 4))
        self._rows = max(1, (self._channel_count + self._columns - 1) // self._columns)
        for col in range(self._columns):
            self._grid.setColumnStretch(col, 1)
        for row in range(self._rows):
            self._grid.setRowStretch(row, 1)
        layout.addLayout(self._grid, 1)

        # 创建通道卡片
        for i in range(self._channel_count):
            ch = f"CH{i + 1}"
            card = _ChannelCard(ch)
            card.set_test_enabled(
                self._enabled_flags[i] if i < len(self._enabled_flags) else True
            )
            card.clicked.connect(self.channel_selected.emit)
            card.sn_input.returnPressed.connect(
                lambda ch=ch: self.focus_next_sn(ch)
            )
            self._cards[ch] = card
            row, col = divmod(i, self._columns)
            self._grid.addWidget(card, row, col)

    @property
    def cards(self) -> dict[str, _ChannelCard]:
        return self._cards

    def get_card(self, channel_id: str) -> _ChannelCard | None:
        return self._cards.get(channel_id)

    def focus_next_sn(self, channel_id: str):
        """扫描完当前通道 SN 后，焦点跳到下一个已勾选通道的 SN 输入框。"""
        ids = list(self._cards)
        try:
            start = ids.index(channel_id) + 1
        except ValueError:
            start = 0
        for ch in ids[start:] + ids[:start]:
            card = self._cards[ch]
            if card.test_enabled:
                card.sn_input.setFocus()
                card.sn_input.selectAll()
                return

    def reset_all(self, clear_counts: bool = True):
        for card in self._cards.values():
            card.reset(clear_counts=clear_counts)
