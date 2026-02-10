# Self-Healing Supervisor

**Purpose**

Provide advisory monitoring of core services, sensors, and AI inference health.
Generates restart plans for non-critical components and escalates issues to
operators through advisory reports.

**Components**

- `system/supervisor.py`
- Output report: `system/supervisor_report.json`

**What It Checks**

- Core services (Control Plane, ROS 2 bridge, Fleet Sync, Operator Dashboard)
- Sensor status files in `system/sensors/*.json`
- AI inference health signals in `system/health/ai_inference.json`

**Self-Healing Behavior**

- Non-critical components can be restarted if a restart handler is provided.
- By default, only advisory restart actions are recorded.

**Safety**

- Advisory-only.
- No hardware writes.
- No autonomous motion or control.
