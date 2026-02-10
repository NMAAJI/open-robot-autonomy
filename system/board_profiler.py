from __future__ import annotations

import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Dict


@dataclass(frozen=True)
class BoardProfile:
    board_class: str
    board_name: str
    capabilities: Dict[str, object]


class BoardProfiler:
    """
    Deterministic, read-only board detection.
    No hardware access beyond reading local system files.
    """

    def detect(self) -> BoardProfile:
        model = _read_first_existing(
            [
                Path("/proc/device-tree/model"),
                Path("/sys/firmware/devicetree/base/model"),
            ]
        )
        cpuinfo = _read_first_existing([Path("/proc/cpuinfo")])
        board_name = _classify_board_name(model, cpuinfo)
        capabilities = _capabilities_for(board_name)
        board_class = _classify_board_class(board_name, capabilities)
        return BoardProfile(board_class=board_class, board_name=board_name, capabilities=capabilities)


def _read_first_existing(paths: list[Path]) -> str:
    for p in paths:
        if p.exists():
            try:
                return p.read_text(encoding="utf-8").strip()
            except OSError:
                continue
    return ""


def _classify_board_name(model: str, cpuinfo: str) -> str:
    text = f"{model}\n{cpuinfo}".lower()
    if "raspberry pi" in text:
        return "Raspberry Pi"
    if "jetson" in text:
        return "NVIDIA Jetson"
    if platform.machine().lower() in {"x86_64", "amd64"}:
        return "x86_64"
    return "Unknown"


def _capabilities_for(board_name: str) -> Dict[str, object]:
    if board_name == "Raspberry Pi":
        return {
            "cpu": "arm",
            "ram_gb": 4,
            "gpu": "basic",
            "npu": False,
            "power_profile": "low",
        }
    if board_name == "NVIDIA Jetson":
        return {
            "cpu": "arm",
            "ram_gb": 8,
            "gpu": "cuda",
            "npu": True,
            "power_profile": "medium",
        }
    if board_name == "x86_64":
        return {
            "cpu": "x86_64",
            "ram_gb": 16,
            "gpu": "optional",
            "npu": False,
            "power_profile": "high",
        }
    return {
        "cpu": "unknown",
        "ram_gb": 0,
        "gpu": "unknown",
        "npu": False,
        "power_profile": "unknown",
    }


def _classify_board_class(board_name: str, capabilities: Dict[str, object]) -> str:
    if board_name in {"Raspberry Pi", "NVIDIA Jetson"}:
        return "EDGE"
    if board_name == "x86_64":
        return "SERVER"
    return "UNKNOWN"
