"""PX4 SITL + Gazebo Harmonic in a docker container, one per scenario.

Host networking: PX4 sends its offboard link to 127.0.0.1:14540 (the relay)
and its GCS link to 127.0.0.1:14550 (the observer).
"""

import logging
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

IMAGE = os.environ.get("DRONE_SIM_IMAGE", "drone-sim:px4-v1.17.0")
LOG_DIR_IN_CONTAINER = "/px4/build/px4_sitl_default/rootfs/log"


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=check, capture_output=True, text=True)


@dataclass
class SimContainer:
    name: str
    log_dir: Path
    image: str = IMAGE
    params: dict[str, float] | None = None

    def start(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        _docker("rm", "-f", self.name, check=False)
        _docker(
            "run", "-d", "--rm", "--network", "host", "--name", self.name,
            # host network shares gz-transport discovery: isolate each sim
            "-e", f"GZ_PARTITION={self.name}", "-e", "GZ_IP=127.0.0.1",
            # log to RAM, not the host disk: host I/O stalls cause logger dropouts
            "--tmpfs", f"{LOG_DIR_IN_CONTAINER}:mode=1777,size=512m",
            self.image,
        )  # fmt: skip
        log.info("sim %s started (%s)", self.name, self.image)

    def wait_ready(self, timeout_s: float = 120) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            out = _docker("logs", self.name, check=False)
            text = out.stdout + out.stderr
            if "Startup script returned successfully" in text:
                return
            if out.returncode != 0:
                raise RuntimeError(f"sim container {self.name} died:\n{text[-2000:]}")
            time.sleep(1)
        raise TimeoutError(f"PX4 not ready within {timeout_s} s:\n{self.logs()[-2000:]}")

    def shell(self, command: str) -> None:
        """Run a command in the PX4 shell (e.g. 'param set COM_OF_LOSS_T 1')."""
        _docker("exec", self.name, "bash", "-c",
                f"cd /px4/build/px4_sitl_default && ./bin/px4-{command}")  # fmt: skip

    def logs(self) -> str:
        out = _docker("logs", self.name, check=False)
        return out.stdout + out.stderr

    def stop(self) -> None:
        """Close the ULog, copy the logs out of the container's tmpfs, then stop it."""
        try:
            self.shell("logger stop")
        except subprocess.CalledProcessError as e:
            log.warning("logger stop failed (log may be truncated): %s", e.stderr)
        # docker cp cannot read tmpfs mounts; stream a tar through exec instead
        tar = subprocess.run(
            ["docker", "exec", self.name, "tar", "-C", LOG_DIR_IN_CONTAINER, "-cf", "-", "."],
            capture_output=True, check=False,
        )  # fmt: skip
        if tar.returncode != 0:
            log.error("reading logs from %s failed: %s", self.name, tar.stderr.decode())
        else:
            subprocess.run(["tar", "-C", str(self.log_dir), "-xf", "-", "--no-same-owner"],
                           input=tar.stdout, check=True)  # fmt: skip
        _docker("stop", "-t", "15", self.name, check=False)

    def ulogs(self) -> list[Path]:
        return sorted(self.log_dir.rglob("*.ulg"))
