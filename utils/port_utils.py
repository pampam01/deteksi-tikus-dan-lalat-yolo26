import serial.tools.list_ports
from typing import List

def get_available_ports() -> List[str]:
    """
    Return a list of available serial COM ports.
    """
    ports = serial.tools.list_ports.comports()
    return [port.device for port in ports]
