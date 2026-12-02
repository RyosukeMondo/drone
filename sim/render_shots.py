"""Render one frame per camera of a replay world (runs inside the sim image).

Input  /job/job.json  {"world": "/job/world.sdf", "cameras": {"wide": "<image topic>", ...}}
Output /job/out/<camera>.ppm  (raw RGB, converted to PNG on the host)

Everything (drones, trails, cameras) is placed in the world file itself:
set_pose on a static model does not move its sensor. Only the standard
library and Gazebo's own Python bindings are used.
"""

import json
import subprocess
import sys
import threading
from pathlib import Path

from gz.msgs10.image_pb2 import Image
from gz.transport13 import Node

JOB = Path("/job")
SETTLE_FRAMES = 3  # first frames can be taken before every visual is loaded
TIMEOUT_S = 120.0


class Frames:
    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.count = 0
        self.last: Image | None = None

    def on_image(self, msg: Image) -> None:
        with self.cond:
            self.last, self.count = msg, self.count + 1
            self.cond.notify_all()

    def wait(self, n: int) -> Image:
        with self.cond:
            if not self.cond.wait_for(lambda: self.count >= n, timeout=TIMEOUT_S):
                raise TimeoutError(f"only {self.count} camera images within {TIMEOUT_S} s")
            return self.last


def write_ppm(msg: Image, path: Path) -> None:
    if msg.step != msg.width * 3:
        raise ValueError(f"expected packed RGB8, got step {msg.step} for width {msg.width}")
    path.write_bytes(f"P6 {msg.width} {msg.height} 255\n".encode() + msg.data)


def main() -> int:
    job = json.loads((JOB / "job.json").read_text())
    out = JOB / "out"
    out.mkdir(exist_ok=True)
    server = subprocess.Popen(
        ["gz", "sim", "-s", "-r", "--headless-rendering", job["world"], "-v", "1"],
        stdout=subprocess.DEVNULL, stderr=(JOB / "gz.log").open("w"),
    )  # fmt: skip
    try:
        node = Node()
        frames = {name: Frames() for name in job["cameras"]}
        for name, topic in job["cameras"].items():
            if not node.subscribe(Image, topic, frames[name].on_image):
                raise RuntimeError(f"cannot subscribe to {topic}")
        for name, f in frames.items():
            write_ppm(f.wait(SETTLE_FRAMES), out / f"{name}.ppm")
            print(json.dumps({"camera": name}), flush=True)
    finally:
        server.terminate()
        server.wait(timeout=10)
    return 0


if __name__ == "__main__":
    sys.exit(main())
