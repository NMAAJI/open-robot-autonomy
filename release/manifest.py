from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


HASH_EXTENSIONS = {".py", ".json", ".md", ".sql", ".sh"}


@dataclass(frozen=True)
class ReleaseManifest:
    generated_at: str
    manifest_version: str
    component_hashes: Dict[str, str]
    enabled_modules: List[str]
    build_metadata: Dict[str, Any]


class ReleaseManifestGenerator:
    """
    Generates a deterministic release manifest with component hashes and metadata.
    Advisory-only, offline-first.
    """

    def __init__(self, repo_root: Path | None = None, output_path: Path | None = None) -> None:
        self._repo_root = repo_root or Path(".")
        self._output_path = output_path or Path("release/release_manifest.json")

    def generate(self) -> ReleaseManifest:
        component_hashes = self._hash_components()
        enabled_modules = self._load_enabled_modules()
        manifest = ReleaseManifest(
            generated_at=_utc_now(),
            manifest_version="1.0",
            component_hashes=component_hashes,
            enabled_modules=enabled_modules,
            build_metadata=_build_metadata(),
        )
        self._write_manifest(manifest)
        return manifest

    def _hash_components(self) -> Dict[str, str]:
        hashes: Dict[str, str] = {}
        for path in sorted(self._repo_root.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix not in HASH_EXTENSIONS:
                continue
            if "site-packages" in path.parts:
                continue
            rel = path.relative_to(self._repo_root).as_posix()
            hashes[rel] = _sha256(path)
        return hashes

    def _load_enabled_modules(self) -> List[str]:
        config_path = self._repo_root / "release" / "release_config.json"
        if config_path.exists():
            try:
                data = json.loads(config_path.read_text(encoding="utf-8"))
                modules = data.get("enabled_modules")
                if isinstance(modules, list):
                    return [str(m) for m in modules]
            except json.JSONDecodeError:
                pass
        return _modules_from_run_py(self._repo_root / "run.py")

    def _write_manifest(self, manifest: ReleaseManifest) -> None:
        payload = {
            "generated_at": manifest.generated_at,
            "manifest_version": manifest.manifest_version,
            "component_hashes": manifest.component_hashes,
            "enabled_modules": manifest.enabled_modules,
            "build_metadata": manifest.build_metadata,
        }
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        self._output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _modules_from_run_py(path: Path) -> List[str]:
    if not path.exists():
        return []
    modules: List[str] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("_register("):
                name = line.split("(", 1)[1].split(",", 1)[0].strip().strip('"').strip("'")
                if name:
                    modules.append(name)
    except OSError:
        return []
    return sorted(set(modules))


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
