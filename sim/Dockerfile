# PX4 v1.17.0 SITL + Gazebo Harmonic, headless (CPU-only, CI-friendly).
FROM px4io/px4-dev:v1.17.0

ARG PX4_TAG=v1.17.0
ENV DEBIAN_FRONTEND=noninteractive

WORKDIR /px4
RUN git clone --depth 1 --branch ${PX4_TAG} --recurse-submodules --shallow-submodules \
      https://github.com/PX4/PX4-Autopilot.git .

# PX4's own setup script is the single source of truth for SITL + gz deps.
RUN apt-get update && apt-get install -y --no-install-recommends sudo lsb-release \
 && bash Tools/setup/ubuntu.sh --no-nuttx \
 && rm -rf /var/lib/apt/lists/*

RUN make px4_sitl_default -j"$(nproc)" \
 && rm -rf build/px4_sitl_default/external

COPY entrypoint.sh /entrypoint-sim.sh
# MAVLink (UDP): 14540 offboard API link, 14550 GCS link.
EXPOSE 14540/udp 14550/udp
ENTRYPOINT ["/entrypoint-sim.sh"]
