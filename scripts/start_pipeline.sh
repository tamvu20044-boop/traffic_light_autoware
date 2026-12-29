#!/usr/bin/env bash


TLR_ENV_MODE="${1:-baseline}"

case "$TLR_ENV_MODE" in
    fixed|baseline) ;;
    *) echo "[ERROR] Invalid mode"; exit 1 ;;
esac

source /workspace/traffic_light_autoware/scripts/setup_env.sh || exit 1

echo "[INFO] Pipeline mode: $TLR_ENV_MODE"


echo "[INFO] Starting Traffic Light Recognition Pipeline..."

exec ros2 launch traffic_light_recognition_launch \
  traffic_light_recognition.launch.py \
  camera_name:=traffic_light \
  data_path:=/workspace/traffic_light_autoware/models \
  use_sim_time:=true
