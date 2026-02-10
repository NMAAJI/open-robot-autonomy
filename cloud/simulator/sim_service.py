from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
import xml.etree.ElementTree as ET

from cloud.simulator.cloud_db import init_db, store_result


@dataclass(frozen=True)
class SyncedInputs:
    urdf_path: Path
    hardware_profile: Dict[str, Any]
    coordinator_reports: Dict[str, Any]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_synced_inputs(sync_dir: Path) -> SyncedInputs:
    """
    Load synced data from the cloud ingest folder.
    Expected files:
      - robot.urdf
      - hardware_profile.json
      - coordinator_reports.json
    """
    urdf_path = sync_dir / "robot.urdf"
    hw_path = sync_dir / "hardware_profile.json"
    reports_path = sync_dir / "coordinator_reports.json"

    if not urdf_path.exists():
        raise FileNotFoundError(f"Missing URDF: {urdf_path}")
    if not hw_path.exists():
        raise FileNotFoundError(f"Missing hardware profile: {hw_path}")
    if not reports_path.exists():
        raise FileNotFoundError(f"Missing coordinator reports: {reports_path}")

    return SyncedInputs(
        urdf_path=urdf_path,
        hardware_profile=_load_json(hw_path),
        coordinator_reports=_load_json(reports_path),
    )


def _parse_urdf(urdf_path: Path) -> Dict[str, Any]:
    tree = ET.parse(urdf_path)
    root = tree.getroot()
    if root.tag != "robot":
        raise ValueError("URDF root element must be <robot>.")

    links = [link.attrib.get("name") for link in root.findall("link") if link.attrib.get("name")]
    joints = []
    missing_limits = 0

    for joint in root.findall("joint"):
        name = joint.attrib.get("name")
        jtype = joint.attrib.get("type")
        parent_el = joint.find("parent")
        child_el = joint.find("child")
        parent = parent_el.attrib.get("link") if parent_el is not None else None
        child = child_el.attrib.get("link") if child_el is not None else None
        limit_el = joint.find("limit")
        limit_lower = limit_upper = limit_effort = limit_velocity = None
        if limit_el is not None:
            limit_lower = _safe_float(limit_el.attrib.get("lower"))
            limit_upper = _safe_float(limit_el.attrib.get("upper"))
            limit_effort = _safe_float(limit_el.attrib.get("effort"))
            limit_velocity = _safe_float(limit_el.attrib.get("velocity"))
        if jtype in {"revolute", "prismatic"} and (
            limit_lower is None
            or limit_upper is None
            or limit_effort is None
            or limit_velocity is None
        ):
            missing_limits += 1
        joints.append(
            {
                "name": name,
                "type": jtype,
                "parent": parent,
                "child": child,
                "limit_lower": limit_lower,
                "limit_upper": limit_upper,
                "limit_effort": limit_effort,
                "limit_velocity": limit_velocity,
            }
        )

    return {
        "link_count": len(links),
        "joint_count": len(joints),
        "missing_limit_joints": missing_limits,
    }


def _safe_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def analyze(inputs: SyncedInputs) -> Dict[str, Any]:
    """
    Deterministic, non-real-time analysis for advisory results only.
    No control signals or commands are produced.
    """
    urdf_stats = _parse_urdf(inputs.urdf_path)
    hw = inputs.hardware_profile

    risk_score = 0
    constraints: List[str] = []
    stability_notes: List[str] = []

    motor_count = int(hw.get("motor_count", 0) or 0)
    battery_voltage = float(hw.get("battery_voltage", 0.0) or 0.0)
    battery_current = float(hw.get("battery_current", 0.0) or 0.0)

    if motor_count > 16:
        risk_score += 2
        constraints.append("high_motor_count_startup_stagger")
    if battery_voltage > 36.0:
        risk_score += 2
        constraints.append("initial_voltage_limit_recommended")
    if battery_current > 100.0:
        risk_score += 1
        constraints.append("current_limit_recommended")
    if urdf_stats["missing_limit_joints"] > 0:
        risk_score += 3
        constraints.append("missing_joint_limits")

    if urdf_stats["joint_count"] > 24:
        stability_notes.append("complex_kinematics_review")
    if urdf_stats["link_count"] == 0:
        stability_notes.append("no_links_detected")

    risk_level = "low"
    if risk_score >= 5:
        risk_level = "high"
    elif risk_score >= 3:
        risk_level = "medium"

    return {
        "generated_at": _utc_now(),
        "risk_level": risk_level,
        "risk_score": risk_score,
        "constraints": constraints,
        "stability_notes": stability_notes,
        "urdf_stats": urdf_stats,
        "advisory_only": True,
    }


def run_once(sync_dir: Path, db_path: Path, schema_path: Path) -> Dict[str, Any]:
    inputs = load_synced_inputs(sync_dir)
    analysis = analyze(inputs)
    conn = init_db(db_path, schema_path)
    try:
        store_result(
            conn,
            str(inputs.urdf_path),
            json.dumps(inputs.hardware_profile, sort_keys=True),
            json.dumps(inputs.coordinator_reports, sort_keys=True),
            json.dumps(analysis, sort_keys=True),
        )
    finally:
        conn.close()
    return analysis


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    logger = logging.getLogger("open-robot-autonomy.simulator")

    repo_root = Path(__file__).resolve().parents[2]
    sync_dir = repo_root / "cloud" / "simulator" / "synced_data"
    db_path = repo_root / "cloud" / "simulator" / "cloud.db"
    schema_path = repo_root / "cloud" / "simulator" / "schema.sql"

    try:
        analysis = run_once(sync_dir, db_path, schema_path)
    except (FileNotFoundError, ValueError, ET.ParseError) as exc:
        logger.error("Simulation failed: %s", exc)
        return 2

    logger.info("Simulation complete (advisory only).")
    logger.info("Risk level: %s | Score: %s", analysis["risk_level"], analysis["risk_score"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
