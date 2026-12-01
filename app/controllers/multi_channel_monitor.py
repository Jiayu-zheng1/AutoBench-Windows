"""多通道 DUT 串口监控 — Windows 实现。"""

from app.controllers.windows_monitor import WindowsMultiChannelDutMonitor


def create_multi_channel_monitor(
    channel_loc_map: dict[str, str], interface: str = "",
    vid: str = "", pid: str = "",
):
    """创建 Windows 多通道 DUT 监控器。"""
    return WindowsMultiChannelDutMonitor(channel_loc_map, interface, vid, pid)
