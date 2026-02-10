from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any, Dict

from hardware.hal import HAL
from system.performance_tuner import PerformanceTuner
from system.provisioning import ProvisioningEngine
from system.supervisor import SelfHealingSupervisor


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _install_plan() -> Dict[str, Any]:
    hal = HAL()
    profile = hal.board_profile()
    dashboard = hal.dashboard_plan()
    tuner = PerformanceTuner()
    plan = tuner.recommend()
    return {
        "board_profile": {
            "board_class": profile.board_class,
            "board_name": profile.board_name,
            "capabilities": profile.capabilities,
        },
        "dashboard_mode": {"mode": dashboard.mode, "rationale": dashboard.rationale},
        "performance_plan": {
            "cpu_governor": plan.cpu_governor,
            "ai_placement": {
                "mode": plan.ai_placement.mode,
                "rationale": plan.ai_placement.rationale,
            },
            "model_size": plan.model_size,
            "gui_mode": plan.gui_mode,
        },
        "ros2_hint": "Run install/install.sh to apply system dependency installation.",
    }


def cmd_install(_args: argparse.Namespace) -> int:
    provisioner = ProvisioningEngine()
    state = provisioner.ensure_provisioned()
    tuner = PerformanceTuner()
    perf_plan = tuner.recommend()
    tuner.persist(perf_plan)

    plan = _install_plan()
    _write_json(Path("system/zero_touch_plan.json"), plan)

    print("Provisioned device:", state.device_id)
    print("Role:", state.role)
    print("Performance plan persisted to system/performance_plan.json")
    print("Zero-touch plan persisted to system/zero_touch_plan.json")
    print("To apply system installs, run: install/install.sh")
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    state_path = Path("system/provisioning_state.json")
    perf_path = Path("system/performance_plan.json")
    supervisor_path = Path("system/supervisor_report.json")

    def _read(path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    payload = {
        "provisioning": _read(state_path),
        "performance_plan": _read(perf_path),
        "supervisor_report": _read(supervisor_path),
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def cmd_add_sensor(args: argparse.Namespace) -> int:
    name = args.name.strip()
    if not name:
        print("Sensor name is required.")
        return 2

    hal = HAL()
    plan = hal.wiring_plan(name)
    ros2 = hal.sensor_node_advice(name)
    payload = {
        "name": name,
        "wiring_plan": plan,
        "ros2_node_advice": ros2,
        "health": "unknown",
    }
    _write_json(Path("system/sensors") / f"{name}.json", payload)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def cmd_diagnostics(_args: argparse.Namespace) -> int:
    supervisor = SelfHealingSupervisor()
    report = supervisor.run_once()
    tuner = PerformanceTuner()
    plan = tuner.recommend()
    tuner.persist(plan)

    payload = {
        "supervisor_report": {
            "generated_at": report.generated_at,
            "issues": [issue.__dict__ for issue in report.issues],
            "advisory_actions": report.advisory_actions,
        },
        "performance_plan": {
            "cpu_governor": plan.cpu_governor,
            "ai_placement": plan.ai_placement.mode,
            "model_size": plan.model_size,
            "gui_mode": plan.gui_mode,
        },
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def cmd_run_scenario(args: argparse.Namespace) -> int:
    name = args.name.strip()
    if not name:
        print("Scenario name is required.")
        return 2
    scenario_path = Path("scenarios") / name / "config.json"
    if not scenario_path.exists():
        print(f"Scenario not found: {scenario_path}")
        return 2
    try:
        config = json.loads(scenario_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print("Scenario config is invalid JSON.")
        return 2

    payload = {
        "scenario": config.get("name", name),
        "description": config.get("description", ""),
        "expected_behavior": config.get("expected_behavior", []),
        "safety_notes": config.get("safety_notes", []),
        "recommended_modules": config.get("recommended_modules", []),
        "advisory_only": bool(config.get("advisory_only", True)),
    }
    run_path = Path("system/scenario_runs") / f"{name}.json"
    _write_json(run_path, payload)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    decision_id = args.decision_id.strip()
    if not decision_id:
        print("Decision ID is required.")
        return 2
    from decision.rationale_engine import RationaleEngine

    rationale = RationaleEngine().get(decision_id)
    if rationale is None:
        print("Decision rationale not found.")
        return 2
    print(
        json.dumps(
            {
                "decision_id": rationale.decision_id,
                "decision_type": rationale.decision_type,
                "component": rationale.component,
                "reasoning": rationale.reasoning,
                "rules_applied": rationale.rules_applied,
                "alternatives_rejected": rationale.alternatives_rejected,
                "outputs": rationale.outputs,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    decision_id = args.decision_id.strip()
    if not decision_id:
        print("Decision ID is required.")
        return 2
    pref_path = Path("decision/human_preferences.json")
    prefs = {}
    if pref_path.exists():
        try:
            prefs = json.loads(pref_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prefs = {}
    prefs.setdefault("approvals", {})[decision_id] = True
    pref_path.parent.mkdir(parents=True, exist_ok=True)
    pref_path.write_text(json.dumps(prefs, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Approved decision {decision_id}.")
    return 0


def cmd_lock(args: argparse.Namespace) -> int:
    decision_type = args.decision_type.strip()
    if not decision_type:
        print("Decision type is required.")
        return 2
    pref_path = Path("decision/human_preferences.json")
    prefs = {}
    if pref_path.exists():
        try:
            prefs = json.loads(pref_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prefs = {}
    prefs.setdefault("locks", {})[decision_type] = True
    pref_path.parent.mkdir(parents=True, exist_ok=True)
    pref_path.write_text(json.dumps(prefs, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Locked decision type {decision_type}.")
    return 0


def cmd_trust_status(_args: argparse.Namespace) -> int:
    from security.verifier import ArtifactVerifier

    records = ArtifactVerifier().verify_all()
    print(json.dumps([record.__dict__ for record in records], indent=2, sort_keys=True))
    return 0


def _maybe_run_install_plan() -> None:
    script = Path("install/install.sh")
    if not script.exists():
        return
    try:
        subprocess.run([str(script), "--plan"], check=False)
    except OSError:
        return


def main() -> int:
    parser = argparse.ArgumentParser(prog="robotctl", description="Open Robot Autonomy CLI (advisory-only).")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("install", help="Generate installation plan and provisioning state.")
    sub.add_parser("status", help="Show provisioning and health summaries.")

    sensor = sub.add_parser("add-sensor", help="Register a sensor advisory profile.")
    sensor.add_argument("name", type=str, help="Sensor name (e.g., lidar, imu)")

    sub.add_parser("diagnostics", help="Run advisory diagnostics.")
    scenario = sub.add_parser("run-scenario", help="Run an advisory reference scenario.")
    scenario.add_argument("name", type=str, help="Scenario name (e.g., env_monitoring)")
    explain = sub.add_parser("explain", help="Explain a decision rationale by ID.")
    explain.add_argument("decision_id", type=str, help="Decision ID")
    approve = sub.add_parser("approve", help="Approve a decision by ID.")
    approve.add_argument("decision_id", type=str, help="Decision ID")
    lock = sub.add_parser("lock", help="Lock a decision type.")
    lock.add_argument("decision_type", type=str, help="Decision type")
    sub.add_parser("trust-status", help="Verify signed artifacts and report trust status.")

    args = parser.parse_args()

    if args.command == "install":
        _maybe_run_install_plan()
        return cmd_install(args)
    if args.command == "status":
        return cmd_status(args)
    if args.command == "add-sensor":
        return cmd_add_sensor(args)
    if args.command == "diagnostics":
        return cmd_diagnostics(args)
    if args.command == "run-scenario":
        return cmd_run_scenario(args)
    if args.command == "explain":
        return cmd_explain(args)
    if args.command == "approve":
        return cmd_approve(args)
    if args.command == "lock":
        return cmd_lock(args)
    if args.command == "trust-status":
        return cmd_trust_status(args)

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
