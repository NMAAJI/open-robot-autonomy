# Zero-Touch Installation

**Purpose**

Provide a repeatable, idempotent installation flow that detects the board,
installs system dependencies, prepares ROS 2, and writes advisory runtime
configuration. No autonomous motion or hardware writes are performed.

**Entry Point**

- `install/install.sh` (supports `--plan` for dry runs)

**What It Does**

- Detects board profile using `system/board_profiler.py`.
- Installs core system dependencies (Linux + apt-based).
- Sets up ROS 2 environment if available.
- Writes advisory runtime profile (`system/runtime_profile.json`).
- Configures operator dashboard mode (`ui/operator_dashboard/config.json`).

**Idempotency**

- Safe to re-run.
- Existing config files with a different `managed_by` value are not overwritten.

**Typical Usage**

```bash
install/install.sh --plan
install/install.sh
```

**Notes**

- For non-apt distributions, dependency installation is advisory-only.
- ROS 2 installation is attempted when `apt-get` is available and the distro is
  recognized.
