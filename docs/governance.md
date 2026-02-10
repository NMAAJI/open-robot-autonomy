# Governance & Policy Engine

**Purpose**

Local, versioned, human-editable policy controls for advisory decisions.
No enforcement or autonomy.

**Policy File**

- `governance/policy.json`
- Created automatically with defaults if missing.

**Policy Fields**

- `allowed_ai_placement`: `local`, `hybrid`, `remote`, or `*`
- `allowed_sensors`: list of allowed sensor names (or `*`)
- `allowed_server_usage`: list of allowed server usage modes (e.g., `local-only`)

**Usage**

Use `governance/policy_engine.py` to evaluate advisory decisions and record
policy rationale.

**Safety**

- Advisory-only.
- Human override always possible.
