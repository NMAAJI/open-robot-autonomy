from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


@dataclass(frozen=True)
class TrustRecord:
    artifact: str
    status: str
    detail: str


class ArtifactVerifier:
    """
    Offline verification of signed artifacts. Advisory-only.
    """

    def __init__(
        self,
        key_path: Path | None = None,
        signatures_path: Path | None = None,
        trust_status_path: Path | None = None,
    ) -> None:
        self._key_path = key_path or Path("security/local_signing_key.txt")
        self._signatures_path = signatures_path or Path("security/signatures.json")
        self._trust_status_path = trust_status_path or Path("security/trust_status.json")

    def verify_all(self) -> List[TrustRecord]:
        key = self._load_key()
        signatures = self._load_signatures()
        records: List[TrustRecord] = []
        for entry in signatures:
            artifact = entry.get("artifact", "")
            expected_signature = entry.get("signature", "")
            content_hash = entry.get("content_hash", "")
            path = Path(artifact)
            if not path.exists():
                records.append(TrustRecord(artifact=artifact, status="unknown", detail="artifact_missing"))
                continue
            actual_hash = _sha256(path)
            if actual_hash != content_hash:
                records.append(TrustRecord(artifact=artifact, status="modified", detail="content_hash_mismatch"))
                continue
            if key is None:
                records.append(TrustRecord(artifact=artifact, status="unknown", detail="no_key_available"))
                continue
            actual_signature = hmac.new(key, actual_hash.encode("utf-8"), hashlib.sha256).hexdigest()
            if hmac.compare_digest(actual_signature, expected_signature):
                records.append(TrustRecord(artifact=artifact, status="verified", detail="signature_valid"))
            else:
                records.append(TrustRecord(artifact=artifact, status="modified", detail="signature_invalid"))
        self._write_trust_status(records)
        return records

    def _load_key(self) -> bytes | None:
        if not self._key_path.exists():
            return None
        return self._key_path.read_bytes().strip()

    def _load_signatures(self) -> List[Dict[str, Any]]:
        if not self._signatures_path.exists():
            return []
        try:
            data = json.loads(self._signatures_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        return list(data.get("signatures", []))

    def _write_trust_status(self, records: List[TrustRecord]) -> None:
        payload = {
            "trust_status": [record.__dict__ for record in records],
            "note": "Advisory-only verification; no blocking behavior.",
        }
        self._trust_status_path.parent.mkdir(parents=True, exist_ok=True)
        self._trust_status_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()
