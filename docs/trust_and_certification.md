# Trust & Certification

**Purpose**

Provide deterministic, advisory logging and runtime certification to ensure the
system remains audit-friendly and safe by default.

**Decision Transparency**

- Implemented in `trust/decision_log.py`.
- Each advisory decision records inputs, rules, outputs, and timestamps.
- Logs are human-readable and deterministic.

**Safety Certification**

- Implemented in `trust/certifier.py`.
- Outputs `safety_certificate.json`.
- Fails loudly if unsafe interfaces are detected without explicit opt-in.

**Opt-In Flags**

Create `system/safety_opt_in.json` to override strict safety checks:

```json
{
  "allow_actuator_interfaces": false,
  "allow_gpio_writes": false,
  "allow_autonomous_loops": false
}
```

**Safety Constraints**

- Advisory-only.
- Offline-first.
- Human override always possible.
