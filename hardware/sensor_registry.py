from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class SensorSpec:
    name: str
    protocol: str
    voltage: float
    pins: Dict[str, str]


class SensorRegistry:
    """
    Deterministic sensor registry with wiring plans and safety checks.
    Advisory only; no hardware access.
    """

    def __init__(self) -> None:
        self._sensors: Dict[str, SensorSpec] = {
            "imu": SensorSpec("imu", "i2c", 3.3, {"sda": "GPIO2", "scl": "GPIO3"}),
            "lidar": SensorSpec("lidar", "uart", 5.0, {"tx": "GPIO14", "rx": "GPIO15"}),
            "camera": SensorSpec("camera", "csi", 3.3, {"csi": "CAM0"}),
            "ultrasonic": SensorSpec("ultrasonic", "gpio", 5.0, {"trig": "GPIO23", "echo": "GPIO24"}),
        }

    def wiring_plan(self, sensor_name: str, board_name: str) -> Dict[str, object]:
        spec = self._sensors.get(sensor_name)
        if spec is None:
            return {"status": "unknown_sensor", "sensor": sensor_name}
        return {
            "status": "ok",
            "sensor": spec.name,
            "protocol": spec.protocol,
            "voltage": spec.voltage,
            "pins": spec.pins,
            "board": board_name,
            "safety_validated": self._validate_voltage(spec.voltage, board_name),
        }

    def auto_ros2_node(self, sensor_name: str) -> Dict[str, object]:
        spec = self._sensors.get(sensor_name)
        if spec is None:
            return {"status": "unknown_sensor"}
        return {
            "status": "advisory_only",
            "sensor": spec.name,
            "suggested_node": f"{spec.name}_driver_node",
            "protocol": spec.protocol,
        }

    def _validate_voltage(self, voltage: float, board_name: str) -> bool:
        if board_name == "Raspberry Pi":
            return voltage <= 5.0
        if board_name == "NVIDIA Jetson":
            return voltage <= 5.0
        if board_name == "x86_64":
            return voltage <= 12.0
        return False
