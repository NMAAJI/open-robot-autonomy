from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class FleetRegistryEntry:
    device_id: str
    summary: Dict[str, Any]
    registered_at: str
    source: str


class FleetRegistry:
    """
    Advisory-only fleet registry. Local-first, optional server registration.
    Read-only aggregation, no control plane or command surface.
    """

    def __init__(self, registry_dir: Path | None = None) -> None:
        self._registry_dir = registry_dir or Path("fleet/registry")
        self._peers_dir = self._registry_dir / "peers"
        self._index_path = self._registry_dir / "index.json"

    def register_local(self, device_id: str, summary: Dict[str, Any]) -> FleetRegistryEntry:
        entry = FleetRegistryEntry(
            device_id=device_id,
            summary=summary,
            registered_at=_utc_now(),
            source="local",
        )
        self._peers_dir.mkdir(parents=True, exist_ok=True)
        path = self._peers_dir / f"{device_id}.json"
        path.write_text(json.dumps(entry.__dict__, indent=2, sort_keys=True), encoding="utf-8")
        self._update_index(entry)
        return entry

    def register_remote(self, endpoint: str, device_id: str, summary: Dict[str, Any], token: str | None = None) -> bool:
        payload = json.dumps(
            {
                "device_id": device_id,
                "summary": summary,
                "registered_at": _utc_now(),
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            req = Request(endpoint, data=payload, headers=headers, method="POST")
            with urlopen(req, timeout=2.0) as resp:
                return resp.status == 200
        except (URLError, HTTPError):
            return False

    def aggregate_local(self) -> Dict[str, Any]:
        entries = self._load_entries()
        return _aggregate(entries)

    def _load_entries(self) -> List[FleetRegistryEntry]:
        if not self._peers_dir.exists():
            return []
        entries: List[FleetRegistryEntry] = []
        for path in sorted(self._peers_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            entries.append(
                FleetRegistryEntry(
                    device_id=str(data.get("device_id", path.stem)),
                    summary=dict(data.get("summary", {})),
                    registered_at=str(data.get("registered_at", "")),
                    source=str(data.get("source", "local")),
                )
            )
        return entries

    def _update_index(self, entry: FleetRegistryEntry) -> None:
        index = self._load_index()
        index[entry.device_id] = {
            "registered_at": entry.registered_at,
            "source": entry.source,
        }
        self._registry_dir.mkdir(parents=True, exist_ok=True)
        self._index_path.write_text(json.dumps(index, indent=2, sort_keys=True), encoding="utf-8")

    def _load_index(self) -> Dict[str, Any]:
        if not self._index_path.exists():
            return {}
        try:
            return json.loads(self._index_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}


def _aggregate(entries: List[FleetRegistryEntry]) -> Dict[str, Any]:
    return {
        "generated_at": _utc_now(),
        "peer_count": len(entries),
        "peers": [
            {
                "device_id": entry.device_id,
                "registered_at": entry.registered_at,
                "source": entry.source,
                "summary": entry.summary,
            }
            for entry in entries
        ],
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
