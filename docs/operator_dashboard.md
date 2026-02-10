# Operator Dashboard (Advisory-Only)

**Purpose**

Local web UI for operators and auditors to visualize advisory data without
introducing authority or control. Read-only by default.

**Configuration**

Create `ui/operator_dashboard/config.json`:

```json
{
  "enabled": true,
  "host": "127.0.0.1",
  "port": 8095,
  "db_path": "database/local.db",
  "control_plane_url": "http://127.0.0.1:8081",
  "control_plane_token": null,
  "use_control_plane": true
}
```

**Roles**

- `Observer` (default): read-only
- `Operator`: can submit acknowledgements
- `Auditor`: read-only, historical focus

**Views**

- System Overview
- Release Mode
- Health Score
- Advisory Summary
- Robot View (ROS advisory)
- Fleet View (if enabled)
- Governance & Audit
- Documentation

**Safety**

- Localhost-only binding
- No control or command capabilities
- Acknowledgements are submitted via Control Plane API only
- No external CDNs or cloud dependencies

**Run**

```bash
python ui/operator_dashboard/server.py
```
