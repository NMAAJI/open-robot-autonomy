# ROS Bridge Adapters

**Purpose**

The ROS bridge adapters provide an optional, transport-only path for bringing ROS 2
messages into the coordinator as advisory events. They do not control hardware, do
not issue navigation commands, and do not bypass the coordinator or safety rules.

**When To Use**

Use `PoseTopicAdapter` to ingest pose data (for advisory localization).

Use `MapTopicAdapter` to ingest map data (for advisory mapping).

Both are safe no-ops if ROS 2 is not installed.

**Minimal Initialization Example**

```python
from pathlib import Path

from core.coordinator.coordinator import Coordinator
from core.ros_bridge.adapters import (
    MapAdapterConfig,
    MapTopicAdapter,
    PoseAdapterConfig,
    PoseTopicAdapter,
)

db_path = Path("database/local.db")
coordinator = Coordinator(db_path)
coordinator.start()

def handle_event(event: dict) -> None:
    # Route inbound ROS events into the coordinator's perception module.
    coordinator.route_message("perception_ai", event)

pose_adapter = PoseTopicAdapter(PoseAdapterConfig(topic="/pose"), handle_event)
map_adapter = MapTopicAdapter(MapAdapterConfig(topic="/map"), handle_event)

pose_adapter.start()
map_adapter.start()

# In a real loop, call spin_once() periodically:
# while True:
#     pose_adapter.spin_once()
#     map_adapter.spin_once()
```
