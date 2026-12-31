#!/usr/bin/env python3

import argparse
import math
from decimal import Decimal

import yaml
import rclpy
import rosbag2_interfaces.srv as services
from tlr_bags import BAGS, session


PLAYER = "/rosbag2_player"



def call(node, service, service_type, request=None):
    srv = getattr(services, service_type)

    client = node.create_client(
        srv, f"{PLAYER}/{service}"
    )

    try:
        if not client.wait_for_service(timeout_sec=5.0):
            raise RuntimeError(f"Service unavailable: {service}")

        if request is None:
            request = srv.Request()

        future = client.call_async(request)

        rclpy.spin_until_future_complete(
            node, future, timeout_sec=15.0
        )

        if not future.done():
            raise RuntimeError(f"Service timeout: {service}")

        response = future.result()

        if hasattr(response, "success") and not response.success:
            raise RuntimeError(f"Service failed: {service}")

        return response

    finally:
        node.destroy_client(client)


def seek(node, offset):
    with open(BAGS / session() / "metadata.yaml") as file:
        metadata = yaml.safe_load(file)

    info = metadata["rosbag2_bagfile_information"]

    start = info["starting_time"]["nanoseconds_since_epoch"]
    duration = info["duration"]["nanoseconds"]

    offset_ns = int(Decimal(offset) * 1000000000)

    if not 0 <= offset_ns < duration:
        raise ValueError("Offset is outside rosbag duration")

    timestamp = start + offset_ns

    request = services.Seek.Request()
    request.time.sec = timestamp // 1000000000
    request.time.nanosec = timestamp % 1000000000

    call(node, "pause", "Pause")
    call(node, "seek", "Seek", request)

    print(f"[OK] Seek to {offset} seconds")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=[
            "pause", "resume", "rate", "seek",
            "restart", "step", "status"
        ]
    )

    parser.add_argument("value", nargs="?")
    args = parser.parse_args()

    rclpy.init(args=[])

    node = rclpy.create_node("tlr_rosbag_controller")

    try:
        if args.command == "pause":
            call(node, "pause", "Pause")

        elif args.command == "resume":
            call(node, "resume", "Resume")

        elif args.command == "rate":
            rate = float(args.value)

            if not math.isfinite(rate) or rate <= 0:
                raise ValueError("Rate must be positive")

            request = services.SetRate.Request()
            request.rate = rate

            call(node, "set_rate", "SetRate", request)

        elif args.command == "seek":
            seek(node, args.value)

        elif args.command == "restart":
            seek(node, "0")
            call(node, "resume", "Resume")

        elif args.command == "step":
            call(node, "pause", "Pause")
            call(node, "play_next", "PlayNext")

        elif args.command == "status":
            print(call(node, "is_paused", "IsPaused"))
            print(call(node, "get_rate", "GetRate"))

        print(f"[OK] {args.command}")

    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
