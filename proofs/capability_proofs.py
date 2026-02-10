from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


@dataclass(frozen=True)
class CapabilityReport:
    advisory_only_proof: Dict[str, Any]
    no_actuator_proof: Dict[str, Any]
    determinism_proof: Dict[str, Any]
    evidence_hash: str


class CapabilityProofEngine:
    """
    Advisory-only proof generator with deterministic, reproducible output.
    """

    def __init__(self, repo_root: Path | None = None, output_path: Path | None = None) -> None:
        self._repo_root = repo_root or Path(".")
        self._output_path = output_path or Path("proofs/capability_report.json")

    def generate(self) -> CapabilityReport:
        advisory_proof = self._prove_advisory_only()
        actuator_proof = self._prove_no_actuators()
        determinism_proof = self._prove_determinism()
        evidence_blob = json.dumps(
            {
                "advisory_only_proof": advisory_proof,
                "no_actuator_proof": actuator_proof,
                "determinism_proof": determinism_proof,
            },
            sort_keys=True,
        ).encode("utf-8")
        evidence_hash = hashlib.sha256(evidence_blob).hexdigest()
        report = CapabilityReport(
            advisory_only_proof=advisory_proof,
            no_actuator_proof=actuator_proof,
            determinism_proof=determinism_proof,
            evidence_hash=evidence_hash,
        )
        self._write_report(report)
        return report

    def _prove_advisory_only(self) -> Dict[str, Any]:
        publish_cmd_vel = _find_publish_cmd_vel(self._repo_root)
        status = "pass" if not publish_cmd_vel else "fail"
        return {
            "status": status,
            "checks": [
                {
                    "name": "no_cmd_vel_publish",
                    "ok": not publish_cmd_vel,
                    "matches": publish_cmd_vel,
                }
            ],
        }

    def _prove_no_actuators(self) -> Dict[str, Any]:
        actuator_matches = _find_actuator_libraries(self._repo_root)
        status = "pass" if not actuator_matches else "fail"
        return {
            "status": status,
            "checks": [
                {
                    "name": "no_actuator_libraries",
                    "ok": not actuator_matches,
                    "matches": actuator_matches,
                }
            ],
        }

    def _prove_determinism(self) -> Dict[str, Any]:
        randomness_matches = _find_random_usage(self._repo_root)
        status = "pass" if not randomness_matches else "fail"
        return {
            "status": status,
            "checks": [
                {
                    "name": "no_random_usage",
                    "ok": not randomness_matches,
                    "matches": randomness_matches,
                }
            ],
        }

    def _write_report(self, report: CapabilityReport) -> None:
        payload = {
            "advisory_only_proof": report.advisory_only_proof,
            "no_actuator_proof": report.no_actuator_proof,
            "determinism_proof": report.determinism_proof,
            "evidence_hash": report.evidence_hash,
        }
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        self._output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _find_actuator_libraries(repo_root: Path) -> List[str]:
    keywords = [
        "RPi.GPIO",
        "Jetson.GPIO",
        "pigpio",
        "periphery",
        "smbus",
        "spidev",
        "ros_control",
        "moveit",
    ]
    return _scan_keywords(repo_root, keywords, exclude_files={"trust/certifier.py"})


def _find_publish_cmd_vel(repo_root: Path) -> List[str]:
    matches: List[str] = []
    for path in sorted(repo_root.rglob("*.py")):
        if "site-packages" in path.parts:
            continue
        rel = path.relative_to(repo_root).as_posix()
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if "cmd_vel" in content and "publish(" in content:
            matches.append(rel)
    return matches


def _find_random_usage(repo_root: Path) -> List[str]:
    keywords = ["random.", "numpy.random", "secrets.", "uuid."]
    return _scan_keywords(
        repo_root,
        keywords,
        include_dirs={"core", "ai", "system", "robotics", "hardware", "fleet", "governance", "trust", "release", "cli"},
        exclude_files={"system/provisioning.py"},
    )


def _scan_keywords(
    repo_root: Path,
    keywords: List[str],
    include_dirs: set[str] | None = None,
    exclude_files: set[str] | None = None,
) -> List[str]:
    matches: List[str] = []
    for path in sorted(repo_root.rglob("*.py")):
        if "site-packages" in path.parts:
            continue
        rel = path.relative_to(repo_root).as_posix()
        if include_dirs:
            if rel.split("/", 1)[0] not in include_dirs:
                continue
        if exclude_files and rel in exclude_files:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            continue
        lower = content.lower()
        for keyword in keywords:
            if keyword.lower() in lower:
                matches.append(f"{rel}: {keyword}")
    return sorted(set(matches))
