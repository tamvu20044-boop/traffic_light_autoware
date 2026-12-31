#!/usr/bin/env python3

import sys
import yaml
from pathlib import Path
import time

import rclpy
import rosbag2_py

from rclpy.serialization import deserialize_message
from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    DurabilityPolicy,
)

from autoware_map_msgs.msg import LaneletMapBin
from autoware_planning_msgs.msg import LaneletRoute


MAP_TOPIC = "/map/vector_map"
ROUTE_TOPIC = "/planning/mission_planning/route"


def main():
    bag_path = sys.argv[1]

    # Đọc dữ liệu từ rosbag
    reader = rosbag2_py.SequentialReader()

    reader.open(
        rosbag2_py.StorageOptions(
            uri=bag_path,
            storage_id=yaml.safe_load((Path(bag_path) / "metadata.yaml").read_text())["rosbag2_bagfile_information"]["storage_identifier"],
        ),
        rosbag2_py.ConverterOptions(
            input_serialization_format="cdr",
            output_serialization_format="cdr",
        ),
    )

    reader.set_filter(
        rosbag2_py.StorageFilter(
            topics=[MAP_TOPIC, ROUTE_TOPIC]
        )
    )

    map_msg = None
    route_msg = None

    while reader.has_next():
        topic, data, _ = reader.read_next()

        if topic == MAP_TOPIC:
            map_msg = deserialize_message(data, LaneletMapBin)

        elif topic == ROUTE_TOPIC:
            route_msg = deserialize_message(data, LaneletRoute)

        if map_msg is not None and route_msg is not None:
            break

    if map_msg is None or route_msg is None:
        raise RuntimeError("Map or Route not found in rosbag")

    print("[OK] Map and Route loaded from rosbag")

    rclpy.init(args=[])
    node = rclpy.create_node("tlr_map_route_replay")

    try:
        qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

        map_pub = node.create_publisher(
            LaneletMapBin, MAP_TOPIC, qos
        )

        route_pub = node.create_publisher(
            LaneletRoute, ROUTE_TOPIC, qos
        )

        # Chờ cả hai subscriber
        deadline = time.monotonic() + 60

        while (
            map_pub.get_subscription_count() == 0
            or route_pub.get_subscription_count() == 0
        ):
            if time.monotonic() > deadline:
                raise RuntimeError("Subscriber connection timeout")

            rclpy.spin_once(node, timeout_sec=0.2)

        print("[OK] Subscribers connected")

        # Publish Map trước
        map_pub.publish(map_msg)
        print("[OK] Vector Map published")

        print("Waiting 10 seconds for map initialization...")
        time.sleep(10)

        # Publish Route sau
        route_pub.publish(route_msg)
        print("[OK] Route published")

        # Giữ publisher thêm một lúc
        time.sleep(3)

        print("===== MAP AND ROUTE REPLAY COMPLETED =====")

    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
