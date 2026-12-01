import serial.tools.list_ports
from typing import Dict, List

ARDUINO_HINTS = ("arduino", "ch340", "ch341", "cp210", "ftdi", "usb serial", "usb-serial")
BLUETOOTH_MARKERS = ("bluetooth", "bthenum", "btle", "rfcomm", "bth")


def is_bluetooth_port(port_info) -> bool:
    """Return True if a serial port entry belongs to a virtual Bluetooth COM link."""
    desc = (getattr(port_info, "description", "") or "").lower()
    hwid = (getattr(port_info, "hwid", "") or "").lower()
    mfg = (getattr(port_info, "manufacturer", "") or "").lower()
    combined = f"{desc} {hwid} {mfg}"
    return any(marker in combined for marker in BLUETOOTH_MARKERS)


def list_serial_ports_detailed(include_bluetooth: bool = False) -> List[Dict]:
    """Return available physical/USB serial ports, excluding virtual Bluetooth COM ports by default."""
    result = []
    for port in serial.tools.list_ports.comports():
        if not include_bluetooth and is_bluetooth_port(port):
            continue
        desc = (port.description or "").strip()
        hwid = (port.hwid or "").strip()
        combined = f"{desc} {hwid}".lower()
        result.append({
            "device": port.device,
            "description": desc,
            "hwid": hwid,
            "is_arduino_hint": any(hint in combined for hint in ARDUINO_HINTS),
        })
    result.sort(key=lambda item: (not item["is_arduino_hint"], item["device"]))
    return result


def get_available_ports(include_bluetooth: bool = False) -> List[str]:
    """Return a sorted list of available serial COM port device names."""
    return [item["device"] for item in list_serial_ports_detailed(include_bluetooth=include_bluetooth)]
