#!/usr/bin/env bash

set -eo pipefail

cd /workspace/traffic_light_autoware

source scripts/setup_env.sh

SRC=src/autoware_universe/perception/autoware_tensorrt_yolox

BASE=/opt/autoware/autoware_tensorrt_yolox/lib

LOCAL=$PWD/install_debug/autoware_tensorrt_yolox/lib

OUT=results/bilinear_investigation

mkdir -p "$OUT"

LIB=libautoware_tensorrt_yolox_gpu_preprocess.so

echo "===== COMPILING GPU UNIT TEST ====="

g++ -std=c++17 -O2 \
    "$SRC/test/test_preprocess.cpp" \
    -I"$SRC/include" \
    -I/usr/local/cuda/include \
    -L"$BASE" \
    -L/usr/local/cuda/lib64 \
    -lautoware_tensorrt_yolox_gpu_preprocess \
    -lcudart \
    -lgtest_main \
    -lgtest \
    -pthread \
    -o /tmp/test_tlr_preprocess

echo "[OK] Compilation completed"

run_test() {
    local name="$1"
    local dir="$2"
    local rc=0

    echo
    echo "===== $name ====="

    local paths="$dir:/usr/local/cuda/lib64:${LD_LIBRARY_PATH:-}"

    env -u LD_PRELOAD LD_LIBRARY_PATH="$paths" \
        ldd /tmp/test_tlr_preprocess \
        | grep -E "gpu_preprocess|not found"

    env -u LD_PRELOAD LD_LIBRARY_PATH="$paths" \
        /tmp/test_tlr_preprocess \
        --gtest_color=no \
        --gtest_output="xml:$OUT/${name}.xml" \
        2>&1 | tee "$OUT/${name}.log" || rc=$?

    echo "Exit code: $rc"
}

run_test T1_DOCKER "$BASE"

run_test T2_LOCAL "$LOCAL"

echo
echo "===== TEST EXECUTION COMPLETED ====="
