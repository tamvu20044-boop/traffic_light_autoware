#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER="traffic_light_dev"
P="/perception/traffic_light_recognition/traffic_light"

cd "$ROOT"

nodes() {
    sudo docker exec "$CONTAINER" bash -c '
        source scripts/setup_env.sh || exit 1
        timeout 8s ros2 node list --no-daemon
    '
}

start() {
    local RATE="${1:-3}"
    local MODE="${2:---loop}"
    local RUN_DIR
    local TLR_VARIANT="${3:-fixed}"
    if [[ "$MODE" != "--loop" && "$MODE" != "--once" ]]; then
        echo "[ERROR] Use --loop or --once"
        return 1
    fi

    local BAG_NAME
    BAG_NAME="$(python3 scripts/tlr_bags.py resolve "${4:-tlr_town01_20261228}")" || return 1
    echo "[INFO] Rosbag: $BAG_NAME"
    ./docker/run_docker.sh
    sudo docker exec "$CONTAINER" python3 scripts/tlr_bags.py check "$BAG_NAME" || return 1

    # Tránh khởi chạy pipeline trùng lặp
    local CURRENT_NODES
    CURRENT_NODES="$(nodes)" || return 1

    if grep -Eq "traffic_light_recognition|rosbag2_player" \
        <<< "$CURRENT_NODES"; then
        echo "[ERROR] Pipeline or rosbag is already running"
        echo "Run ./tlr.sh stop before starting a new session"
        return 1
    fi

    # Tạo thư mục log riêng cho mỗi lần chạy
    RUN_DIR="logs/run_$(date +%Y%m%d_%H%M%S)_$$"

    mkdir -p "$RUN_DIR"
    printf '%s\n' "$BAG_NAME" > "$RUN_DIR/bag.name"
    ln -sfn "$(basename "$RUN_DIR")" logs/latest

    echo "[INFO] Starting pipeline ($TLR_VARIANT)"
    if [[ "$TLR_VARIANT" == fixed ]] && ! sudo docker exec "$CONTAINER" bash -c '
        TLR_ENV_MODE=fixed source scripts/setup_env.sh || exit 1
        for name in tensorrt_yolox tensorrt_yolox_gpu_preprocess traffic_light_fine_detector; do
            pkg=autoware_${name%_gpu_preprocess}
            test -r "install_debug/$pkg/lib/libautoware_$name.so" || exit 1
        done
    '; then
        echo "[ERROR] Check overlay. Rebuild with: sudo docker exec traffic_light_dev bash scripts/build.sh"
        return 1
    fi

    sudo docker exec -d "$CONTAINER" bash -c '
        exec bash scripts/start_pipeline.sh "$2" > "$1" 2>&1
    ' _ "$RUN_DIR/pipeline.log" "$TLR_VARIANT"

    echo "[INFO] Waiting for pipeline initialization..."

    local READY=0
    local DEADLINE=$((SECONDS + 120))

    while (( SECONDS < DEADLINE )); do

        CURRENT_NODES="$(nodes)" || {
            sleep 2
            continue
        }

        if grep -Fxq "$P/detection/traffic_light_map_based_detector" <<< "$CURRENT_NODES" &&
           grep -Fxq "$P/detection/traffic_light_fine_detector" <<< "$CURRENT_NODES" &&
           grep -Fxq "$P/classification/car_traffic_light_classifier" <<< "$CURRENT_NODES" &&
           grep -Fxq "$P/classification/pedestrian_traffic_light_classifier" <<< "$CURRENT_NODES" &&
           grep -Fxq "$P/traffic_light_category_merger" <<< "$CURRENT_NODES" &&
           grep -Fxq "$P/traffic_light_image_decompressor" <<< "$CURRENT_NODES" &&
           grep -Fxq "$P/traffic_light_roi_visualizer" <<< "$CURRENT_NODES"; then

            READY=1
            break
        fi

        sleep 2
    done

    if [[ "$READY" -ne 1 ]]; then
        echo "[ERROR] Pipeline initialization timeout"
        echo "Check log: $RUN_DIR/pipeline.log"
        return 1
    fi

    echo "[OK] Pipeline nodes are ready"
    if ! sudo docker exec "$CONTAINER" bash -c '
        root=/opt/autoware
        if [[ "$1" == fixed ]]; then root="$PWD/install_debug"; fi
        echo "Selected mode: $1"
        for maps in /proc/[0-9]*/maps; do
            grep -Fq "/libautoware_traffic_light_fine_detector.so" "$maps" 2>/dev/null || continue
            echo "$maps"
            for name in tensorrt_yolox tensorrt_yolox_gpu_preprocess traffic_light_fine_detector; do
                pkg=autoware_${name%_gpu_preprocess}
                lib=libautoware_$name.so
                actual=$(grep -F "/$lib" "$maps" | tr -s " " | cut -d " " -f6- | sort -u)
                echo "$lib -> $actual"
                [[ "$actual" == "$root/$pkg/lib/$lib" ]] || exit 1
            done
            exit 0
        done
        exit 1
    ' _ "$TLR_VARIANT" | tee "$RUN_DIR/libraries.log"; then
        echo "[ERROR] Cannot verify loaded libraries. Bag not started. Run ./tlr.sh stop"
        return 1
    fi
    echo "[INFO] Initializing Map, Route and Rosbag..."

    local BAG_ARGS=("$RATE" "$MODE" "$BAG_NAME")

    sudo docker exec -d "$CONTAINER" bash -c '
        LOG_FILE="$1"
        shift
        exec bash scripts/play_rosbag.sh "$@" > "$LOG_FILE" 2>&1
    ' _ "$RUN_DIR/bag.log" "${BAG_ARGS[@]}"

    echo "[INFO] Waiting for simulation clock..."

    if ! sudo docker exec "$CONTAINER" bash -c '
        source scripts/setup_env.sh || exit 1
        timeout 90s ros2 topic echo /clock --once
    '; then
        echo "[ERROR] No simulation clock received"
        echo "Check log: $RUN_DIR/bag.log"
        return 1
    fi

    echo "[OK] Pipeline and rosbag are running"
    echo "[INFO] Logs: $RUN_DIR"
}

stop() {
    local FAILED=0

    echo "[INFO] Stopping ROS bag and TLR pipeline..."

    if sudo docker container inspect "$CONTAINER" >/dev/null 2>&1; then
        sudo docker stop -t 15 "$CONTAINER" || FAILED=1
    fi

    echo "[INFO] Stopping RViz2..."

    if sudo docker container inspect traffic_light_rviz >/dev/null 2>&1; then
        sudo docker stop -t 10 traffic_light_rviz || FAILED=1
    fi

    echo "[INFO] Docker status:"
    sudo docker ps -a

    if [[ "$FAILED" -eq 0 ]]; then
        echo "[OK] System stopped successfully"
    else
        echo "[ERROR] Failed to stop the system completely"
        return 1
    fi
}

status() {
    sudo docker ps -a --filter name=traffic_light

    if [[ "$(sudo docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null)" == "true" ]]; then
        nodes
    fi
}

COMMAND="${1:-help}"

if [[ $# -gt 0 ]]; then
    shift
fi

case "$COMMAND" in

    baseline)
        start "${1:-3}" "${2:---loop}" baseline "${3:-}"
        ;;

    start)
        start "${1:-3}" "${2:---loop}" fixed "${3:-}"
        ;;

    bags)
        python3 scripts/tlr_bags.py list
        ;;

    demo)
        start 3 --loop fixed "${1:-}"
        ./scripts/start_rviz.sh
        ;;

    stop)
        stop
        ;;

    status)
        status
        ;;

    viz)
        ./scripts/start_rviz.sh
        ;;

    logs)
        case "${1:-pipeline}" in
            pipeline|bag)
                tail -n 50 -F "logs/latest/${1:-pipeline}.log"
                ;;
            *)
                echo "Use: ./tlr.sh logs pipeline|bag"
                exit 1
                ;;
        esac
        ;;

    bag)
        ./scripts/control_rosbag.sh "$@"
        ;;

    *)
        echo "Traffic Light Recognition Manager"
        echo "./tlr.sh bags"
        echo "./tlr.sh demo [bag]"
        echo "./tlr.sh baseline [rate] [--loop|--once] [bag]"
        echo "./tlr.sh start [rate] [--loop|--once] [bag]"
        echo "./tlr.sh stop"
        echo "./tlr.sh status"
        echo "./tlr.sh viz"
        echo "./tlr.sh logs pipeline|bag"
        echo "./tlr.sh bag pause|resume|rate|seek|restart|step|status"
        ;;
esac

