#!/usr/bin/env bash

set -eo pipefail

cd /workspace/traffic_light_autoware

echo "===== TLR DEBUG BUILD ====="

source /opt/autoware/setup.bash

export CMAKE_BUILD_PARALLEL_LEVEL=3

echo "[INFO] Building YOLOX and Fine Detector..."

colcon --log-base log_debug build \
    --base-paths src \
    --build-base build_debug \
    --install-base install_debug \
    --packages-select \
        autoware_tensorrt_yolox \
        autoware_traffic_light_fine_detector \
    --executor sequential \
    --event-handlers console_direct+ \
    --cmake-args \
        -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DBUILD_TESTING=OFF \
        -DCUDA_VERBOSE=ON

echo "===== BUILD COMPLETED ====="

source install_debug/local_setup.bash

echo "===== VERIFY PACKAGE PATH ====="

for pkg in autoware_tensorrt_yolox autoware_traffic_light_fine_detector
do
    prefix="$(ros2 pkg prefix "$pkg")"
    echo "$pkg: $prefix"

    if [[ "$prefix" != "$PWD/install_debug/$pkg" ]]; then
        echo "[ERROR] Debug package not selected"
        exit 1
    fi

    if [[ ! -f "$prefix/lib/lib${pkg}.so" ]]; then
        echo "[ERROR] Shared library not found"
        exit 1
    fi
done

echo "[OK] Debug packages are available"
