# Sensor Auto-Wiring (Advisory-Only)

**Purpose**

Provide deterministic wiring plans and safety validation based on sensor name
and board profile. No hardware access or configuration is performed.

**Inputs**

- Sensor name (e.g., `imu`, `lidar`, `camera`)
- Board profile (from `system/board_profiler.py`)

**Outputs**

- Protocol and voltage
- Suggested pin mappings
- Safety validation flag
- Suggested ROS 2 node name (advisory only)

**Safety**

- Advisory-only
- No voltage enforcement
- No pin writes or GPIO access
