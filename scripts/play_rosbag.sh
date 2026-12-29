#!/usr/bin/env bash

source /workspace/traffic_light_autoware/scripts/setup_env.sh || exit 1

BAG="rosbags/tlr_town01_20261228"
RATE="${1:-1}"

LOOP_ARGS=()

if [[ "${2:-}" == "--loop" ]]; then
    LOOP_ARGS+=(--loop)
fi

echo "[INFO] Initializing Map and Route..."

python3 -u scripts/replay_map_route.py "$BAG" || exit 1

echo "[INFO] Starting rosbag at ${RATE}x speed..."

exec ros2 bag play "$BAG" -r "$RATE" \
  "${LOOP_ARGS[@]}" \
  --topics \
  /clock \
  /tf \
  /tf_static \
  /sensing/camera/traffic_light/camera_info \
  /sensing/camera/traffic_light/image_raw/compressed
