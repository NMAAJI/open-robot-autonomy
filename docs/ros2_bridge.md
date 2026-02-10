# ROS 2 Bridge (Advisory-Only, Read-Only)

**Purpose**

Observe ROS 2 runtime state and generate advisory snapshots without any control
or actuation. This module never publishes, calls services, or modifies QoS.

**Configuration**

Create `robotics/ros2_bridge/config.json`:

```json
{
  "enabled": true,
  "window_seconds": 30
}
```

**Observed Topics**

- `/diagnostics`
- `/tf`
- `/odom`
- `/battery_state` (if present)
- `/cmd_vel` (observe only)

**Outputs**

Writes advisory snapshots to `ros_advisory_reports` with:

- Navigation stability
- Localization confidence
- Sensor freshness
- Power health

**Notes**

- Disabled by default.
- Silent if ROS 2 is not available or not running.
- Observation only; no actuator control or command publishing.
