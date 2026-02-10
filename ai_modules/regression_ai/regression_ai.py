from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple


class RegressionAI:
    """
    Advisory-only regression detection based on historical trends.
    """

    def __init__(self, db_path: Path, window_size: int = 10, release_manager=None) -> None:
        self._db_path = db_path
        self._window_size = window_size
        self._logger = logging.getLogger("open-robot-autonomy.regression_ai")
        self._release_manager = release_manager

    def start(self) -> None:
        self._logger.info("Regression AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        if self._is_release_mode():
            return {"generated_at": self._utc_now(), "status": "disabled_release_mode"}
        if not self._db_path.exists():
            return {"generated_at": self._utc_now(), "status": "no_database"}

        if not self._has_min_history():
            return {"generated_at": self._utc_now(), "status": "insufficient_history"}

        regression = self._detect_regression()
        if not regression["regression_detected"]:
            return {"generated_at": self._utc_now(), "status": "no_regression"}

        self._store_report(regression)
        return regression

    def _has_min_history(self) -> bool:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(1) FROM safety_snapshots"
            ).fetchone()
        finally:
            conn.close()
        return row is not None and row[0] >= self._window_size

    def _detect_regression(self) -> Dict:
        recent, baseline = self._load_windows("safety_snapshots", "unresolved_risks")
        recent_risks = _count_risks(recent)
        base_risks = _count_risks(baseline)

        nav_recent, nav_base = self._load_windows(
            "navigation_advisories", "confidence", numeric=True
        )
        nav_delta = _avg(nav_recent) - _avg(nav_base)

        policy_recent, policy_base = self._load_windows(
            "policy_suggestions", "confidence", numeric=True
        )
        policy_delta = _avg(policy_recent) - _avg(policy_base)

        audit_recent, audit_base = self._load_windows(
            "human_audit_log", "decision"
        )
        reject_recent = _count_decisions(audit_recent, "reject")
        reject_base = _count_decisions(audit_base, "reject")

        evidence = []
        domains = set()
        severity = "low"

        if recent_risks > base_risks:
            domains.add("safety")
            evidence.append("unresolved_risks_increase")
            severity = "medium"

        if nav_delta < -0.1:
            domains.add("navigation")
            evidence.append("navigation_confidence_drop")
            severity = "medium"

        if policy_delta < -0.1:
            domains.add("policy")
            evidence.append("policy_confidence_drop")
            severity = "medium"

        if reject_recent > reject_base:
            domains.add("audit")
            evidence.append("increased_rejections")
            severity = "high" if reject_recent - reject_base >= 2 else "medium"

        regression_detected = bool(domains)
        report = {
            "generated_at": self._utc_now(),
            "regression_detected": regression_detected,
            "severity": severity if regression_detected else "low",
            "domains": sorted(domains),
            "evidence": evidence,
            "notes": ["advisory_only", "no_auto_mitigation"],
            "suggested_actions": _suggest_actions(domains),
        }
        return report

    def _load_windows(
        self, table: str, column: str, numeric: bool = False
    ) -> Tuple[List, List]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                f"""
                SELECT {column}
                FROM {table}
                ORDER BY id DESC
                LIMIT ?
                """,
                (self._window_size * 2,),
            ).fetchall()
        finally:
            conn.close()
        values = [r[0] for r in rows]
        if numeric:
            values = [float(v) for v in values]
        recent = values[: self._window_size]
        baseline = values[self._window_size :]
        return recent, baseline

    def _store_report(self, report: Dict) -> None:
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO regression_reports
                    (regression_detected, severity, domains, evidence, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    1 if report["regression_detected"] else 0,
                    report["severity"],
                    json.dumps(report["domains"], sort_keys=True),
                    json.dumps(report["evidence"], sort_keys=True),
                    json.dumps(report["notes"], sort_keys=True),
                    self._utc_now(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _is_release_mode(self) -> bool:
        return bool(self._release_manager and self._release_manager.is_release_mode())


def _avg(values: List[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _count_risks(rows: List[str]) -> int:
    count = 0
    for r in rows:
        try:
            risks = json.loads(r)
            count += len(risks) if isinstance(risks, list) else 0
        except json.JSONDecodeError:
            continue
    return count


def _count_decisions(rows: List[str], decision: str) -> int:
    return sum(1 for r in rows if r == decision)


def _suggest_actions(domains: set) -> List[str]:
    actions = []
    if "safety" in domains:
        actions.append("review_recent_safety_snapshots")
    if "navigation" in domains:
        actions.append("review_navigation_advisories")
    if "policy" in domains:
        actions.append("review_policy_suggestions")
    if "audit" in domains:
        actions.append("review_human_audit_rejections")
    return actions
