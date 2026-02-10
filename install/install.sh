#!/usr/bin/env bash
set -euo pipefail

MODE="apply"
if [[ "${1:-}" == "--plan" ]]; then
  MODE="plan"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "python3 is required for board detection and config generation."
  exit 1
fi

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "This installer currently supports Linux only."
  exit 1
fi

log() {
  echo "[zero-touch] $1"
}

ensure_dir() {
  mkdir -p "$1"
}

apt_install_if_missing() {
  local pkg="$1"
  if dpkg -s "$pkg" >/dev/null 2>&1; then
    return 0
  fi
  if [[ "$MODE" == "plan" ]]; then
    log "Plan: install package $pkg"
    return 0
  fi
  if command -v sudo >/dev/null 2>&1; then
    sudo apt-get -y install "$pkg"
  else
    apt-get -y install "$pkg"
  fi
}

detect_ros_distro() {
  local version_id
  version_id="$(. /etc/os-release && echo "$VERSION_ID")"
  case "$version_id" in
    "24.04") echo "jazzy" ;;
    "22.04") echo "humble" ;;
    "20.04") echo "foxy" ;;
    *) echo "humble" ;;
  esac
}

log "Detecting board profile."
BOARD_JSON="$("$PYTHON_BIN" - <<'PY'
from system.board_profiler import BoardProfiler
import json
import os
profile = BoardProfiler().detect()
print(json.dumps({
    "board_class": profile.board_class,
    "board_name": profile.board_name,
    "capabilities": profile.capabilities,
}))
PY
)"
log "Board profile: $BOARD_JSON"

if command -v apt-get >/dev/null 2>&1; then
  if [[ "$MODE" == "apply" ]]; then
    if command -v sudo >/dev/null 2>&1; then
      sudo apt-get update -y
    else
      apt-get update -y
    fi
  else
    log "Plan: apt-get update -y"
  fi

  apt_install_if_missing "python3"
  apt_install_if_missing "python3-venv"
  apt_install_if_missing "python3-pip"
  apt_install_if_missing "sqlite3"
  apt_install_if_missing "curl"
  apt_install_if_missing "git"
else
  log "Package manager not supported. Skipping dependency install."
fi

ROS_DISTRO="$(detect_ros_distro)"
if [[ -d "/opt/ros/$ROS_DISTRO" ]]; then
  log "ROS 2 $ROS_DISTRO already installed."
else
  if command -v apt-get >/dev/null 2>&1; then
    if [[ "$MODE" == "plan" ]]; then
      log "Plan: install ROS 2 $ROS_DISTRO (ros-$ROS_DISTRO-ros-base)"
    else
      if command -v sudo >/dev/null 2>&1; then
        sudo apt-get -y install "ros-$ROS_DISTRO-ros-base"
      else
        apt-get -y install "ros-$ROS_DISTRO-ros-base"
      fi
    fi
  else
    log "ROS 2 not installed; manual setup required for non-apt systems."
  fi
fi

ensure_dir "$REPO_ROOT/system"
ensure_dir "$REPO_ROOT/ui/operator_dashboard"
export REPO_ROOT

log "Writing zero-touch runtime profile."
"$PYTHON_BIN" - <<'PY'
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from hardware.hal import HAL
from ai.placement_engine import PlacementEngine
from system.board_profiler import BoardProfiler

repo_root = Path(os.environ["REPO_ROOT"]).resolve()
runtime_path = repo_root / "system" / "runtime_profile.json"

profile = BoardProfiler().detect()
hal = HAL()
dashboard_plan = hal.dashboard_plan()

placement_engine = PlacementEngine()
power_profile = str(profile.capabilities.get("power_profile", "unknown"))
power_budget = {"low": 5.0, "medium": 10.0, "high": 25.0}.get(power_profile, 10.0)
placement = placement_engine.decide(
    profile.capabilities,
    latency_ms=75,
    error_rate=0.02,
    power_budget_w=power_budget,
)

payload = {
    "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "managed_by": "zero_touch_installer",
    "board_profile": {
        "board_class": profile.board_class,
        "board_name": profile.board_name,
        "capabilities": profile.capabilities,
    },
    "dashboard_plan": {"mode": dashboard_plan.mode, "rationale": dashboard_plan.rationale},
    "ai_placement": {
        "mode": placement.mode,
        "rationale": placement.rationale,
        "constraints": placement.constraints,
    },
}

if runtime_path.exists():
    try:
        existing = json.loads(runtime_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        existing = {}
    if existing.get("managed_by") != "zero_touch_installer":
        raise SystemExit(0)

runtime_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
PY

log "Configuring operator dashboard mode."
"$PYTHON_BIN" - <<'PY'
from __future__ import annotations

import json
from pathlib import Path

from hardware.hal import HAL

repo_root = Path(os.environ["REPO_ROOT"]).resolve()
config_path = repo_root / "ui" / "operator_dashboard" / "config.json"

plan = HAL().dashboard_plan()
config = {
    "enabled": plan.mode == "local",
    "host": "0.0.0.0",
    "port": 8095,
    "db_path": "database/local.db",
    "control_plane_url": "http://127.0.0.1:8081",
    "use_control_plane": True,
}

if config_path.exists():
    try:
        existing = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        existing = {}
    if existing.get("managed_by") and existing.get("managed_by") != "zero_touch_installer":
        raise SystemExit(0)
    existing.update(config)
    existing["managed_by"] = "zero_touch_installer"
    config = existing
else:
    config["managed_by"] = "zero_touch_installer"

config_path.parent.mkdir(parents=True, exist_ok=True)
config_path.write_text(json.dumps(config, indent=2, sort_keys=True), encoding="utf-8")
PY

if [[ "$MODE" == "plan" ]]; then
  log "Plan complete. No changes were applied."
else
  log "Install complete. Safe to re-run."
fi
