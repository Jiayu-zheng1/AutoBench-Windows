"""设置对话框 — 左侧标签栏 + 右侧滚动卡片，滚动联动高亮。"""

import os

import serial.tools.list_ports
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    CheckBox,
    ComboBox,
    FluentIcon,
    InfoBar,
    InfoBarIcon,
    InfoBarPosition,
    LineEdit,
    PasswordLineEdit,
    PrimaryPushButton,
    SwitchButton,
)

from app.utils.config import (
    RESTART_REQUIRED_KEYS,
    load_channel_config,
    load_config,
    save_channel_config,
    save_config,
)
from app.utils.logger import get_logger
from app.utils.paths import output_base
from app.views.theme import BORDER_RADIUS, FONT_FAMILY, Colors

logger = get_logger("Settings")
from app.controllers.instrument_manager import InstrumentManager

# ═══════════════════════════════════════════════════════════════════════════
#  工具函数
# ═══════════════════════════════════════════════════════════════════════════


def _list_serial_ports():
    return [p.device for p in serial.tools.list_ports.comports()]


def _channel_cfg_signature(cfg: dict) -> tuple[tuple[str, ...], tuple[bool, ...]]:
    """把通道配置补齐到 8 项后比较，忽略文件里只存了前 N 项的差异。"""
    ids = ["", "", "", "", "", "", "", ""]
    flags = [True, True, True, True, True, True, True, True]
    for i, value in enumerate((cfg.get("location_ids") or [])[:8]):
        ids[i] = value or ""
    for i, value in enumerate((cfg.get("channels_enabled") or [])[:8]):
        flags[i] = bool(value)
    return tuple(ids), tuple(flags)


def _font(size: int = 12, bold: bool = False) -> QFont:
    family = FONT_FAMILY.split(",")[0].strip('"')
    f = QFont(family, size)
    if bold:
        f.setBold(True)
    return f


# ═══════════════════════════════════════════════════════════════════════════
#  设置卡片基类
# ═══════════════════════════════════════════════════════════════════════════


class _SettingCard(QFrame):
    """基础设置卡片：左侧图标 → 标题+描述 → 右侧控件。"""

    def __init__(self, icon, title: str, content: str = "", parent=None):
        super().__init__(parent)
        self._build(icon, title, content)

    def _build(self, icon, title, content):
        self.setFixedHeight(60)
        self.setStyleSheet(f"""
            _SettingCard {{
                background-color: white;
                border: 1px solid #E5E5EA;
                border-radius: {BORDER_RADIUS}px;
            }}
            _SettingCard:hover {{ border-color: {Colors.PRIMARY}; }}
        """)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(12)

        # 图标
        icon_lbl = QLabel()
        if isinstance(icon, FluentIcon):
            icon_lbl.setPixmap(icon.icon().pixmap(22, 22))
        icon_lbl.setFixedSize(36, 36)
        icon_lbl.setAlignment(Qt.AlignCenter)
        row.addWidget(icon_lbl)

        # 文字
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self._title_lbl = QLabel(title)
        self._title_lbl.setFont(_font(13, bold=True))
        self._title_lbl.setStyleSheet(
            f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;"
        )
        text_col.addWidget(self._title_lbl)

        self._content_lbl = QLabel(content)
        self._content_lbl.setFont(_font(11))
        self._content_lbl.setStyleSheet(
            f"color: {Colors.TEXT_SECONDARY}; background: transparent; border: none;"
        )
        self._content_lbl.setWordWrap(True)
        text_col.addWidget(self._content_lbl)
        row.addLayout(text_col, 1)

        self._right_layout = QHBoxLayout()
        self._right_layout.setSpacing(8)
        row.addLayout(self._right_layout)

    def set_content(self, text: str):
        self._content_lbl.setText(text)


class _PushSettingCard(_SettingCard):
    """可点击选择路径的卡片。"""

    clicked = Signal()

    def __init__(self, icon, title: str, content: str = "", parent=None):
        super().__init__(icon, title, content, parent)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        self.clicked.emit()


class _SwitchCard(_SettingCard):
    """带 SwitchButton 的卡片。"""

    def __init__(self, icon, title: str, content: str = "", parent=None):
        super().__init__(icon, title, content, parent)
        self._switch = SwitchButton()
        self._right_layout.addWidget(self._switch)

    @property
    def switch(self):
        return self._switch


class _ComboCard(_SettingCard):
    """带 ComboBox 的卡片。"""

    def __init__(self, icon, title: str, content: str = "", parent=None):
        super().__init__(icon, title, content, parent)
        self._combo = ComboBox()
        self._combo.setMinimumWidth(220)
        self._right_layout.addWidget(self._combo)

    @property
    def combo(self):
        return self._combo


class _LineEditCard(_SettingCard):
    """带 LineEdit 的卡片。"""

    def __init__(self, icon, title: str, content: str = "", parent=None):
        super().__init__(icon, title, content, parent)
        self._edit = LineEdit()
        self._edit.setMinimumWidth(220)
        self._edit.setClearButtonEnabled(True)
        self._right_layout.addWidget(self._edit)

    @property
    def edit(self):
        return self._edit


# ═══════════════════════════════════════════════════════════════════════════
#  多通道配置卡片
# ═══════════════════════════════════════════════════════════════════════════


class _ChannelConfigCard(QFrame):
    """单通道配置卡片：Location path / Location ID + 是否测试 + 状态。"""

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self._index = index
        self._test_enabled = True
        self._connected = False
        self._build()

    def _build(self):
        self.setStyleSheet(f"""
            _ChannelConfigCard {{
                background-color: white;
                border: 1px solid #E5E5EA;
                border-radius: {BORDER_RADIUS}px;
            }}
            _ChannelConfigCard:hover {{ border-color: {Colors.PRIMARY}; }}
        """)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(6)

        # ── 标题行：通道名 + 是否测试 + 状态 + 折叠按钮 ──
        header = QHBoxLayout()
        header.setSpacing(8)
        self._name_lbl = QLabel(f"通道 {self._index + 1}")
        self._name_lbl.setFont(_font(14, bold=True))
        self._name_lbl.setStyleSheet(
            f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;"
        )
        header.addWidget(self._name_lbl)

        self._test_check = CheckBox("是否测试")
        self._test_check.setChecked(self._test_enabled)
        self._test_check.toggled.connect(self._on_test_enabled_changed)
        header.addWidget(self._test_check)
        header.addStretch()

        self._status_text = QLabel("未配置")
        self._status_text.setFont(_font(11))
        self._status_text.setStyleSheet(
            f"color: {Colors.TEXT_TERTIARY}; background: transparent; border: none;"
        )
        header.addWidget(self._status_text)
        outer.addLayout(header)

        # ── 通道配置内容 ──
        self._body = QWidget()
        body = QVBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(6)

        # DUT Location path
        dut_row = QHBoxLayout()
        dut_row.setSpacing(12)
        dut_label = QLabel("Location path")
        dut_label.setFont(_font(12))
        dut_label.setFixedWidth(104)
        dut_label.setStyleSheet(
            f"color: {Colors.TEXT_SECONDARY}; background: transparent; border: none;"
        )
        dut_row.addWidget(dut_label)
        self._loc_edit = LineEdit()
        self._loc_edit.setPlaceholderText("如 1-3.4")
        self._loc_edit.setClearButtonEnabled(True)
        self._loc_edit.setMinimumWidth(180)
        self._loc_edit.textChanged.connect(self._refresh_status)
        dut_row.addWidget(self._loc_edit, 1)
        body.addLayout(dut_row)

        outer.addWidget(self._body)

    # ── 公共属性 ──

    @property
    def loc_edit(self) -> LineEdit:
        return self._loc_edit

    @property
    def index(self) -> int:
        return self._index

    def get_location_id(self) -> str:
        return self._loc_edit.text().strip()

    def set_location_id(self, val: str):
        self._loc_edit.setText(val)
        self._refresh_status()

    # ── 是否测试 ──

    @property
    def test_check(self) -> CheckBox:
        return self._test_check

    def is_test_enabled(self) -> bool:
        return self._test_enabled

    def set_test_enabled(self, enabled: bool):
        self._test_check.setChecked(enabled)

    def _on_test_enabled_changed(self, checked: bool):
        self._test_enabled = checked
        self._refresh_status()

    def set_status(self, connected: bool):
        """更新该通道当前是否检测到 DUT 串口。"""
        self._connected = bool(connected)
        self._refresh_status()

    def _refresh_status(self):
        """状态文案：不测试 / 未配置 / 已连接 / 未连接。"""
        if not self._test_enabled:
            text, color = "不测试", Colors.TEXT_TERTIARY
        elif not self.get_location_id():
            text, color = "未配置", Colors.TEXT_TERTIARY
        elif self._connected:
            text, color = "已连接", Colors.SUCCESS
        else:
            text, color = "未连接", Colors.TEXT_SECONDARY
        self._status_text.setText(text)
        weight = "600" if self._connected and self._test_enabled else "400"
        self._status_text.setStyleSheet(
            f"color: {color}; font-weight: {weight}; background: transparent; border: none;"
        )


# ═══════════════════════════════════════════════════════════════════════════
#  多通道设置分组
# ═══════════════════════════════════════════════════════════════════════════


class _MultiChannelGroup(QFrame):
    """多通道设置分组：所有通道配置统一折叠/展开。"""

    def __init__(self, cards: list[_ChannelConfigCard], parent=None):
        super().__init__(parent)
        self._cards = cards
        self._collapsed = False
        self._build()

    def _build(self):
        self.setStyleSheet(f"""
            _MultiChannelGroup {{
                background-color: white;
                border: 1px solid #E5E5EA;
                border-radius: {BORDER_RADIUS}px;
            }}
        """)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("通道配置")
        title.setFont(_font(14, bold=True))
        title.setStyleSheet(
            f"color: {Colors.TEXT_PRIMARY}; background: transparent; border: none;"
        )
        header.addWidget(title)

        self._count_lbl = QLabel("")
        self._count_lbl.setFont(_font(11))
        self._count_lbl.setStyleSheet(
            f"color: {Colors.TEXT_TERTIARY}; background: transparent; border: none;"
        )
        header.addWidget(self._count_lbl)
        header.addStretch()

        self._toggle_btn = QPushButton("展开")
        self._toggle_btn.setFixedWidth(48)
        self._toggle_btn.setCursor(Qt.PointingHandCursor)
        self._toggle_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {Colors.PRIMARY};
                border: none;
                font-size: 12px;
                padding: 0;
            }}
            QPushButton:hover {{ color: {Colors.PRIMARY_HOVER}; }}
        """)
        self._toggle_btn.clicked.connect(self.toggle_collapsed)
        header.addWidget(self._toggle_btn)
        outer.addLayout(header)

        self._body = QWidget()
        body = QVBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        for card in self._cards:
            body.addWidget(card)
        outer.addWidget(self._body)

    def set_channel_count(self, count: int):
        count = max(0, count)
        self._count_lbl.setText(f"{count} 个通道")
        for i, card in enumerate(self._cards):
            card.setVisible(i < count)
        self.updateGeometry()

    def toggle_collapsed(self):
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool):
        self._collapsed = collapsed
        self._body.setVisible(not collapsed)
        self._toggle_btn.setText("展开" if collapsed else "收起")
        self.updateGeometry()

    @property
    def is_collapsed(self) -> bool:
        return self._collapsed


# ═══════════════════════════════════════════════════════════════════════════
#  仪器卡片行
# ═══════════════════════════════════════════════════════════════════════════


class _InstrumentRow(QFrame):
    """单台仪器连接卡片。"""

    signal_connect = Signal(str)
    signal_disconnect = Signal(str)

    def __init__(
        self, device_id: str, display_name: str, port_types: list[str], parent=None
    ):
        super().__init__(parent)
        self._device_id = device_id
        self._port_types = port_types
        self._connected = False
        self._port_combo: ComboBox | None = None
        self._addr_input: LineEdit | None = None
        self._connect_btn: PrimaryPushButton | None = None
        self._status_lbl: QLabel | None = None
        self._mode_radios: dict = {}
        self._build(display_name)

    def _build(self, display_name):
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet(f"""
            _InstrumentRow {{
                background-color: white;
                border: 1px solid #E5E5EA;
                border-radius: {BORDER_RADIUS}px;
            }}
            _InstrumentRow:hover {{ border-color: {Colors.PRIMARY}; }}
        """)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(12)

        name_lbl = QLabel(display_name)
        name_lbl.setFont(_font(13, bold=True))
        name_lbl.setFixedWidth(160)
        name_lbl.setStyleSheet(
            f"color: {Colors.TEXT_PRIMARY}; background: transparent;"
        )
        row.addWidget(name_lbl)

        has_usb = "USB" in self._port_types
        has_gpib = "GPIB" in self._port_types

        if len(self._port_types) > 1:
            from qfluentwidgets import RadioButton

            for pt in self._port_types:
                rb = RadioButton(pt)
                rb.setChecked(pt == "USB")
                rb.toggled.connect(self._make_handler(pt))
                self._mode_radios[pt] = rb
                row.addWidget(rb)
        else:
            mode_lbl = QLabel(self._port_types[0])
            mode_lbl.setFixedWidth(60)
            mode_lbl.setFont(_font(12))
            mode_lbl.setStyleSheet(
                f"color: {Colors.TEXT_SECONDARY}; background: transparent;"
            )
            row.addWidget(mode_lbl)

        row.addSpacing(8)

        # 构造时即挂父控件：无父控件的控件是顶层窗口，
        # setVisible(True) 会把它临时显示成独立窗口（打开设置时闪几下白窗）
        self._port_combo = ComboBox(self)
        self._port_combo.setMinimumWidth(200)
        self._port_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        ports = _list_serial_ports()
        if ports:
            self._port_combo.addItems(ports)
        self._port_combo.setVisible(has_usb)
        row.addWidget(self._port_combo, 1)

        self._addr_input = LineEdit(self)
        self._addr_input.setMinimumWidth(100)
        self._addr_input.setPlaceholderText("GPIB 地址")
        self._addr_input.setVisible(has_gpib)
        row.addWidget(self._addr_input, 1)

        row.addStretch()

        self._connect_btn = PrimaryPushButton("连接")
        self._connect_btn.setFixedSize(80, 32)
        self._connect_btn.clicked.connect(self._on_connect)
        row.addWidget(self._connect_btn)

        self._status_lbl = QLabel("未连接")
        self._status_lbl.setFixedWidth(50)
        self._status_lbl.setFont(_font(11))
        self._status_lbl.setStyleSheet(
            f"color: {Colors.TEXT_TERTIARY}; background: transparent;"
        )
        row.addWidget(self._status_lbl)

    def _make_handler(self, mode: str):
        def handler(checked: bool):
            if checked:
                self._port_combo.setVisible(mode == "USB")
                self._addr_input.setVisible(mode == "GPIB")

        return handler

    def _on_connect(self):
        if self._connected:
            self.signal_disconnect.emit(self._device_id)
        else:
            # 连接前先同步当前选择的模式+端口到 InstrumentManager，
            # 否则 reconnect_device() 会读取已过时的旧配置
            self._sync_config_before_connect()
            self.signal_connect.emit(self._device_id)

    def _sync_config_before_connect(self):
        """将当前模式+端口写入 InstrumentManager，确保重连使用最新选择。"""
        from app.controllers.instrument_manager import InstrumentManager

        mgr = InstrumentManager.instance()
        mode = self.get_mode()
        port = self.get_port_value()

        if self._device_id == "34970A":
            mgr.update_config(
                dmm_mode=mode,
                dmm_port=port if mode == "usb" else mgr.config.get("dmm_port", ""),
                dmm_gpib=port if mode == "gpib" else mgr.config.get("dmm_gpib", "11"),
            )
        elif self._device_id == "IT6382":
            mgr.update_config(
                ps_mode=mode,
                ps_usb_port=port if mode == "usb" else mgr.config.get("ps_usb_port", ""),
                ps_port=port if mode == "gpib" else mgr.config.get("ps_port", "8"),
            )
        # Relayboard 只有 USB，无需同步模式

    def get_mode(self) -> str:
        if self._mode_radios:
            for pt, rb in self._mode_radios.items():
                if rb.isChecked():
                    return pt.lower()
        return self._port_types[0].lower()

    def get_port_value(self) -> str:
        if self.get_mode() == "usb":
            return self._port_combo.currentText().strip()
        return self._addr_input.text().strip()

    def set_port_value(self, value: str):
        if self.get_mode() == "usb":
            idx = self._port_combo.findText(value)
            if idx >= 0:
                self._port_combo.setCurrentIndex(idx)
            elif value:
                self._port_combo.insertItem(0, value)
                self._port_combo.setCurrentIndex(0)
        else:
            self._addr_input.setText(value)

    def set_mode(self, mode: str):
        mode = mode.upper()
        rb = self._mode_radios.get(mode)
        if rb:
            rb.setChecked(True)
        self._port_combo.setVisible(mode == "USB")
        self._addr_input.setVisible(mode == "GPIB")

    def set_status(self, connected: bool, detail: str):
        self._connected = connected
        if connected:
            self._status_lbl.setText("已连接")
            self._status_lbl.setStyleSheet(
                f"color: {Colors.SUCCESS}; font-weight: 600; background: transparent;"
            )
            self._connect_btn.setText("断开")
        else:
            short = detail[:12] if detail else "未连接"
            self._status_lbl.setText(short)
            self._status_lbl.setStyleSheet(
                f"color: {Colors.TEXT_TERTIARY}; background: transparent;"
            )
            self._connect_btn.setText("连接")


# ═══════════════════════════════════════════════════════════════════════════
#  左侧标签按钮（可高亮）
# ═══════════════════════════════════════════════════════════════════════════


class _SectionGroup(QFrame):
    """可折叠设置分组：点击标题展开/收起本组细项卡片。"""

    def __init__(self, icon: FluentIcon, title: str, parent=None):
        super().__init__(parent)
        self._title = title
        self._collapsed = True
        self._build(icon)

    def _build(self, icon: FluentIcon):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        self._header_btn = QPushButton()
        self._header_btn.setIcon(icon.icon())
        self._header_btn.setCursor(Qt.PointingHandCursor)
        self._header_btn.setFixedHeight(44)
        self._header_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: white;
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid #E5E5EA;
                border-radius: {BORDER_RADIUS}px;
                font-size: 14px;
                font-weight: 600;
                text-align: left;
                padding-left: 16px;
            }}
            QPushButton:hover {{ border-color: {Colors.PRIMARY}; }}
        """)
        self._header_btn.clicked.connect(self.toggle)
        outer.addWidget(self._header_btn)

        self._body = QWidget()
        self._body.setStyleSheet("background: transparent;")
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(10)
        outer.addWidget(self._body)

        self.set_collapsed(True)

    @property
    def body_layout(self) -> QVBoxLayout:
        return self._body_layout

    @property
    def is_collapsed(self) -> bool:
        return self._collapsed

    def toggle(self):
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool):
        self._collapsed = collapsed
        self._body.setVisible(not collapsed)
        self._update_text()
        self.updateGeometry()

    def _update_text(self):
        arrow = "▸" if self._collapsed else "▾"
        self._header_btn.setText(f"{self._title}    {arrow}")


# ═══════════════════════════════════════════════════════════════════════════
#  设置对话框主类 — 可折叠分组
# ═══════════════════════════════════════════════════════════════════════════


class SettingsDialog(QDialog):
    """设置对话框：滚动区内按大类折叠分组，展开后编辑细项。"""

    signal_reconnect = Signal(str)
    signal_disconnect = Signal(str)
    signal_restart = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mgr = InstrumentManager.instance()
        self._rows: dict[str, _InstrumentRow] = {}
        self._system_config = load_config()
        self._original_config = dict(self._system_config)
        self._original_channel_cfg = dict(load_channel_config())
        self._sections: dict[str, _SectionGroup] = {}
        self._current_layout: QVBoxLayout | None = None
        self._is_unlocked = False

        self.setWindowTitle("设置")
        self.resize(1050, 600)
        self.setMinimumSize(780, 600)
        self.setWindowModality(Qt.ApplicationModal)

        self._build_ui()
        self._build_all_cards()
        self._load_instrument_config()

        # 初始锁定所有编辑控件
        self._set_editing_enabled(False)

    # ── UI 构建 ────────────────────────────────────────────────────────

    def _build_ui(self):
        self.setStyleSheet(f"QDialog {{ background-color: {Colors.WINDOW_BG}; }}")

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 12, 20, 12)
        root.setSpacing(0)

        # 标题行：标题 + 密码
        title_row = QHBoxLayout()
        title = QLabel("设置")
        title.setFont(_font(18, bold=True))
        title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        title_row.addWidget(title)
        title_row.addStretch()

        self._pwd_edit = PasswordLineEdit()
        self._pwd_edit.setPlaceholderText("输入密码解锁编辑")
        self._pwd_edit.setFixedWidth(200)
        self._pwd_edit.textChanged.connect(self._on_password_changed)
        title_row.addWidget(self._pwd_edit)

        root.addLayout(title_row)
        root.addSpacing(12)

        # ── 单列滚动区：每个大类一个可折叠分组 ──
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
        )

        self._content = QWidget()
        self._content.setStyleSheet("background: transparent;")
        self._card_layout = QVBoxLayout(self._content)
        self._card_layout.setContentsMargins(0, 4, 4, 16)
        self._card_layout.setSpacing(10)

        self._scroll.setWidget(self._content)
        root.addWidget(self._scroll, 1)

        # 底部保存按钮
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._save_btn = PrimaryPushButton(FluentIcon.SAVE, "保存并关闭")
        self._save_btn.setFixedWidth(140)
        self._save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(self._save_btn)
        root.addLayout(btn_row)

    def _begin_section(self, title: str, icon: FluentIcon) -> _SectionGroup:
        """创建折叠分组并切换后续卡片的插入位置。"""
        group = _SectionGroup(icon, title)
        self._card_layout.addWidget(group)
        self._sections[title] = group
        self._current_layout = group.body_layout
        return group

    # ── 卡片构建 ────────────────────────────────────────────────────────

    def _build_all_cards(self):
        self._build_general_cards()
        self._build_serial_cards()
        self._build_multi_cards()
        self._build_sfc_cards()
        self._build_instrument_cards()
        self._card_layout.addStretch()

    def _build_instrument_cards(self):
        self._begin_section("仪器设置", FluentIcon.DEVELOPER_TOOLS)

        self._auto_connect_card = _SwitchCard(
            FluentIcon.CONNECT,
            "自动连接仪器",
            "启动软件时自动检测并连接三台仪器；关闭后需在下方手动连接（修改后需重启）",
        )
        self._auto_connect_card.switch.setChecked(
            self._system_config.get("auto_connect_instruments", True)
        )
        self._add_card(self._auto_connect_card)

        self._dmm_row = _InstrumentRow("34970A", "34970A 数字万用表", ["USB", "GPIB"])
        self._dmm_row.signal_connect.connect(self.signal_reconnect.emit)
        self._dmm_row.signal_disconnect.connect(self.signal_disconnect.emit)
        self._add_card(self._dmm_row)
        self._rows["34970A"] = self._dmm_row

        self._ps_row = _InstrumentRow("IT6382", "IT6382 程控电源", ["USB", "GPIB"])
        self._ps_row.signal_connect.connect(self.signal_reconnect.emit)
        self._ps_row.signal_disconnect.connect(self.signal_disconnect.emit)
        self._add_card(self._ps_row)
        self._rows["IT6382"] = self._ps_row

        self._relay_row = _InstrumentRow("Relayboard", "Relayboard 继电器板", ["USB"])
        self._relay_row.signal_connect.connect(self.signal_reconnect.emit)
        self._relay_row.signal_disconnect.connect(self.signal_disconnect.emit)
        self._add_card(self._relay_row)
        self._rows["Relayboard"] = self._relay_row

        # 刷新端口按钮
        refresh_row = QHBoxLayout()
        refresh_row.addStretch()
        refresh_btn = PrimaryPushButton("刷新串口列表")
        refresh_btn.setFixedWidth(130)
        refresh_btn.clicked.connect(self._refresh_ports)
        refresh_row.addWidget(refresh_btn)
        self._add_layout(refresh_row)

    def _build_sfc_cards(self):
        self._begin_section("SFC 设置", FluentIcon.GLOBE)

        self._sfc_url_card = _LineEditCard(
            FluentIcon.CLOUD, "SFC Server URL", "SFC 服务器的完整地址"
        )
        self._sfc_url_card.edit.setPlaceholderText(
            "http://0.0.0.0:8081/Command_Code.asmx/command_code_for_webservice?"
        )
        stored = self._system_config.get("sfc_url", "")
        if stored:
            self._sfc_url_card.edit.setText(stored)
        self._add_card(self._sfc_url_card)

        self._sfc_online_card = _SwitchCard(
            FluentIcon.LINK,
            "UOP 在线模式",
            "开启后向 SFC 系统实时上报测试结果；关闭则离线运行",
        )
        self._sfc_online_card.switch.setChecked(
            self._system_config.get("sfc_online", False)
        )
        self._add_card(self._sfc_online_card)

        self._sfc_vip_card = _LineEditCard(
            FluentIcon.WIFI, "VIP 地址 (Terminal IP)", "SFC 系统绑定的终端 IP 地址"
        )
        self._sfc_vip_card.edit.setPlaceholderText("0.0.0.0")
        stored_vip = self._system_config.get("sfc_vip", "")
        if stored_vip:
            self._sfc_vip_card.edit.setText(stored_vip)
        self._add_card(self._sfc_vip_card)

    def _build_serial_cards(self):
        self._begin_section("串口设置", FluentIcon.LINK)

        self._baud_card = _ComboCard(
            FluentIcon.SPEED_HIGH, "DUT 波特率", "与 DUT 串口通信的速率（单/多通道共用）"
        )
        self._baud_card.combo.addItems(["9600", "115200", "921600"])
        self._baud_card.combo.setCurrentText(
            str(self._system_config.get("dut_baud_rate", 921600))
        )
        self._add_card(self._baud_card)

        self._location_id_card = _LineEditCard(
            FluentIcon.PIN,
            "DUT Location path",
            "单通道模式下的 USB 物理端口路径（如 1-3.4），用于自动模式识别 DUT",
        )
        stored_loc = self._system_config.get("dut_location_id", "")
        if stored_loc:
            self._location_id_card.edit.setText(stored_loc)
        self._location_id_card.edit.setPlaceholderText("如 1-3.4")
        self._add_card(self._location_id_card)

        self._interface_card = _ComboCard(
            FluentIcon.LINK,
            "DUT 串口接口",
            "复合设备同时暴露 MI_00 / MI_02 时，选择实际用于测试的接口（单/多通道共用，修改后需重启）",
        )
        self._interface_card.combo.addItems(
            ["任意", "MI_00", "MI_01", "MI_02", "MI_03"]
        )
        stored_iface = self._system_config.get("dut_interface", "")
        self._interface_card.combo.setCurrentText(stored_iface or "任意")
        self._add_card(self._interface_card)

        self._auto_test_card = _SwitchCard(
            FluentIcon.ROBOT,
            "自动测试模式",
            "开启后监控 DUT 串口，检测到连接自动开始测试（单/多通道共用，无需点 Start）",
        )
        self._auto_test_card.switch.setChecked(
            self._system_config.get("auto_test_mode", False)
        )
        self._add_card(self._auto_test_card)

        # DUT 设备列表（单/多通道共用）
        self._dut_list_card = _PushSettingCard(
            FluentIcon.INFO,
            "可用 DUT 设备",
            "点击输入 VID/PID 查询匹配的 DUT 串口，复制 Location path 到通道配置（单/多通道共用）",
        )
        self._dut_list_card.clicked.connect(self._on_show_dut_list)
        self._add_card(self._dut_list_card)


    def _build_multi_cards(self):
        self._begin_section("多通道设置", FluentIcon.IOT)

        self._multi_channel_card = _SwitchCard(
            FluentIcon.IOT,
            "多通道测试模式",
            "开启后同时测试多个 DUT，每个通道独立串口（切换即时生效）",
        )
        self._multi_channel_card.switch.setChecked(
            self._system_config.get("multi_channel_mode", False)
        )
        self._multi_channel_card.switch.checkedChanged.connect(self._on_multi_channel_toggled)
        self._add_card(self._multi_channel_card)

        # 通道数量
        self._channel_count_card = _ComboCard(
            FluentIcon.MENU,
            "通道数量",
            "同时测试的 DUT 数量（修改后需重启）",
        )
        self._channel_count_card.combo.addItems([str(i) for i in range(1, 9)])
        self._channel_count_card.combo.setCurrentText(
            str(self._system_config.get("channel_count", 4))
        )
        self._channel_count_card.combo.currentTextChanged.connect(self._on_channel_count_changed)
        self._add_card(self._channel_count_card)

        # 每个通道的配置卡片（Location ID / path + 是否测试）
        self._channel_cards: list[_ChannelConfigCard] = []
        _ch_cfg = load_channel_config()
        channel_ids = _ch_cfg.get("location_ids", self._system_config.get("channel_location_ids", ["", "", "", ""]))
        enabled_flags = _ch_cfg.get(
            "channels_enabled",
            self._system_config.get("channel_test_enabled", []),
        )
        for i in range(8):
            card = _ChannelConfigCard(i)
            card.set_test_enabled(
                enabled_flags[i] if i < len(enabled_flags) else True
            )
            if i < len(channel_ids):
                card.set_location_id(channel_ids[i])
            self._channel_cards.append(card)

        self._multi_group = _MultiChannelGroup(self._channel_cards)
        self._add_card(self._multi_group)

        # 初始同步可见性
        self._sync_channel_loc_visibility()
        if self._multi_channel_card.switch.isChecked():
            self._multi_group.set_collapsed(True)

    def _build_general_cards(self):
        self._begin_section("通用设置", FluentIcon.SETTING)

        self._fail_stop_card = _SwitchCard(
            FluentIcon.CANCEL_MEDIUM,
            "Fail 时继续测试",
            "开启后测试项失败仍继续执行后续测试；关闭则失败后立即停止",
        )
        self._fail_stop_card.switch.setChecked(
            not self._system_config.get("fail_stop_test", True)
        )
        self._add_card(self._fail_stop_card)

        self._log_path_card = _PushSettingCard(
            FluentIcon.FOLDER,
            "数据保存路径",
            f"日志写入 {output_base() / 'unit-archive'}，CSV 写入 {output_base() / 'Test_CSV'}（不存在自动创建）",
        )
        self._log_path_card.set_content(str(output_base()))
        self._log_path_card.clicked.connect(self._on_select_log_path)
        self._add_card(self._log_path_card)

        self._auto_scroll_card = _SwitchCard(
            FluentIcon.SCROLL,
            "自动滚动日志",
            "测试运行时日志面板自动跟随最新输出",
        )
        self._auto_scroll_card.switch.setChecked(
            self._system_config.get("auto_scroll_log", True)
        )
        self._add_card(self._auto_scroll_card)

        self._log_retention_card = _ComboCard(
            FluentIcon.HISTORY, "日志保留天数", "超过天数的日志文件自动清理"
        )
        self._log_retention_card.combo.addItems(["30", "60", "90", "180", "365"])
        self._log_retention_card.combo.setCurrentText(
            str(self._system_config.get("log_retention_days", 90))
        )
        self._add_card(self._log_retention_card)

    def _add_card(self, card: QWidget):
        """把卡片加入当前分组。"""
        self._current_layout.addWidget(card)

    def _add_layout(self, layout):
        """把布局加入当前分组。"""
        self._current_layout.addLayout(layout)

    def _refresh_ports(self):
        ports = _list_serial_ports()
        for row in self._rows.values():
            if row._port_combo and row._port_combo.isVisible():
                current = row._port_combo.currentText()
                row._port_combo.clear()
                row._port_combo.addItems(ports)
                idx = row._port_combo.findText(current)
                if idx >= 0:
                    row._port_combo.setCurrentIndex(idx)

    def _on_show_dut_list(self):
        """展示当前可用的 DUT 设备及其 Location path。"""
        self._show_windows_dut_lookup()

    def _show_windows_dut_lookup(self):
        """Windows：输入 VID/PID 查询可复制的 Location path。"""
        from app.models.device import list_dut_devices

        dlg = QDialog(self)
        dlg.setWindowTitle("可用 DUT 设备")
        dlg.resize(760, 400)
        root = QVBoxLayout(dlg)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        form = QHBoxLayout()
        form.setSpacing(8)
        form.addWidget(QLabel("VID"))
        vid_edit = LineEdit()
        vid_edit.setPlaceholderText("如 290B")
        vid_edit.setFixedWidth(100)
        vid_edit.setText(self._system_config.get("dut_vid", ""))
        form.addWidget(vid_edit)
        form.addWidget(QLabel("PID"))
        pid_edit = LineEdit()
        pid_edit.setPlaceholderText("如 092F")
        pid_edit.setFixedWidth(100)
        pid_edit.setText(self._system_config.get("dut_pid", ""))
        form.addWidget(pid_edit)
        query_btn = PrimaryPushButton("查询")
        form.addWidget(query_btn)
        form.addStretch()
        root.addLayout(form)

        hint = QLabel(
            "只列出 Class Ports 中匹配 VID/PID 的串口；复制 Location path 填入通道配置。"
            "VID/PID 修改后需重启生效。"
        )
        hint.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
        root.addWidget(hint)

        result = QPlainTextEdit()
        result.setReadOnly(True)
        result.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        root.addWidget(result, 1)

        paths: list[str] = []

        def do_query():
            nonlocal paths
            vid = vid_edit.text().strip()
            pid = pid_edit.text().strip()
            self._system_config["dut_vid"] = vid
            self._system_config["dut_pid"] = pid
            devs = list_dut_devices(vid=vid, pid=pid)
            groups: dict[str, list[dict]] = {}
            for dev in devs:
                base = (dev.get("location_id") or "").split(":", 1)[0]
                if base:
                    groups.setdefault(base, []).append(dev)
            paths = sorted(groups)
            if not paths:
                result.setPlainText("未找到匹配的 DUT 串口设备")
                return
            lines = ["Location path\t串口（接口）\tVID:PID"]
            for path in paths:
                items = groups[path]
                ports = ", ".join(
                    f"{d['device']}({d.get('interface') or '-'})" for d in items
                )
                vp = f"{items[0].get('vid', '')}:{items[0].get('pid', '')}"
                lines.append(f"{path}\t{ports}\t{vp}")
            result.setPlainText("\n".join(lines))

        query_btn.clicked.connect(do_query)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        copy_btn = PrimaryPushButton("复制全部 Location path")
        copy_btn.clicked.connect(
            lambda: QApplication.clipboard().setText("\n".join(paths))
        )
        btn_row.addWidget(copy_btn)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(dlg.accept)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)

        do_query()
        dlg.exec()

    def _on_select_log_path(self):
        current = self._log_path_card._content_lbl.text()
        folder = QFileDialog.getExistingDirectory(self, "选择数据保存路径", current)
        if folder:
            try:
                os.makedirs(folder, exist_ok=True)
            except Exception as e:
                QMessageBox.warning(self, "路径不可用", f"无法创建目录：{e}")
                return
            self._log_path_card.set_content(folder)
            self._system_config["log_path"] = folder

    # ── 多通道回调 ─────────────────────────────────────────────────

    def _on_multi_channel_toggled(self, checked: bool):
        if checked:
            self._multi_group.set_collapsed(True)
        self._sync_channel_loc_visibility()

    def _on_channel_count_changed(self, text: str):
        self._sync_channel_loc_visibility()

    def _sync_channel_loc_visibility(self):
        """根据 multi_channel_mode 和 channel_count 显示/隐藏通道配置。"""
        multi = self._multi_channel_card.switch.isChecked()
        count = int(self._channel_count_card.combo.currentText()) if multi else 0
        self._multi_group.setVisible(multi)
        self._multi_group.set_channel_count(count)

    # ── 配置加载/保存 ──────────────────────────────────────────────────

    def _load_instrument_config(self):
        cfg = self._mgr.config

        dmm_mode = cfg.get("dmm_mode", "usb")
        self._dmm_row.set_mode(dmm_mode)
        if dmm_mode == "usb":
            self._dmm_row.set_port_value(cfg.get("dmm_port", ""))
        else:
            self._dmm_row.set_port_value(cfg.get("dmm_gpib", "11"))

        ps_mode = cfg.get("ps_mode", "gpib")
        self._ps_row.set_mode(ps_mode)
        if ps_mode == "usb":
            self._ps_row.set_port_value(cfg.get("ps_usb_port", ""))
        else:
            self._ps_row.set_port_value(cfg.get("ps_port", "8"))

        self._relay_row.set_port_value(cfg.get("relay_port", ""))

    # ── 密码解锁 ──────────────────────────────────────────────────────

    def _on_password_changed(self, text: str):
        """输入正确密码后解锁所有编辑控件。"""
        if text == "123":
            self._is_unlocked = True
            self._pwd_edit.setVisible(False)
            self._set_editing_enabled(True)
            self._show_info_bar("已解锁", "设置编辑已启用")

    def _set_editing_enabled(self, enabled: bool):
        """启用/禁用所有可编辑控件。"""
        self._save_btn.setEnabled(enabled)
        # 仪器行
        self._auto_connect_card.switch.setEnabled(enabled)
        for row in self._rows.values():
            if row._port_combo:
                row._port_combo.setEnabled(enabled)
            if row._addr_input:
                row._addr_input.setEnabled(enabled)
            if row._connect_btn:
                row._connect_btn.setEnabled(enabled)
            for rb in row._mode_radios.values():
                rb.setEnabled(enabled)
        # SFC 设置
        self._sfc_url_card.edit.setEnabled(enabled)
        self._sfc_online_card.switch.setEnabled(enabled)
        self._sfc_vip_card.edit.setEnabled(enabled)
        # 串口设置
        self._baud_card.combo.setEnabled(enabled)
        self._location_id_card.edit.setEnabled(enabled)
        if self._interface_card is not None:
            self._interface_card.combo.setEnabled(enabled)
        self._auto_test_card.switch.setEnabled(enabled)
        # 多通道设置
        self._multi_channel_card.switch.setEnabled(enabled)
        self._channel_count_card.combo.setEnabled(enabled)
        for card in self._channel_cards:
            card.loc_edit.setEnabled(enabled)
            card.test_check.setEnabled(enabled)
        # 通用设置
        self._fail_stop_card.switch.setEnabled(enabled)
        # 系统设置
        self._auto_scroll_card.switch.setEnabled(enabled)
        self._log_retention_card.combo.setEnabled(enabled)

    def _show_info_bar(self, title: str, content: str):
        """显示顶部提示条。"""
        try:
            _info = InfoBar(
                icon=InfoBarIcon.SUCCESS,
                title=title,
                content=content,
                orient=Qt.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=2000,
                parent=self,
            )
            _info.show()
        except Exception:
            pass

    def _on_save(self):
        if not self._is_unlocked:
            return

        dmm_mode = self._dmm_row.get_mode()
        dmm_port = self._dmm_row.get_port_value()
        ps_mode = self._ps_row.get_mode()
        ps_port = self._ps_row.get_port_value()
        self._mgr.update_config(
            dmm_mode=dmm_mode,
            dmm_port=dmm_port
            if dmm_mode == "usb"
            else self._mgr.config.get("dmm_port", ""),
            dmm_gpib=dmm_port
            if dmm_mode == "gpib"
            else self._mgr.config.get("dmm_gpib", "11"),
            ps_mode=ps_mode,
            ps_usb_port=ps_port
            if ps_mode == "usb"
            else self._mgr.config.get("ps_usb_port", ""),
            ps_port=ps_port
            if ps_mode == "gpib"
            else self._mgr.config.get("ps_port", "8"),
            relay_port=self._relay_row.get_port_value(),
        )

        self._system_config["sfc_url"] = self._sfc_url_card.edit.text().strip()
        self._system_config["auto_connect_instruments"] = (
            self._auto_connect_card.switch.isChecked()
        )
        self._system_config["sfc_online"] = self._sfc_online_card.switch.isChecked()
        self._system_config["sfc_vip"] = self._sfc_vip_card.edit.text().strip()
        self._system_config["dut_baud_rate"] = int(self._baud_card.combo.currentText())
        self._system_config["dut_location_id"] = self._location_id_card.edit.text().strip()
        if self._interface_card is not None:
            iface = self._interface_card.combo.currentText()
            self._system_config["dut_interface"] = "" if iface == "任意" else iface
        self._system_config["auto_test_mode"] = self._auto_test_card.switch.isChecked()
        self._system_config["multi_channel_mode"] = self._multi_channel_card.switch.isChecked()
        self._system_config["channel_count"] = int(self._channel_count_card.combo.currentText())
        loc_ids = [c.get_location_id() for c in self._channel_cards[:8]]
        enabled_flags = [c.is_test_enabled() for c in self._channel_cards[:8]]
        # 保存到独立 JSON
        save_channel_config(
            {
                "location_ids": loc_ids,
                "channels_enabled": enabled_flags,
            },
        )
        # 同时保留旧键向后兼容
        self._system_config["channel_location_ids"] = loc_ids
        self._system_config["channel_test_enabled"] = enabled_flags
        for key in (
            "channel_dmm_modes", "channel_dmm_ports",
            "channel_ps_modes", "channel_ps_ports",
            "channel_relay_ports", "channel_instruments",
        ):
            self._system_config.pop(key, None)
        self._system_config["fail_stop_test"] = not self._fail_stop_card.switch.isChecked()
        self._system_config["auto_scroll_log"] = (
            self._auto_scroll_card.switch.isChecked()
        )
        self._system_config["log_retention_days"] = int(
            self._log_retention_card.combo.currentText()
        )
        save_config(self._system_config)

        # 只有监控/线程启动时读取的键才需要重启，其余设置立即生效
        restart_items = self._restart_required_changes()
        if restart_items:
            reply = QMessageBox.question(
                self, "重启确认",
                "以下设置需要重启软件后生效：\n· "
                + "\n· ".join(restart_items)
                + "\n\n是否立即重启？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
            )
            self.close()
            if reply == QMessageBox.Yes:
                self.signal_restart.emit()
        else:
            self._show_info_bar("已保存", "设置已生效")
            self.close()

    def _restart_required_changes(self) -> list[str]:
        """返回本次保存中需要重启才能生效的设置项。"""
        changed = [
            label
            for key, label in RESTART_REQUIRED_KEYS.items()
            if self._system_config.get(key) != self._original_config.get(key)
        ]
        new_channel = {
            "location_ids": [c.get_location_id() for c in self._channel_cards[:8]],
            "channels_enabled": [c.is_test_enabled() for c in self._channel_cards[:8]],
        }
        if _channel_cfg_signature(new_channel) != _channel_cfg_signature(
            self._original_channel_cfg or {}
        ):
            changed.append("多通道通道配置（Location path / 是否测试）")
        return changed

    def set_device_status(self, device_name: str, connected: bool, detail: str):
        row = self._rows.get(device_name)
        if row:
            row.set_status(connected, detail)

    def set_channel_status(self, channel_id: str, connected: bool):
        """多通道监控的 DUT 插拔事件 → 更新对应通道卡片状态。"""
        try:
            index = int(channel_id.upper().replace("CH", "")) - 1
        except ValueError:
            return
        if 0 <= index < len(self._channel_cards):
            self._channel_cards[index].set_status(connected)

    def _sync_channel_status(self):
        """用主窗口当前检测到的 Slot 串口刷新通道状态。"""
        parent = self.parent()
        slot_ports = getattr(parent, "_slot_ports", {}) if parent else {}
        for i, card in enumerate(self._channel_cards):
            card.set_status(bool(slot_ports.get(f"CH{i + 1}")))

    def showEvent(self, event):
        super().showEvent(event)
        # 每次打开都重新锁定，必须输密码
        self._is_unlocked = False
        self._pwd_edit.setVisible(True)
        self._pwd_edit.clear()
        self._pwd_edit.setFocus()
        self._set_editing_enabled(False)
        # 从 InstrumentManager 同步当前仪器状态（Dialog 懒创建，之前的信号已丢失）
        self._sync_instrument_status()
        # 用主窗口已检测到的串口刷新各通道状态
        self._sync_channel_status()
        # 多通道开启时，每次打开设置页都折叠多通道设置
        if self._multi_channel_card.switch.isChecked():
            self._multi_group.set_collapsed(True)
        # 快照当前配置，用于保存时对比是否有变更
        self._original_config = dict(self._system_config)
        self._original_channel_cfg = dict(load_channel_config())

    def _sync_instrument_status(self):
        """从 InstrumentManager 拉取当前连接状态更新 UI。"""
        mgr = InstrumentManager.instance()
        for device_id, row in self._rows.items():
            if device_id == "34970A":
                connected = mgr.dmm_connected
            elif device_id == "IT6382":
                connected = mgr.ps_connected
            elif device_id == "Relayboard":
                connected = mgr.relay_connected
            else:
                continue
            detail = "已连接" if connected else "未连接"
            row.set_status(connected, detail)
