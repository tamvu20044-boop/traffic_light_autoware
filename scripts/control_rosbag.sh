#!/usr/bin/env bash

set -e

sudo docker exec traffic_light_dev bash -c '
    source scripts/setup_env.sh || exit 1
    exec python3 scripts/control_rosbag.py "$@"
' _ "$@"
