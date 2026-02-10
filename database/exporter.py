from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


EXPORT_FORMAT_VERSION = "1.0"


@dataclass(frozen=True)
class ExportResult:
    output_dir: Path
    urdf_path: Path
    hardware_profile: Dict[str, Any]
    coordinator_report: Dict[str, Any]


def export_synced_data(db_path: Path, output_dir: Path) -> ExportResult:
    """
    Deterministic export for cloud simulation.
    Outputs:
      - manifest.json
      - robot.urdf
      - hardware_profile.json
      - coordinator_reports.json
    """
    conn = sqlite3.connect(db_path)
    try:
        hardware_profile = _load_latest_hardware_profile(conn)
        report = _load_latest_coordinator_report(conn)
        urdf_path = _load_latest_urdf_path(conn)
    finally:
        conn.close()

    if not hardware_profile:
        raise ValueError("No hardware_profile found for export.")
    if not report:
        raise ValueError("No coordinator_reports found for export.")
    if urdf_path is None or not urdf_path.exists():
        raise ValueError("URDF path not found or file missing.")

    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "format_version": EXPORT_FORMAT_VERSION,
        "exported_at": _utc_now(),
        "files": [
            "robot.urdf",
            "hardware_profile.json",
            "coordinator_reports.json",
            "manifest.json",
        ],
    }

    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    shutil.copyfile(urdf_path, output_dir / "robot.urdf")
    (output_dir / "hardware_profile.json").write_text(
        json.dumps(hardware_profile, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    (output_dir / "coordinator_reports.json").write_text(
        json.dumps(report, sort_keys=True, indent=2),
        encoding="utf-8",
    )

    return ExportResult(
        output_dir=output_dir,
        urdf_path=urdf_path,
        hardware_profile=hardware_profile,
        coordinator_report=report,
    )


def _load_latest_hardware_profile(conn: sqlite3.Connection) -> Dict[str, Any]:
    row = conn.execute(
        """
        SELECT robot_type, motor_count, motor_type, motor_driver,
               battery_voltage, battery_current, sensors_present,
               emergency_stop_available, offline_capable, created_at
        FROM hardware_profile
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return {}
    return {
        "robot_type": row[0],
        "motor_count": row[1],
        "motor_type": row[2],
        "motor_driver": row[3],
        "battery_voltage": row[4],
        "battery_current": row[5],
        "sensors_present": row[6],
        "emergency_stop_available": bool(row[7]),
        "offline_capable": bool(row[8]),
        "created_at": row[9],
    }


def _load_latest_coordinator_report(conn: sqlite3.Connection) -> Dict[str, Any]:
    row = conn.execute(
        """
        SELECT report_json
        FROM coordinator_reports
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return {}
    return json.loads(row[0])


def _load_latest_urdf_path(conn: sqlite3.Connection) -> Optional[Path]:
    row = conn.execute(
        """
        SELECT urdf_path
        FROM robot_structure
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return None
    return Path(row[0])


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export synced data for cloud simulation.")
    parser.add_argument("--db-path", required=True, help="Path to local SQLite database.")
    parser.add_argument("--output-dir", required=True, help="Destination export directory.")
    return parser


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    db_path = Path(args.db_path)
    output_dir = Path(args.output_dir)

    try:
        result = export_synced_data(db_path, output_dir)
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(f"Export failed: {exc}")
        return 2

    print("Export successful.")
    print(f"Output directory: {result.output_dir}")
    print(f"URDF source: {result.urdf_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
