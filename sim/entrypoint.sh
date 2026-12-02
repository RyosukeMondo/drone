#!/usr/bin/env bash
# Start PX4 SITL with a headless Gazebo Harmonic world.
# Env: PX4_SIM_MODEL (default gz_x500), PX4_GZ_WORLD (default "default").
set -euo pipefail
# Logs land on a host bind mount: keep them deletable by the host user even
# when the container is killed before the harness can chown them.
umask 0000
export HEADLESS=1
export PX4_SIM_MODEL="${PX4_SIM_MODEL:-gz_x500}"
export PX4_GZ_WORLD="${PX4_GZ_WORLD:-default}"
BUILD=/px4/build/px4_sitl_default
# shellcheck disable=SC1091
set +u; source "$BUILD/rootfs/gz_env.sh"; set -u
# Offboard API link -> 127.0.0.1:14540, GCS link -> 127.0.0.1:14550 (host network).
exec "$BUILD/bin/px4" -d -w "$BUILD/rootfs" "$BUILD/etc"
