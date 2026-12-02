#!/usr/bin/env bash
# Start PX4 SITL with a headless Gazebo Harmonic world.
# Env: PX4_SIM_MODEL (default gz_x500), PX4_GZ_WORLD (default default),
#      MAVLINK_TARGET_IP (where to send the offboard link; default host gateway).
set -euo pipefail
export HEADLESS=1
export PX4_SIM_MODEL="${PX4_SIM_MODEL:-gz_x500}"
export PX4_GZ_WORLD="${PX4_GZ_WORLD:-default}"
cd /px4/build/px4_sitl_default
# PX4 sends the onboard (offboard API) link to localhost:14540 by default;
# with host networking the app on the host receives it directly.
exec ./bin/px4 -w ./rootfs ./etc
