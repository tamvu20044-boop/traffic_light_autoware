#!/usr/bin/env bash

set -euo pipefail

IMAGE="ghcr.io/autowarefoundation/autoware:universe-devel-cuda-jazzy"
CONTAINER_NAME="traffic_light_dev"

WORKSPACE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Kiểm tra container đã tồn tại hay chưa
if sudo docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then

    STATUS=$(sudo docker inspect \
        --format '{{.State.Status}}' "$CONTAINER_NAME")

    case "$STATUS" in
        running)
            echo "[OK] Container is already running"
            ;;
        exited|created)
            echo "[INFO] Starting existing container..."
            sudo docker start "$CONTAINER_NAME"
            ;;
        *)
            echo "[ERROR] Container status: $STATUS"
            exit 1
            ;;
    esac

else

    echo "[INFO] Creating new container..."

    sudo docker run -d \
        --name "$CONTAINER_NAME" \
        --pull=never \
        --init \
        --runtime=nvidia \
        --gpus all \
        --shm-size=2g \
        -e ROS_DOMAIN_ID=0 \
        -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \
        -e ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET \
        -e CYCLONEDDS_URI='<CycloneDDS><Domain><Internal><SocketReceiveBufferSize min="default"/></Internal></Domain></CycloneDDS>' \
        -v "$WORKSPACE:/workspace/traffic_light_autoware" \
        -w /workspace/traffic_light_autoware \
        "$IMAGE" \
        bash -c "exec sleep infinity"

fi

echo "[OK] Docker container is ready"
