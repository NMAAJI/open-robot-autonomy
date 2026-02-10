from __future__ import annotations

import logging
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
import xml.etree.ElementTree as ET


ROBOT_TYPES = {"humanoid", "dog", "rover", "arm"}
MOTOR_TYPES = {"servo", "stepper", "dc", "brushless"}
YES_NO = {"yes", "no"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _prompt(text: str) -> str:
    return input(text).strip()


def _ask_fixed(question: str, valid: Iterable[str]) -> str:
    options = ", ".join(sorted(valid))
    while True:
        answer = _prompt(f"{question} ({options}): ").lower()
        if answer in valid:
            return answer
        print("Invalid answer. Please choose from the listed options.")


def _ask_int(question: str, min_value: int = 0) -> int:
    while True:
        raw = _prompt(f"{question}: ")
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a whole number.")
            continue
        if value < min_value:
            print(f"Value must be >= {min_value}.")
            continue
        return value


def _ask_float(question: str, min_value: float = 0.0) -> float:
    while True:
        raw = _prompt(f"{question}: ")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a numeric value.")
            continue
        if value <= min_value:
            print(f"Value must be > {min_value}.")
            continue
        return value


def _ask_csv(question: str) -> str:
    while True:
        raw = _prompt(f"{question} (comma-separated): ")
        cleaned = ", ".join([item.strip() for item in raw.split(",") if item.strip()])
        if cleaned:
            return cleaned
        print("Please provide at least one item.")


def _ask_urdf_path(repo_root: Path) -> Path:
    robot_desc = repo_root / "robot_description"
    while True:
        raw = _prompt("Path to URDF model (relative to robot_description/): ")
        candidate = (robot_desc / raw).resolve()
        try:
            candidate.relative_to(robot_desc.resolve())
        except ValueError:
            print("URDF must be located within robot_description/.")
            continue
        if not candidate.exists() or candidate.suffix.lower() != ".urdf":
            print("URDF file not found or not a .urdf file.")
            continue
        return candidate


def _parse_urdf(urdf_path: Path) -> dict:
    tree = ET.parse(urdf_path)
    root = tree.getroot()
    if root.tag != "robot":
        raise ValueError("URDF root element must be <robot>.")

    links = {link.attrib.get("name") for link in root.findall("link")}
    links.discard(None)
    joints = []

    for joint in root.findall("joint"):
        name = joint.attrib.get("name")
        jtype = joint.attrib.get("type")
        # ElementTree doesn't support XPath attribute access; use manual lookup.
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

    return {"links": sorted(links), "joints": joints}


def _safe_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _validate_urdf(data: dict) -> None:
    links = set(data["links"])
    if not links:
        raise ValueError("URDF must include at least one link.")

    for joint in data["joints"]:
        if not joint["name"] or not joint["type"]:
            raise ValueError("All joints must have name and type.")
        if joint["parent"] not in links or joint["child"] not in links:
            raise ValueError(f"Joint '{joint['name']}' references unknown links.")

        jtype = joint["type"]
        if jtype in {"revolute", "prismatic"}:
            if joint["limit_lower"] is None or joint["limit_upper"] is None:
                raise ValueError(f"Joint '{joint['name']}' missing limits.")
            if joint["limit_lower"] >= joint["limit_upper"]:
                raise ValueError(f"Joint '{joint['name']}' has invalid limit range.")
            if joint["limit_effort"] is None or joint["limit_velocity"] is None:
                raise ValueError(f"Joint '{joint['name']}' missing effort/velocity.")
            if joint["limit_effort"] <= 0 or joint["limit_velocity"] <= 0:
                raise ValueError(f"Joint '{joint['name']}' has non-positive limits.")
        if jtype == "continuous":
            if joint["limit_velocity"] is None or joint["limit_effort"] is None:
                raise ValueError(f"Continuous joint '{joint['name']}' missing limits.")


def _init_db(db_path: Path, schema_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    schema = schema_path.read_text(encoding="utf-8")
    conn.executescript(schema)
    conn.commit()
    return conn


def _insert_setup(conn: sqlite3.Connection, data: dict, urdf_data: dict) -> None:
    conn.execute(
        """
        INSERT INTO hardware_profile (
            robot_type, motor_count, motor_type, motor_driver,
            battery_voltage, battery_current, sensors_present,
            emergency_stop_available, offline_capable, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["robot_type"],
            data["motor_count"],
            data["motor_type"],
            data["motor_driver"],
            data["battery_voltage"],
            data["battery_current"],
            data["sensors_present"],
            1 if data["emergency_stop_available"] else 0,
            1 if data["offline_capable"] else 0,
            _utc_now(),
        ),
    )

    for link in urdf_data["links"]:
        conn.execute(
            """
            INSERT INTO robot_structure (
                urdf_path, joint_name, joint_type,
                limit_lower, limit_upper, limit_effort, limit_velocity,
                parent_link, child_link, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(data["urdf_path"]),
                link,
                "link",
                None,
                None,
                None,
                None,
                link,
                link,
                _utc_now(),
            ),
        )

    for joint in urdf_data["joints"]:
        conn.execute(
            """
            INSERT INTO robot_structure (
                urdf_path, joint_name, joint_type,
                limit_lower, limit_upper, limit_effort, limit_velocity,
                parent_link, child_link, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(data["urdf_path"]),
                joint["name"],
                joint["type"],
                joint["limit_lower"],
                joint["limit_upper"],
                joint["limit_effort"],
                joint["limit_velocity"],
                joint["parent"],
                joint["child"],
                _utc_now(),
            ),
        )

    conn.execute(
        "INSERT INTO system_logs (level, message, component, created_at) VALUES (?, ?, ?, ?)",
        ("INFO", "Setup completed successfully", "setup", _utc_now()),
    )
    conn.commit()


def _validate_safety_constraints(data: dict) -> None:
    # Hard fail on unsafe configuration.
    if not data["emergency_stop_available"]:
        raise ValueError("Emergency stop is required for safe operation.")
    if data["motor_count"] <= 0:
        raise ValueError("Motor count must be greater than zero.")
    if not data["motor_driver"]:
        raise ValueError("Motor driver must be specified.")
    if data["battery_voltage"] > 60.0:
        raise ValueError("Battery voltage exceeds safe onboarding limit (60V).")
    if data["battery_current"] > 200.0:
        raise ValueError("Battery current exceeds safe onboarding limit (200A).")


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    logger = logging.getLogger("open-robot-autonomy-setup")

    print("Open Robot Autonomy Setup")
    print("Purpose: configure safe, offline-first robotics metadata.")
    print("Mode: fixed questions only.\n")

    repo_root = Path(__file__).resolve().parent
    db_path = repo_root / "database" / "local.db"
    schema_path = repo_root / "database" / "local_schema.sql"

    logger.info("Collecting hardware profile.")
    robot_type = _ask_fixed("Robot type", ROBOT_TYPES)
    motor_count = _ask_int("Number of motors", min_value=1)
    motor_type = _ask_fixed("Motor type", MOTOR_TYPES)
    motor_driver = _prompt("Motor driver (model/name): ")
    battery_voltage = _ask_float("Battery voltage (V)", min_value=0.1)
    battery_current = _ask_float("Battery current (A)", min_value=0.1)
    sensors_present = _ask_csv("Sensors present")
    emergency_stop_available = _ask_fixed("Emergency stop available", YES_NO) == "yes"
    offline_capable = _ask_fixed("Offline capability required", YES_NO) == "yes"
    urdf_path = _ask_urdf_path(repo_root)

    data = {
        "robot_type": robot_type,
        "motor_count": motor_count,
        "motor_type": motor_type,
        "motor_driver": motor_driver,
        "battery_voltage": battery_voltage,
        "battery_current": battery_current,
        "sensors_present": sensors_present,
        "emergency_stop_available": emergency_stop_available,
        "offline_capable": offline_capable,
        "urdf_path": urdf_path,
    }

    try:
        _validate_safety_constraints(data)
    except ValueError as exc:
        logger.error("Unsafe configuration detected: %s", exc)
        print(f"Unsafe configuration: {exc}")
        return 2

    try:
        logger.info("Parsing URDF: %s", urdf_path)
        urdf_data = _parse_urdf(urdf_path)
        _validate_urdf(urdf_data)
    except (ValueError, ET.ParseError) as exc:
        logger.error("URDF validation failed: %s", exc)
        print(f"URDF validation failed: {exc}")
        return 3

    logger.info("Writing configuration to local database.")
    conn = _init_db(db_path, schema_path)
    _insert_setup(conn, data, urdf_data)
    conn.close()

    logger.info("Setup complete.")
    print("Setup complete. Configuration saved to local database.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
