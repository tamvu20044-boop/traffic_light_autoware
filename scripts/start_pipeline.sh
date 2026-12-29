#!/usr/bin/env bash

source /workspace/traffic_light_autoware/scripts/setup_env.sh || exit 1

echo "[INFO] Starting Traffic Light Recognition Pipeline..."

exec ros2 launch traffic_light_recognition_launch \
  traffic_light_recognition.launch.py \
  camera_name:=traffic_light \
  data_path:=/workspace/traffic_light_autoware/models \
  use_sim_time:=true
