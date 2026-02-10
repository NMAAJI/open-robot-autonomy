from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


@dataclass(frozen=True)
class ExperienceDigest:
    decision_log_summary: Dict[str, Any]
    sensor_summary: Dict[str, Any]
    ai_placement_summary: Dict[str, Any]
    hardware_summary: Dict[str, Any]
    digest_hash: str


class ExperienceDigestGenerator:
    """
    Read-only, deterministic digest. No timestamps or runtime feedback loops.
    """

    def __init__(self, output_path: Path | None = None) -> None:
        self._output_path = output_path or Path("knowledge/experience_digest.json")

    def generate(self) -> ExperienceDigest:
        decision_summary = _summarize_decision_log(Path("trust/decision_log.txt"))
        sensor_summary = _summarize_sensors(Path("system/sensors"))
        ai_summary = _summarize_ai_placement(Path("system/performance_plan.json"), Path("system/runtime_profile.json"))
        hardware_summary = _summarize_hardware(Path("system/performance_plan.json"))
        blob = json.dumps(
            {
                "decision_log_summary": decision_summary,
                "sensor_summary": sensor_summary,
                "ai_placement_summary": ai_summary,
                "hardware_summary": hardware_summary,
            },
            sort_keys=True,
        ).encode("utf-8")
        digest_hash = hashlib.sha256(blob).hexdigest()
        digest = ExperienceDigest(
            decision_log_summary=decision_summary,
            sensor_summary=sensor_summary,
            ai_placement_summary=ai_summary,
            hardware_summary=hardware_summary,
            digest_hash=digest_hash,
        )
        self._write_digest(digest)
        _write_rule_proposals(digest)
        return digest

    def _write_digest(self, digest: ExperienceDigest) -> None:
        payload = {
            "decision_log_summary": digest.decision_log_summary,
            "sensor_summary": digest.sensor_summary,
            "ai_placement_summary": digest.ai_placement_summary,
            "hardware_summary": digest.hardware_summary,
            "digest_hash": digest.digest_hash,
        }
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        self._output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _summarize_decision_log(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"entries": 0, "components": []}
    entries = 0
    components: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("Component:"):
            entries += 1
            comp = line.split(":", 1)[1].strip()
            if comp:
                components.append(comp)
    return {"entries": entries, "components": sorted(set(components))}


def _summarize_sensors(sensors_dir: Path) -> Dict[str, Any]:
    if not sensors_dir.exists():
        return {"sensors": [], "health": {}}
    sensors: List[str] = []
    health_counts: Dict[str, int] = {}
    for path in sorted(sensors_dir.glob("*.json")):
        sensors.append(path.stem)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        health = str(data.get("health", "unknown"))
        health_counts[health] = health_counts.get(health, 0) + 1
    return {"sensors": sensors, "health": health_counts}


def _summarize_ai_placement(perf_path: Path, runtime_path: Path) -> Dict[str, Any]:
    perf = _load_json(perf_path)
    runtime = _load_json(runtime_path)
    return {
        "performance_plan_mode": perf.get("ai_placement", {}).get("mode"),
        "runtime_mode": runtime.get("ai_placement", {}).get("mode"),
    }


def _summarize_hardware(perf_path: Path) -> Dict[str, Any]:
    perf = _load_json(perf_path)
    return {
        "cpu_governor": perf.get("cpu_governor"),
        "model_size": perf.get("model_size"),
        "gui_mode": perf.get("gui_mode"),
    }


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _write_rule_proposals(digest: ExperienceDigest) -> None:
    proposals = []
    if digest.sensor_summary.get("health", {}).get("unknown", 0) > 0:
        proposals.append(
            {
                "proposal_version": "1.0",
                "observed_pattern": "sensor_health_unknown",
                "affected_modules": ["hardware.sensor_registry", "system.supervisor"],
                "suggested_rule_change": "Require human review for unknown sensor health.",
                "human_review_required": True,
                "approved": False,
            }
        )
    if digest.ai_placement_summary.get("performance_plan_mode") != digest.ai_placement_summary.get(
        "runtime_mode"
    ):
        proposals.append(
            {
                "proposal_version": "1.0",
                "observed_pattern": "ai_placement_mismatch",
                "affected_modules": ["ai.placement_engine", "system.performance_tuner"],
                "suggested_rule_change": "Align runtime placement with performance plan unless overridden.",
                "human_review_required": True,
                "approved": False,
            }
        )
    if not proposals:
        proposals.append(
            {
                "proposal_version": "1.0",
                "observed_pattern": "no_actionable_patterns",
                "affected_modules": [],
                "suggested_rule_change": "No changes required.",
                "human_review_required": True,
                "approved": False,
            }
        )
    payload = {
        "version": "1.0",
        "digest_hash": digest.digest_hash,
        "proposals": proposals,
        "human_review_required": True,
        "approved": False,
        "notes": "Apply only at release time; no runtime activation.",
    }
    path = Path("knowledge/rule_proposals.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
