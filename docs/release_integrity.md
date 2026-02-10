# Release Integrity & Identity

**Purpose**

Generate a deterministic manifest of component hashes, enabled modules, and
build metadata for audit and traceability.

**Manifest Generator**

- `release/manifest.py`
- Output: `release/release_manifest.json`

**Contents**

- `component_hashes`: SHA-256 hashes of core repo artifacts
- `enabled_modules`: parsed from `release/release_config.json` or `run.py`
- `build_metadata`: Python version, platform, and git commit (if available)

**Safety**

- Advisory-only.
- Offline-first.
