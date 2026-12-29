#!/usr/bin/env python3
"""Record TLR baseline observations, not ground-truth accuracy.

Run inside the existing Autoware ROS 2 container. Join stages offline by
source image stamp and traffic_light_id, and keep execution-time samples
separate until their timestamp semantics are verified.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PREFIX = "/perception/traffic_light_recognition/traffic_light"
TOPICS = {
    "input_compressed": "/sensing/camera/traffic_light/image_raw/compressed",
    "expected": PREFIX + "/detection/expect/rois",
    "rough": PREFIX + "/detection/rough/rois",
    "fine": PREFIX + "/detection/rois",
    "car": PREFIX + "/classification/car/traffic_signals",
    "pedestrian": PREFIX + "/classification/pedestrian/traffic_signals",
    "merged": PREFIX + "/classification/traffic_signals",
    "fine_exec_time": PREFIX + "/detection/traffic_light_fine_detector/debug/exe_time_ms",
}
ROI_STAGES = {"expected", "rough", "fine"}
SIGNAL_STAGES = {"car", "pedestrian", "merged"}

SCHEMAS = {
    "events": ["event_id", "stage", "stamp_ns", "frame_id",
               "receive_monotonic_ns", "item_count", "payload_bytes"],
    "rois": ["event_id", "stage", "stamp_ns", "traffic_light_id",
             "traffic_light_type", "x_offset", "y_offset", "width", "height",
             "nonempty"],
    "signals": ["event_id", "stage", "stamp_ns", "traffic_light_id",
                "traffic_light_type", "element_index", "color", "shape",
                "status", "confidence"],
    "timing": ["event_id", "stage", "stamp_ns", "receive_monotonic_ns", "exe_time_ms"],
}


def stamp_ns(stamp):
    return int(stamp.sec) * 1_000_000_000 + int(stamp.nanosec)


def roi_rows(event_id, stage, stamp, items):
    for item in items:
        roi = item.roi
        yield [
            event_id, stage, stamp, item.traffic_light_id,
            item.traffic_light_type, roi.x_offset, roi.y_offset,
            roi.width, roi.height, int(roi.width > 0 and roi.height > 0),
        ]


def signal_rows(event_id, stage, stamp, signals):
    for signal in signals:
        base = [event_id, stage, stamp, signal.traffic_light_id, signal.traffic_light_type]
        if not signal.elements:
            # Distinguish a signal with no elements from an empty message.
            yield base + [-1, "", "", "", ""]
        else:
            for index, element in enumerate(signal.elements):
                yield base + [index, element.color, element.shape,
                              element.status, element.confidence]


class Recorder:
    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=False)
        self.files = {}
        self.writers = {}
        self.counts = Counter()
        self.items = Counter()
        self.first_rx = {}
        self.last_rx = {}
        self.next_id = 0
        for key, fields in SCHEMAS.items():
            file = (self.path / (key + ".csv")).open(
                "w", encoding="utf-8", newline=""
            )
            self.files[key] = file
            writer = csv.writer(file)
            self.writers[key] = writer
            writer.writerow(fields)

    def record(self, stage, msg):
        # Capture time at callback entry using one host monotonic clock.
        rx = time.monotonic_ns()
        self.next_id += 1
        event_id = self.next_id
        self.counts[stage] += 1
        self.first_rx.setdefault(stage, rx)
        self.last_rx[stage] = rx
        payload_bytes = ""
        if stage == "fine_exec_time":
            stamp, frame_id = stamp_ns(msg.stamp), ""
            count = 1
            self.writers["timing"].writerow(
                [event_id, stage, stamp, rx, float(msg.data)]
            )
        else:
            stamp = stamp_ns(msg.header.stamp)
            frame_id = msg.header.frame_id
            if stage == "input_compressed":
                count = 1
                payload_bytes = len(msg.data)
            elif stage in ROI_STAGES:
                count = len(msg.rois)
                self.writers["rois"].writerows(
                    roi_rows(event_id, stage, stamp, msg.rois)
                )
            else:
                count = len(msg.signals)
                self.writers["signals"].writerows(
                    signal_rows(event_id, stage, stamp, msg.signals)
                )
        self.items[stage] += count
        # One event row even for an empty ROI or signal array.
        self.writers["events"].writerow(
            [event_id, stage, stamp, frame_id, rx, count, payload_bytes]
        )

    def flush(self):
        for file in self.files.values():
            file.flush()

    def summary(self):
        result = {}
        for stage in TOPICS:
            n = self.counts[stage]
            span = self.last_rx.get(stage, 0) - self.first_rx.get(stage, 0)
            result[stage] = {
                "messages_observed": n,
                "items_observed": self.items[stage],
                "arrival_hz": (n - 1) * 1e9 / span if n > 1 and span > 0 else None,
            }
        return result

    def close(self):
        for file in self.files.values():
            file.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Fresh output directory")
    parser.add_argument("--duration", type=float, default=0,
                        help="Wall-clock seconds; 0 means until interrupted")
    parser.add_argument("--playback-rate", type=float, default=None,
                        help="Declared rate for metadata only, not a measurement")
    parser.add_argument("--reliable-results", action="store_true",
                        help="Use RELIABLE for ROI/classification; verify their publishers first")
    parser.add_argument("--label", default="baseline")
    args = parser.parse_args()
    if not math.isfinite(args.duration) or args.duration < 0:
        parser.error("--duration must be finite and nonnegative")
    if args.playback_rate is not None and (
        not math.isfinite(args.playback_rate) or args.playback_rate <= 0
    ):
        parser.error("--playback-rate must be positive and finite")

    import rclpy
    from rclpy.executors import ExternalShutdownException
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    from sensor_msgs.msg import CompressedImage
    from tier4_perception_msgs.msg import TrafficLightRoiArray, TrafficLightArray
    from autoware_internal_debug_msgs.msg import Float32Stamped

    recorder = Recorder(args.output)
    rclpy.init(args=[])
    node = None
    subscriptions = []
    started = time.monotonic()
    start_utc = datetime.now(timezone.utc).isoformat()
    outcome = "error"
    try:
        node = rclpy.create_node("tlr_benchmark_logger")
        for stage, topic in TOPICS.items():
            if stage in ROI_STAGES:
                msg_type = TrafficLightRoiArray
            elif stage in SIGNAL_STAGES:
                msg_type = TrafficLightArray
            elif stage == "fine_exec_time":
                msg_type = Float32Stamped
            else:
                msg_type = CompressedImage
            reliability = (
                ReliabilityPolicy.RELIABLE
                if args.reliable_results and stage in ROI_STAGES | SIGNAL_STAGES
                else ReliabilityPolicy.BEST_EFFORT
            )
            qos = QoSProfile(depth=100, reliability=reliability,
                             durability=DurabilityPolicy.VOLATILE)
            subscriptions.append(node.create_subscription(
                msg_type, topic, lambda msg, s=stage: recorder.record(s, msg), qos
            ))
        print("[READY] Logger subscriptions created; waiting for messages", flush=True)
        print(f"[INFO] Output: {recorder.path.resolve()}", flush=True)
        next_flush = time.monotonic() + 1
        next_report = time.monotonic() + 5
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.2)
            now = time.monotonic()
            if now >= next_flush:
                recorder.flush()
                next_flush = now + 1
            if now >= next_report:
                print("[COUNTS] " + " ".join(
                    f"{stage}={recorder.counts[stage]}" for stage in TOPICS
                ), flush=True)
                next_report = now + 5
            if args.duration > 0 and now - started >= args.duration:
                outcome = "duration_elapsed"
                break
        else:
            outcome = "context_shutdown"
    except (KeyboardInterrupt, ExternalShutdownException):
        outcome = "interrupted"
    finally:
        elapsed = time.monotonic() - started
        recorder.close()
        summary = {
            "label": args.label,
            "started_at_utc": start_utc,
            "elapsed_wall_s": elapsed,
            "exit_reason": outcome,
            "declared_playback_rate": args.playback_rate,
            "qos": {
                "input_timing": "BEST_EFFORT/VOLATILE",
                "roi_classification": (
                    "RELIABLE/VOLATILE" if args.reliable_results else "BEST_EFFORT/VOLATILE"
                ),
                "depth": 100,
            },
            "topics": TOPICS,
            "observations": recorder.summary(),
            "notes": [
                "Topic counts are observed by this subscriber, not guaranteed publisher counts.",
                "Join source stages by stamp_ns and traffic_light_id; timing timestamp may differ.",
                "Arrival rates and callback-to-callback latency are not pure model inference.",
                "No ground truth or accuracy computation in this logger.",
            ],
        }
        with (recorder.path / "summary.json").open("w", encoding="utf-8") as file:
            json.dump(summary, file, ensure_ascii=False, indent=2, allow_nan=False)
        print(json.dumps(summary["observations"], indent=2), flush=True)
        print(f"[DONE] {recorder.path / 'summary.json'} ({outcome})", flush=True)
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
