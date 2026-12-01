"""DUT serial communication module."""

import re as _re
import time

import serial
from serial.tools import list_ports

from app.utils.logger import get_logger

logger = get_logger("DUT")

READ_TIMEOUT = 3.0


class DutDisconnected(Exception):
    """DUT 串口句柄失效（拔出、驱动重置或端口被关闭）。"""


def list_dut_devices(vid: str = "", pid: str = "") -> list[dict]:
    """列出所有可用的 DUT 串口设备及其 Location path，可按 VID/PID 过滤。"""
    return _list_windows_dut_devices(vid, pid)


def _list_windows_dut_devices(vid: str = "", pid: str = "") -> list[dict]:
    """Windows：用 pyserial 列出 USB 串口及 Location path。"""
    target_vid = vid.upper().replace("0X", "").strip()
    target_pid = pid.upper().replace("0X", "").strip()

    def _interface(location: str) -> str:
        text = location or ""
        match = _re.search(r"USBMI\((\d+)\)", text, _re.IGNORECASE)
        if match:
            return f"MI_{int(match.group(1)):02d}"
        if ":" in text:
            match = _re.search(r"\.(\d+)\s*$", text.split(":", 1)[1])
            if match:
                return f"MI_{int(match.group(1)):02d}"
        return ""

    result = []
    for port in list_ports.comports():
        if getattr(port, "vid", None) is None:
            continue
        port_vid = f"{port.vid:04X}"
        port_pid = f"{port.pid:04X}" if port.pid is not None else ""
        if target_vid and port_vid.upper() != target_vid:
            continue
        if target_pid and port_pid.upper() != target_pid:
            continue
        location = port.location or ""
        result.append({
            "device": port.device,
            "suffix": port.serial_number or "",
            "location_id": location,
            "interface": _interface(location),
            "vid": port_vid,
            "pid": port_pid,
        })
    result.sort(key=lambda d: (d["location_id"], d["device"]))
    return result


def get_ports():
    """列出 USB 串口，按端口名排序。"""
    ports = [p for p in list_ports.comports() if getattr(p, "vid", None) is not None]
    ports.sort(key=lambda p: p.device)
    if ports:
        logger.info(f"get_ports:{ports[0].device}")
    return ports


def find_port_by_location(location_id: str):
    """按 Location path 查找 DUT 串口；留空时取第一个 USB 串口。"""
    devices = _list_windows_dut_devices()
    target = (location_id or "").strip().lower()
    if target:
        for dev in devices:
            if (dev.get("location_id") or "").strip().lower() == target:
                logger.info(f"DUT Location path 匹配: {dev['device']} ({target})")
                return dev["device"]
        return None
    return devices[0]["device"] if devices else None


class Device:
    """Serial device under test."""

    def __init__(self):
        self.ser: serial.Serial = None

    def open_get_port(self, port, baudrate=921600):
        self.ser = serial.Serial(port=port, baudrate=baudrate, timeout=0.1)
        time.sleep(0.01)
        self.ser.write(b"\n")

    def _handle_serial_error(self, exc):
        logger.warning(f"DUT 串口句柄失效: {exc}")
        try:
            self.close_port()
        except Exception:
            pass
        self.ser = None
        raise DutDisconnected(str(exc)) from exc

    def read_cmd(self):
        buffr = b""
        deadline = time.time() + READ_TIMEOUT
        try:
            while time.time() < deadline:
                data = self.ser.read_all()
                if data:
                    buffr += data
                    if data.endswith(b"[3G"):
                        logger.info(f"read_data:{buffr.decode(errors='replace')}")
                        break
                else:
                    time.sleep(0.01)
        except (serial.SerialException, OSError) as exc:
            self._handle_serial_error(exc)
        return buffr.decode(errors="replace")

    def clear_data(self):
        deadline = time.time() + 0.5
        try:
            while time.time() < deadline:
                data = self.ser.read_all()
                logger.debug(f"clear {data}")
                if not data:
                    break
                time.sleep(0.005)
        except (serial.SerialException, OSError) as exc:
            self._handle_serial_error(exc)

    def send_cmd(self, cmd):
        try:
            self.clear_data()
            self.ser.write((cmd + "\n").encode())
            logger.debug(f"send_cmd:{cmd}")
        except (serial.SerialException, OSError) as exc:
            self._handle_serial_error(exc)

    def close_port(self):
        if self.ser and self.ser.is_open:
            self.ser.close()

    def read_Write(self, cmd):
        self.send_cmd(cmd)
        time.sleep(0.01)
        return self.read_cmd()

    def send_hex_cmd(self, hex_str: str, delay: float = 0.05) -> tuple[str, str]:
        """发送 Hex 指令，返回 (原始hex值, ASCII解码结果)。"""
        rx = b""
        try:
            self.ser.reset_input_buffer()
            raw = hex_str.strip().replace(" ", "")
            data = bytes.fromhex(raw)
            self.ser.write(data)
            time.sleep(delay)
            rx = self.ser.read_all()
        except (serial.SerialException, OSError) as exc:
            self._handle_serial_error(exc)
        logger.info(f"send_hex_cmd sent: {hex_str}, received raw: {rx.hex()}")
        if not rx:
            return "", ""
        # 原始 hex 值
        raw_hex = rx.hex()
        # ASCII 解码结果
        ascii_str = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in rx)
        return raw_hex, ascii_str
