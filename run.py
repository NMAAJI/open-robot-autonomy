from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

from core.safety.safety_manager import SafetyManager
from core.hardware.hardware_manager import HardwareManager
from core.coordinator.coordinator import Coordinator
from core.release.release_manager import ReleaseManager
from core.control_plane.control_plane_api import ControlPlaneAPI
from robotics.ros2_bridge.ros2_bridge import Ros2Bridge
from fleet.fleet_sync.fleet_sync import FleetSync
from ai_modules.hardware_ai.hardware_ai import HardwareAI
from ai_modules.log_ai.log_ai import LogAI
from ai_modules.navigation_ai.navigation_ai import NavigationAI
from ai_modules.learning_ai.learning_ai import LearningAI
from ai_modules.policy_ai.policy_ai import PolicyAI
from ai_modules.distillation_ai.distillation_ai import DistillationAI
from ai_modules.federation_ai.federation_ai import FederationAI
from ai_modules.security_ai.security_ai import SecurityAI
from core.audit.human_gate import HumanGate
from core.safety.safety_snapshot import SafetySnapshot
from ai_modules.regression_ai.regression_ai import RegressionAI
from database.memory_compactor import MemoryCompactor
from ai_modules.governance_ai.governance_ai import GovernanceAI
from ai_modules.introspection_ai.introspection_ai import IntrospectionAI
from ai_modules.health_ai.health_ai import HealthAI
from ai_modules.acknowledgement_ai.acknowledgement_ai import AcknowledgementAI
from ai_modules.documentation_ai.documentation_ai import DocumentationAI
from ai_modules.perception_ai.perception_ai import PerceptionAI


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _init_db(db_path: Path, schema_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    schema = schema_path.read_text(encoding="utf-8")
    conn.executescript(schema)
    conn.commit()
    return conn


def _log_db(conn: sqlite3.Connection, level: str, message: str, component: str) -> None:
    conn.execute(
        "INSERT INTO system_logs (level, message, component, created_at) VALUES (?, ?, ?, ?)",
        (level, message, component, _utc_now()),
    )
    conn.commit()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    logger = logging.getLogger("open-robot-autonomy")

    logger.info("Bootstrapping system (Phase 1).")

    repo_root = Path(__file__).resolve().parent
    db_path = repo_root / "database" / "local.db"
    schema_path = repo_root / "database" / "local_schema.sql"
    conn = _init_db(db_path, schema_path)
    logger.info("Local Database initialized.")
    _log_db(conn, "INFO", "Local Database initialized", "database")

    release_manager = ReleaseManager(db_path)
    try:
        release_manager.start()
    except Exception as exc:
        logger.error("Release Manager initialization failed: %s", exc)
        return 2

    control_plane = ControlPlaneAPI(db_path, release_manager=release_manager)
    try:
        control_plane.start()
    except Exception as exc:
        logger.error("Control Plane initialization failed: %s", exc)
        return 2

    ros2_bridge = Ros2Bridge(db_path)
    try:
        ros2_bridge.start()
    except Exception as exc:
        logger.error("ROS 2 bridge initialization failed: %s", exc)
        return 2

    fleet_sync = FleetSync(db_path)
    try:
        fleet_sync.start()
    except Exception as exc:
        logger.error("Fleet Sync initialization failed: %s", exc)
        return 2

    safety = SafetyManager()
    safety.start()
    logger.info("Safety Manager started.")

    hardware = HardwareManager()
    hardware.start()
    logger.info("Hardware Manager started in SAFE IDLE MODE.")

    coordinator = Coordinator(db_path)
    coordinator.start()
    module_names = []
    modules_by_name = {}

    def _register(name: str, module) -> None:
        coordinator.register_module(name, module)
        module_names.append(name)
        modules_by_name[name] = module

    _register("hardware_ai", HardwareAI(db_path))
    _register("log_ai", LogAI(db_path))
    _register("navigation_ai", NavigationAI(db_path))
    _register("learning_ai", LearningAI(db_path, release_manager=release_manager))
    _register("policy_ai", PolicyAI(db_path, release_manager=release_manager))
    _register("distillation_ai", DistillationAI(db_path, release_manager=release_manager))
    _register("federation_ai", FederationAI(db_path, release_manager=release_manager))
    _register("security_ai", SecurityAI(db_path))
    _register("human_gate", HumanGate(db_path))
    _register("safety_snapshot", SafetySnapshot(db_path))
    _register("regression_ai", RegressionAI(db_path, release_manager=release_manager))
    _register("release_manager", release_manager)
    _register("control_plane", control_plane)
    _register("ros2_bridge", ros2_bridge)
    _register("fleet_sync", fleet_sync)
    _register("memory_compactor", MemoryCompactor(db_path, release_manager=release_manager))
    _register("governance_ai", GovernanceAI(db_path))
    _register("health_ai", HealthAI(db_path))
    _register("acknowledgement_ai", AcknowledgementAI(db_path))
    _register("documentation_ai", DocumentationAI(db_path))
    _register("perception_ai", PerceptionAI(db_path))
    _register("introspection_ai", IntrospectionAI(db_path, module_names, modules_by_name))
    logger.info("Coordinator started.")
    _log_db(conn, "INFO", "Coordinator started", "coordinator")
    coordinator.dump_report()

    logger.info("System bootstrap complete. No hardware motion is allowed in Phase 1.")
    _log_db(conn, "INFO", "System bootstrap complete", "system")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
