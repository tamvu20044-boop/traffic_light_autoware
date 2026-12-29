#!/usr/bin/env bash

cd /workspace/traffic_light_autoware || return 1

# Load baseline environment
source scripts/setup_env.sh || return 1

# Load debug overlay
source install_debug/local_setup.bash || return 1

echo "[INFO] Debug overlay loaded"

for pkg in autoware_tensorrt_yolox autoware_traffic_light_fine_detector
do
    prefix="$(ros2 pkg prefix "$pkg")" || return 1

    if [[ "$prefix" != "$PWD/install_debug/$pkg" ]]; then
        echo "[ERROR] Incorrect package: $pkg"
        return 1
    fi

    echo "[OK] $pkg: $prefix"
done
