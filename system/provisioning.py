from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from system.board_profiler import BoardProfiler, BoardProfile


@dataclass(frozen=True)
class ProvisioningState:
    device_id: str
    role: str
    board_profile: Dict[str, Any]
    created_at: str
    registered: bool
    registration_endpoint: Optional[str]


class ProvisioningEngine:
    """
    Offline-first, advisory provisioning.
    Generates stable device identity and local config without hardware writes.
    """

    def __init__(
        self,
        state_path: Path | None = None,
        local_config_path: Path | None = None,
        board_profiler: BoardProfiler | None = None,
    ) -> None:
        self._state_path = state_path or Path("system/provisioning_state.json")
        self._local_config_path = local_config_path or Path("system/local_config.json")
        self._board_profiler = board_profiler or BoardProfiler()

    def ensure_provisioned(self) -> ProvisioningState:
        existing = self._load_state()
        if existing is not None:
            return existing

        profile = self._board_profiler.detect()
        state = ProvisioningState(
            device_id=str(uuid.uuid4()),
            role=_assign_role(profile),
            board_profile=_profile_payload(profile),
            created_at=_utc_now(),
            registered=False,
            registration_endpoint=None,
        )
        self._persist_state(state)
        self._persist_local_config(state)
        return state

    def register(self, endpoint: str, token: str | None = None) -> ProvisioningState:
        state = self.ensure_provisioned()
        if not endpoint:
            return state

        payload = json.dumps(
            {
                "device_id": state.device_id,
                "role": state.role,
                "board_profile": state.board_profile,
                "registered_at": _utc_now(),
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        try:
            req = Request(endpoint, data=payload, headers=headers, method="POST")
            with urlopen(req, timeout=2.0) as resp:
                ok = resp.status == 200
        except (URLError, HTTPError):
            ok = False

        updated = ProvisioningState(
            device_id=state.device_id,
            role=state.role,
            board_profile=state.board_profile,
            created_at=state.created_at,
            registered=ok,
            registration_endpoint=endpoint,
        )
        self._persist_state(updated)
        return updated

    def _load_state(self) -> ProvisioningState | None:
        if not self._state_path.exists():
            return None
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        return ProvisioningState(
            device_id=str(data.get("device_id", "")),
            role=str(data.get("role", "")),
            board_profile=dict(data.get("board_profile", {})),
            created_at=str(data.get("created_at", "")),
            registered=bool(data.get("registered", False)),
            registration_endpoint=str(data.get("registration_endpoint"))
            if data.get("registration_endpoint")
            else None,
        )

    def _persist_state(self, state: ProvisioningState) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "device_id": state.device_id,
            "role": state.role,
            "board_profile": state.board_profile,
            "created_at": state.created_at,
            "registered": state.registered,
            "registration_endpoint": state.registration_endpoint,
        }
        self._state_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def _persist_local_config(self, state: ProvisioningState) -> None:
        if self._local_config_path.exists():
            return
        self._local_config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "device_id": state.device_id,
            "role": state.role,
            "board_profile": state.board_profile,
            "created_at": state.created_at,
        }
        self._local_config_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8"
        )


def _assign_role(profile: BoardProfile) -> str:
    if profile.board_class == "EDGE":
        return "edge"
    if profile.board_class == "SERVER":
        return "fleet"
    return "observer"


def _profile_payload(profile: BoardProfile) -> Dict[str, Any]:
    return {
        "board_class": profile.board_class,
        "board_name": profile.board_name,
        "capabilities": dict(profile.capabilities),
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
