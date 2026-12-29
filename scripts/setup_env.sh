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
