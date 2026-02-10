# Control Plane API (Local-Only, Read-Only)

**Purpose**

Expose a local, read-only control plane for system state integration without
authority escalation. This API is optional and disabled by default.

**Security**

- Binds to localhost only.
- Optional token-based access via `Authorization: Bearer <token>`.
- No actuator control, no ROS commands, no policy enforcement.

**Configuration**

Create `control_plane/config.json`:

```json
{
  "enabled": true,
  "host": "127.0.0.1",
  "port": 8081,
  "token": "local-secret"
}
```

**Endpoints**

- `GET /health` → latest `health_reports`
- `GET /governance` → latest `governance_reports`
- `GET /introspection` → latest `introspection_reports`
- `GET /documentation` → latest `documentation_reports`
- `GET /release` → current release status
- `POST /acknowledge` → record human acknowledgement

**Acknowledge Example**

```json
{
  "action_type": "memory_compaction",
  "note": "Reviewed and approved."
}
```

**Notes**

- Disabled by default; no behavior changes when absent.
- All outputs are advisory-only and deterministic for given inputs.
