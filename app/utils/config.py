"""统一系统配置 — 单一入口读写 %APPDATA%\\AutoBench\\system_config.json。

旧版双平台配置（platform_mode + profiles）在读取时自动展平为单套 Windows 配置。
"""

import json
import os
import shutil

from app.utils.constants import CHANNEL_CONFIG_PATH, CONFIG_DIR

SYSTEM_CONFIG_PATH = os.path.join(CONFIG_DIR, "system_config.json")
LEGACY_CONFIG_DIR = os.path.expanduser("~/Documents/AutoBench")
_legacy_migrated = False


def _migrate_legacy_config():
    """首次加载时创建配置目录，并把旧 Documents 配置复制到 AppData。"""
    global _legacy_migrated
    if _legacy_migrated:
        return
    _legacy_migrated = True
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
    except OSError:
        pass
    if os.path.abspath(LEGACY_CONFIG_DIR) == os.path.abspath(CONFIG_DIR):
        return
    if not os.path.isdir(LEGACY_CONFIG_DIR):
        return
    try:
        for name in ("system_config.json", "instrument_config.json", "channel_config.json"):
            src = os.path.join(LEGACY_CONFIG_DIR, name)
            dst = os.path.join(CONFIG_DIR, name)
            if os.path.exists(src) and not os.path.exists(dst):
                shutil.copy2(src, dst)
    except Exception:
        pass


DEFAULTS = {
    "log_retention_days": 90,
    "log_path": "~/Documents/AutoBench",  # 数据根目录：日志/CSV 子目录在此之下
    "dut_baud_rate": 921600,
    "dut_location_id": "",
    "dut_interface": "",  # Windows 复合设备接口，如 MI_02；空=任意
    "dut_vid": "",        # Windows DUT VID 过滤，如 290B
    "dut_pid": "",        # Windows DUT PID 过滤，如 092F
    "auto_test_mode": False,
    "auto_connect_instruments": True,   # 启动时自动检测连接仪器
    "fail_stop_test": True,
    "auto_scroll_log": True,
    "sfc_url": "",
    "sfc_online": False,
    "sfc_vip": "",
    # 多通道测试
    "multi_channel_mode": False,        # 是否启用多通道模式
    "channel_count": 4,                 # 通道数量 (1-8)
    "channel_location_ids": ["", "", "", ""],  # 每个通道的 DUT location path
}

# 这些键由启动时创建的监控/线程读取，修改后必须重启进程才能生效；
# 其余设置保存后立即应用（见 SettingsDialog._on_save 与 MainWindow.restart_application）。
RESTART_REQUIRED_KEYS = {
    "auto_connect_instruments": "自动连接仪器",
    "dut_interface": "DUT 串口接口",
    "dut_vid": "DUT VID",
    "dut_pid": "DUT PID",
    "channel_count": "通道数量",
}


def _read_json(path: str) -> dict:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def _write_json(path: str, data: dict):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def _flatten(data: dict) -> dict:
    """把旧版双平台 profiles 配置展平为单套配置。"""
    profiles = data.get("profiles")
    if isinstance(profiles, dict):
        for key in ("windows", data.get("platform_mode"), "macos"):
            profile = profiles.get(key)
            if isinstance(profile, dict) and profile:
                return dict(profile)
        return {}
    return {
        key: value
        for key, value in data.items()
        if key not in ("profiles", "platform_mode")
    }


def load_config() -> dict:
    """加载系统配置，合并默认值。"""
    _migrate_legacy_config()
    cfg = dict(DEFAULTS)
    cfg.update(_flatten(_read_json(SYSTEM_CONFIG_PATH)))
    return cfg


def save_config(cfg: dict):
    """保存系统配置。"""
    _migrate_legacy_config()
    _write_json(SYSTEM_CONFIG_PATH, dict(cfg))


def load_channel_config() -> dict:
    """加载多通道配置。"""
    _migrate_legacy_config()
    return _flatten(_read_json(CHANNEL_CONFIG_PATH))


def save_channel_config(data: dict):
    """保存多通道配置。"""
    _migrate_legacy_config()
    _write_json(CHANNEL_CONFIG_PATH, dict(data))
