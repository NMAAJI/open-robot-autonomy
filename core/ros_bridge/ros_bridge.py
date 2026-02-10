from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional


ApprovalFn = Callable[[Dict[str, Any]], bool]
EventHandlerFn = Callable[[Dict[str, Any]], None]


@dataclass(frozen=True)
class RosBridgeConfig:
    node_name: str = "open_robot_autonomy_bridge"
    subscribe_topics: tuple[str, ...] = ()
    publish_topics: tuple[str, ...] = ()


class ROSBridge:
    """
    ROS 2 transport bridge. Converts ROS messages into coordinator events,
    and publishes ROS messages only after coordinator approval.
    """

    def __init__(
        self,
        config: RosBridgeConfig,
        approval_fn: ApprovalFn,
        event_handler: EventHandlerFn,
    ) -> None:
        self._config = config
        self._approval_fn = approval_fn
        self._event_handler = event_handler
        self._logger = logging.getLogger("open-robot-autonomy.ros_bridge")
        self._ros = None
        self._node = None
        self._publishers: Dict[str, Any] = {}

    def start(self) -> None:
        """
        Initialize ROS 2 node and subscriptions. If ROS 2 is unavailable,
        this becomes a no-op placeholder.
        """
        try:
            import rclpy  # type: ignore
        except ImportError:
            self._logger.warning("ROS 2 (rclpy) not available; bridge disabled.")
            return

        self._ros = rclpy
        rclpy.init(args=None)
        self._node = rclpy.create_node(self._config.node_name)

        for topic in self._config.subscribe_topics:
            self._node.create_subscription(
                Any, topic, lambda msg, t=topic: self._on_ros_message(t, msg), 10
            )

        for topic in self._config.publish_topics:
            self._publishers[topic] = self._node.create_publisher(Any, topic, 10)

        self._logger.info("ROS Bridge started with %d subscriptions.", len(self._config.subscribe_topics))

    def stop(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._node.destroy_node()
        self._ros.shutdown()

    def spin_once(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._ros.spin_once(self._node, timeout_sec=0.1)

    def publish(self, topic: str, message: Any) -> bool:
        """
        Publish only after coordinator approval.
        """
        if topic not in self._publishers:
            self._logger.warning("No publisher for topic: %s", topic)
            return False
        event = {"topic": topic, "message": message, "direction": "outbound"}
        if not self._approval_fn(event):
            self._logger.info("Publish blocked by coordinator: %s", topic)
            return False
        self._publishers[topic].publish(message)
        return True

    def _on_ros_message(self, topic: str, message: Any) -> None:
        event = {"topic": topic, "message": message, "direction": "inbound"}
        self._event_handler(event)
