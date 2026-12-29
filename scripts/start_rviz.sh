#!/usr/bin/env bash

set -euo pipefail

IMAGE="ghcr.io/autowarefoundation/autoware:universe-devel-cuda-jazzy"
WORKSPACE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

mkdir -p "$WORKSPACE/config"

: "${DISPLAY:?DISPLAY is not set}"

HOST_XAUTH="${XAUTHORITY:-$HOME/.Xauthority}"
RVIZ_XAUTH=$(mktemp /tmp/rviz-xauth.XXXXXX)

# Tự động dọn file xác thực khi thoát
trap 'rm -f -- "$RVIZ_XAUTH"' EXIT

# Chuẩn bị xác thực X11
xauth -f "$HOST_XAUTH" nlist "$DISPLAY" | \
  sed 's/^..../ffff/' | \
  xauth -f "$RVIZ_XAUTH" nmerge -

if [[ $(xauth -f "$RVIZ_XAUTH" nlist | wc -l) -eq 0 ]]; then
    echo "[ERROR] Cannot obtain X11 authorization"
    exit 1
fi

echo "[INFO] Starting RViz2..."

sudo docker run --rm \
  --name traffic_light_rviz \
  --pull=never \
  --network container:traffic_light_dev \
  --user "$(id -u):$(id -g)" \
  -e DISPLAY="$DISPLAY" \
  -e XAUTHORITY=/tmp/rviz.xauth \
  -e QT_X11_NO_MITSHM=1 \
  -e LIBGL_ALWAYS_SOFTWARE=1 \
  -e HOME=/tmp \
  -e ROS_DOMAIN_ID=0 \
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \
  -e ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET \
  -e CYCLONEDDS_URI='<CycloneDDS><Domain><Internal><SocketReceiveBufferSize min="default"/></Internal></Domain></CycloneDDS>' \
  -v /tmp/.X11-unix:/tmp/.X11-unix:ro \
  -v "$RVIZ_XAUTH":/tmp/rviz.xauth:ro \
  -v "$WORKSPACE/config:/config" \
  --entrypoint /bin/bash \
  "$IMAGE" \
  -c '
    source /opt/ros/jazzy/setup.bash || exit 1

    if [[ -f /config/traffic_light.rviz ]]; then
        exec rviz2 -d /config/traffic_light.rviz
    else
        exec rviz2
    fi
  '
