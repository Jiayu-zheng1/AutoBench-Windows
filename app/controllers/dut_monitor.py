"""DUT 串口监控 — Windows 实现（轮询 pyserial，按 Hub 下游端口映射）。"""

from app.controllers.windows_monitor import WindowsDutMonitor


def create_dut_monitor(location_id: str = "", interface: str = "",
                       vid: str = "", pid: str = ""):
    """创建 Windows DUT 监控器。"""
    return WindowsDutMonitor(location_id, interface, vid, pid)
