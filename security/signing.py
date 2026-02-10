from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


ARTIFACTS = [
    "safety_certificate.json",
    "release/release_manifest.json",
    "proofs/capability_report.json",
]


@dataclass(frozen=True)
class SignatureRecord:
    artifact: str
    hash_algo: str
    content_hash: str
    signature: str


class ArtifactSigner:
    """
    Deterministic HMAC signing with local key storage. Offline-first.
    """

    def __init__(self, key_path: Path | None = None, output_path: Path | None = None) -> None:
        self._key_path = key_path or Path("security/local_signing_key.txt")
        self._output_path = output_path or Path("security/signatures.json")

    def sign_all(self) -> List[SignatureRecord]:
        key = self._load_or_create_key()
        records: List[SignatureRecord] = []
        for artifact in ARTIFACTS:
            path = Path(artifact)
            if not path.exists():
                continue
            content_hash = _sha256(path)
            signature = hmac.new(key, content_hash.encode("utf-8"), hashlib.sha256).hexdigest()
            records.append(
                SignatureRecord(
                    artifact=artifact,
                    hash_algo="sha256",
                    content_hash=content_hash,
                    signature=signature,
                )
            )
        self._write_records(records)
        return records

    def _load_or_create_key(self) -> bytes:
        if self._key_path.exists():
            return self._key_path.read_bytes().strip()
        key = os.urandom(32)
        self._key_path.parent.mkdir(parents=True, exist_ok=True)
        self._key_path.write_bytes(key)
        return key

    def _write_records(self, records: List[SignatureRecord]) -> None:
        payload = {
            "signatures": [record.__dict__ for record in records],
            "note": "Advisory-only signatures. No blocking enforcement.",
        }
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        self._output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()
