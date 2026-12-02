"""Independent observer on PX4's GCS link (pymavlink, not MAVSDK).

The observer is part of the judge, so it deliberately shares no code or
library with the companion under test. It also sends a 1 Hz GCS heartbeat,
as a real ground station would.
"""

import json
import math
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pymavlink import mavutil


@dataclass
class Sample:
    t: float
    mode: str
    armed: bool
    x: float
    y: float
    z: float


@dataclass
class Observer:
    address: str = "udpin:127.0.0.1:14550"
    samples: list[Sample] = field(default_factory=list)
    _stop: threading.Event = field(default_factory=threading.Event)
    _mode: str = "?"
    _armed: bool = False
    _pos: tuple[float, float, float] = (math.nan, math.nan, math.nan)

    def start(self) -> None:
        self._conn = mavutil.mavlink_connection(self.address, source_system=255)
        self._thread = threading.Thread(target=self._run, name="observer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    @property
    def latest(self) -> Sample | None:
        return self.samples[-1] if self.samples else None

    def wait_for(self, predicate, timeout_s: float) -> Sample:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            s = self.latest
            if s is not None and predicate(s):
                return s
            time.sleep(0.05)
        raise TimeoutError(f"observer: condition not met in {timeout_s} s (last={self.latest})")

    def dump(self, path: Path) -> None:
        path.write_text("\n".join(json.dumps(asdict(s)) for s in self.samples) + "\n")

    def _run(self) -> None:
        last_hb = 0.0
        while not self._stop.is_set():
            now = time.time()
            if now - last_hb >= 1.0 and self._conn.target_system:
                self._conn.mav.heartbeat_send(
                    mavutil.mavlink.MAV_TYPE_GCS, mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0
                )
                last_hb = now
            msg = self._conn.recv_match(type=["HEARTBEAT", "LOCAL_POSITION_NED"], timeout=0.1)
            if msg is None:
                continue
            if msg.get_type() == "HEARTBEAT":
                if msg.autopilot != mavutil.mavlink.MAV_AUTOPILOT_PX4:
                    continue
                self._conn.target_system = msg.get_srcSystem()
                self._mode = mavutil.mode_string_v10(msg)
                self._armed = bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
            else:
                self._pos = (msg.x, msg.y, msg.z)
            self.samples.append(Sample(now, self._mode, self._armed, *self._pos))
