# PX4 v1.17.0 SITL + Gazebo Harmonic, headless (CPU-only, CI-friendly).
FROM px4io/px4-dev:v1.17.0

ARG PX4_TAG=v1.17.0
ENV DEBIAN_FRONTEND=noninteractive

RUN curl -fsSL https://packages.osrfoundation.org/gazebo.gpg -o /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg \
 && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable noble main" \
      > /etc/apt/sources.list.d/gazebo-stable.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends gz-harmonic \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /px4
RUN git clone --depth 1 --branch ${PX4_TAG} --recurse-submodules --shallow-submodules \
      https://github.com/PX4/PX4-Autopilot.git . \
 && make px4_sitl_default -j"$(nproc)" \
 && rm -rf .git build/px4_sitl_default/external

COPY entrypoint.sh /entrypoint-sim.sh
# MAVLink: 14540 offboard API link, 14550 GCS link (UDP).
EXPOSE 14540/udp 14550/udp
ENTRYPOINT ["/entrypoint-sim.sh"]
