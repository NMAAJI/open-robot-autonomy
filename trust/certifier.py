from __future__ import annotations

import json
import platform
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


UNSAFE_KEYWORDS = [
    "RPi.GPIO",
    "Jetson.GPIO",
    "pigpio",
    "periphery",
    "smbus",
    "spidev",
    "gpio",
    "cmd_vel",
    "motor_driver",
    "actuator",
    "pwm",
]


@dataclass(frozen=True)
class SafetyCertificate:
    generated_at: str
    status: str
    checks: List[Dict[str, Any]]
    violations: List[str]
    build_metadata: Dict[str, Any]


class SafetyCertifier:
    """
    Runtime advisory checks to ensure no unsafe interfaces are exposed.
    Fails loudly (raises) if violations are detected.
    """

    def __init__(
        self,
        repo_root: Path | None = None,
        output_path: Path | None = None,
        opt_in_path: Path | None = None,
    ) -> None:
        self._repo_root = repo_root or Path(".")
        self._output_path = output_path or Path("safety_certificate.json")
        self._opt_in_path = opt_in_path or Path("system/safety_opt_in.json")

    def certify(self) -> SafetyCertificate:
        opt_in = self._load_opt_in()
        checks: List[Dict[str, Any]] = []
        violations: List[str] = []

        actuator_findings = self._scan_keywords(UNSAFE_KEYWORDS)
        if actuator_findings and not opt_in.get("allow_actuator_interfaces", False):
            violations.append("Actuator/GPIO interface references detected without opt-in.")
        checks.append(
            {
                "name": "no_actuator_interfaces",
                "ok": not actuator_findings or opt_in.get("allow_actuator_interfaces", False),
                "matches": actuator_findings,
            }
        )

        gpio_findings = [f for f in actuator_findings if "gpio" in f.lower()]
        if gpio_findings and not opt_in.get("allow_gpio_writes", False):
            violations.append("GPIO references detected without explicit opt-in.")
        checks.append(
            {
                "name": "no_gpio_writes",
                "ok": not gpio_findings or opt_in.get("allow_gpio_writes", False),
                "matches": gpio_findings,
            }
        )

        autonomy_flag = opt_in.get("allow_autonomous_loops", False)
        checks.append(
            {
                "name": "no_autonomous_loops",
                "ok": not autonomy_flag,
                "note": "Autonomy opt-in disabled." if not autonomy_flag else "Autonomy opt-in enabled.",
            }
        )
        if autonomy_flag:
            violations.append("Autonomous loops opt-in enabled.")

        certificate = SafetyCertificate(
            generated_at=_utc_now(),
            status="pass" if not violations else "fail",
            checks=checks,
            violations=violations,
            build_metadata=_build_metadata(),
        )
        self._write_certificate(certificate)
        if violations:
            raise RuntimeError("Safety certification failed: " + "; ".join(violations))
        return certificate

    def _scan_keywords(self, keywords: List[str]) -> List[str]:
        matches: List[str] = []
        certifier_path = Path(__file__).resolve()
        for path in sorted(self._repo_root.rglob("*.py")):
            if "site-packages" in path.parts:
                continue
            if path.resolve() == certifier_path:
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except OSError:
                continue
            lower = content.lower()
            for keyword in keywords:
                if keyword.lower() in lower:
                    matches.append(f"{path.as_posix()}: {keyword}")
        return sorted(set(matches))

    def _write_certificate(self, certificate: SafetyCertificate) -> None:
        payload = {
            "generated_at": certificate.generated_at,
            "status": certificate.status,
            "checks": certificate.checks,
            "violations": certificate.violations,
            "build_metadata": certificate.build_metadata,
        }
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        self._output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def _load_opt_in(self) -> Dict[str, Any]:
        if not self._opt_in_path.exists():
            return {
                "allow_actuator_interfaces": False,
                "allow_gpio_writes": False,
                "allow_autonomous_loops": False,
            }
        try:
            return json.loads(self._opt_in_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {
                "allow_actuator_interfaces": False,
                "allow_gpio_writes": False,
                "allow_autonomous_loops": False,
            }


def _build_metadata() -> Dict[str, Any]:
    commit = None
    try:
        commit = (
            subprocess.check_output(["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL)
            .decode("utf-8")
            .strip()
        )
    except Exception:
        commit = None
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "git_commit": commit,
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
