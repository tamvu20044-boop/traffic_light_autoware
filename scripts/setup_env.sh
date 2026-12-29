#!/usr/bin/env bash

cd /workspace/traffic_light_autoware || return 1

# Source ROS 2 và Autoware
source /opt/autoware/setup.bash || return 1

# Source workspace
source install/local_setup.bash || return 1

# Cấu hình ROS 2 và Cyclone DDS
export ROS_DOMAIN_ID=0
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export CYCLONEDDS_URI='<CycloneDDS><Domain><Internal><SocketReceiveBufferSize min="default"/></Internal></Domain></CycloneDDS>'

# Load corrected YOLOX and Fine Detector when requested
if [[ "${TLR_ENV_MODE:-baseline}" == "fixed" ]]; then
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
fi
