# robotctl CLI

**Purpose**

Provide an advisory-only CLI for installation planning, provisioning, sensor
registration, and diagnostics.

**Commands**

- `robotctl install`  
  Generates provisioning state, performance plan, and a zero-touch plan file.
  Prints the command to run `install/install.sh` for system installs.

- `robotctl status`  
  Prints provisioning, performance, and supervisor status as JSON.

- `robotctl add-sensor <name>`  
  Writes an advisory wiring plan to `system/sensors/<name>.json`.

- `robotctl diagnostics`  
  Runs the supervisor and performance tuner, returning advisory output.

- `robotctl run-scenario <name>`  
  Loads a reference scenario from `scenarios/<name>/config.json` and writes an
  advisory run record to `system/scenario_runs/<name>.json`.

- `robotctl explain <decision_id>`  
  Prints a human-readable rationale for a decision recorded in
  `decision/rationale_log.jsonl`.

- `robotctl approve <decision_id>`  
  Records explicit human approval in `decision/human_preferences.json`.

- `robotctl lock <decision_type>`  
  Locks a decision type in `decision/human_preferences.json`.

- `robotctl trust-status`  
  Verifies signed artifacts and prints advisory trust status.

**Safety**

- Advisory-only actions.
- No autonomous control.
- No hardware writes outside HAL++.
