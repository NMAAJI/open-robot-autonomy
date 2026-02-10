# Fleet Sync (Advisory-Only)

**Purpose**

Share advisory-only state across a fleet without control or authority escalation.
This module emits local payloads and can optionally aggregate peer payloads.

**Configuration**

Create `fleet/fleet_sync/config.json`:

```json
{
  "enabled": true,
  "robot_id": "robot-001",
  "output_mode": "file",
  "output_path": "fleet/outbound/robot_state.json",
  "http_host": "127.0.0.1",
  "http_port": 8090,
  "aggregator_enabled": false,
  "peers_dir": "fleet/inbound"
}
```

**Output Modes**

- `file`: writes a single payload file
- `directory`: writes `robot_id.json` into a directory
- `http`: serves payload locally on `http_host:http_port`

**Aggregator Mode**

When enabled, reads peer payloads from `peers_dir` and writes fleet summaries
into `fleet_reports`. Silent if no peers are available.

**Safety**

- Advisory-only, no inbound commands.
- Local-only (no cloud).
- Deterministic schema and ordering.
