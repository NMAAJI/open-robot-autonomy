# Fleet Visibility (Advisory)

**Purpose**

Provide local-first fleet visibility without a control plane or command surface.
Boards can register locally or optionally to a server and share summaries.

**Registry**

- `fleet/fleet_registry.py`
- Local entries stored in `fleet/registry/peers/*.json`
- Aggregation output is read-only and advisory.

**Behavior**

- Offline-first local registry.
- Optional remote registration via HTTP POST.
- No inbound commands or control APIs.
