from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional


EventHandlerFn = Callable[[Dict[str, Any]], None]


@dataclass(frozen=True)
class PoseAdapterConfig:
    topic: str = "/pose"


@dataclass(frozen=True)
class MapAdapterConfig:
    topic: str = "/map"


class PoseTopicAdapter:
    """
    Optional ROS 2 adapter for pose messages.
    Converts ROS messages into coordinator events.
    """

    def __init__(self, config: PoseAdapterConfig, event_handler: EventHandlerFn) -> None:
        self._config = config
        self._event_handler = event_handler
        self._logger = logging.getLogger("open-robot-autonomy.ros_pose_adapter")
        self._ros = None
        self._node = None

    def start(self) -> None:
        try:
            import rclpy  # type: ignore
            from geometry_msgs.msg import PoseStamped  # type: ignore
        except ImportError:
            self._logger.info("ROS 2 not available; pose adapter disabled.")
            return

        self._ros = rclpy
        rclpy.init(args=None)
        self._node = rclpy.create_node("open_robot_autonomy_pose_adapter")
        self._node.create_subscription(
            PoseStamped,
            self._config.topic,
            self._on_pose,
            10,
        )
        self._logger.info("Pose adapter subscribed to %s", self._config.topic)

    def spin_once(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._ros.spin_once(self._node, timeout_sec=0.1)

    def stop(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._node.destroy_node()
        self._ros.shutdown()

    def _on_pose(self, msg: Any) -> None:
        pose = {
            "position": {
                "x": float(msg.pose.position.x),
                "y": float(msg.pose.position.y),
                "z": float(msg.pose.position.z),
            },
            "orientation": {
                "x": float(msg.pose.orientation.x),
                "y": float(msg.pose.orientation.y),
                "z": float(msg.pose.orientation.z),
                "w": float(msg.pose.orientation.w),
            },
        }
        event = {"topic": self._config.topic, "message": {"pose": pose}, "direction": "inbound"}
        self._event_handler(event)


class MapTopicAdapter:
    """
    Optional ROS 2 adapter for map messages.
    Converts ROS messages into coordinator events.
    """

    def __init__(self, config: MapAdapterConfig, event_handler: EventHandlerFn) -> None:
        self._config = config
        self._event_handler = event_handler
        self._logger = logging.getLogger("open-robot-autonomy.ros_map_adapter")
        self._ros = None
        self._node = None

    def start(self) -> None:
        try:
            import rclpy  # type: ignore
            from nav_msgs.msg import OccupancyGrid  # type: ignore
        except ImportError:
            self._logger.info("ROS 2 not available; map adapter disabled.")
            return

        self._ros = rclpy
        rclpy.init(args=None)
        self._node = rclpy.create_node("open_robot_autonomy_map_adapter")
        self._node.create_subscription(
            OccupancyGrid,
            self._config.topic,
            self._on_map,
            10,
        )
        self._logger.info("Map adapter subscribed to %s", self._config.topic)

    def spin_once(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._ros.spin_once(self._node, timeout_sec=0.1)

    def stop(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._node.destroy_node()
        self._ros.shutdown()

    def _on_map(self, msg: Any) -> None:
        # Minimal, deterministic summary only.
        map_summary = {
            "width": int(msg.info.width),
            "height": int(msg.info.height),
            "resolution": float(msg.info.resolution),
        }
        event = {"topic": self._config.topic, "message": {"map": map_summary}, "direction": "inbound"}
        self._event_handler(event)
