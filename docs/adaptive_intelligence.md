# Adaptive Intelligence & HAL++ (Advisory-Only)

**Purpose**

Provide a deterministic, advisory-only hardware abstraction and adaptive intelligence
layer without any control or actuation.

**Components**

- `system/board_profiler.py`: runtime board profile (no hardware access)
- `ai/placement_engine.py`: advisory task placement (local/remote/hybrid)
- `ai/model_registry.py`: model registration and deterministic selection
- `hardware/sensor_registry.py`: wiring plans and safety validation
- `hardware/hal.py`: unified advisory interface (HAL++)

**Safety**

- No actuator control
- No unsafe voltage assumptions
- Advisory outputs only
- Deterministic decisions and stable ordering

**Dashboard Offloading**

`HAL.dashboard_plan()` returns `local` or `remote` based on board profile.
This is advisory; no automatic switching is performed.
