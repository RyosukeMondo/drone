"""Independent observer on PX4's GCS link (pymavlink, not MAVSDK).

The observer is part of the judge, so it deliberately shares no code or
library with the companion under test. It also sends a 1 Hz GCS heartbeat,
as a real ground station would.
"""

import json
import math
import queue
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pymavlink import mavutil

from dronectl.verdict import Sample

PX4_MAIN_AUTO, PX4_SUB_AUTO_LAND = 4, 6

# pymavlink drops PX4's AUTO_ prefix; judge both sources in PX4's own names
_PYMAVLINK_TO_PX4 = {"LOITER": "AUTO_LOITER", "RTL": "AUTO_RTL", "LAND": "AUTO_LAND",
                     "TAKEOFF": "AUTO_TAKEOFF", "MISSION": "AUTO_MISSION"}  # fmt: skip


def px4_mode_name(pymavlink_mode: str) -> str:
    """PX4 nav_state name (as in the ULog) for a pymavlink mode string."""
    return _PYMAVLINK_TO_PX4.get(pymavlink_mode, pymavlink_mode)


@dataclass
class Observer:
    address: str = "udpin:127.0.0.1:14550"
    vehicle_system_id: int = 1  # pinned: ignore any other MAVLink system on the host
    samples: list[Sample] = field(default_factory=list)
    _stop: threading.Event = field(default_factory=threading.Event)
    _mode: str = "?"
    _armed: bool = False
    _pos: tuple[float, float, float] = (math.nan, math.nan, math.nan)
    _outbox: queue.Queue = field(default_factory=queue.Queue)

    def start(self) -> None:
        self._conn = mavutil.mavlink_connection(self.address, source_system=255)
        self._thread = threading.Thread(target=self._run, name="observer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    def command_land(self) -> None:
        """Act as the ground station: switch the vehicle to Land (sent from the
        observer thread, so pymavlink is never used concurrently)."""
        self._outbox.put("land")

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
            while not self._outbox.empty() and self._conn.target_system:
                self._outbox.get_nowait()
                self._conn.mav.command_long_send(
                    self.vehicle_system_id, 1, mavutil.mavlink.MAV_CMD_DO_SET_MODE, 0,
                    mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
                    PX4_MAIN_AUTO, PX4_SUB_AUTO_LAND, 0, 0, 0, 0,
                )  # fmt: skip
            msg = self._conn.recv_match(type=["HEARTBEAT", "LOCAL_POSITION_NED"], timeout=0.05)
            if msg is None or msg.get_srcSystem() != self.vehicle_system_id:
                continue
            if msg.get_type() == "HEARTBEAT":
                if msg.autopilot != mavutil.mavlink.MAV_AUTOPILOT_PX4:
                    continue
                self._conn.target_system = msg.get_srcSystem()
                self._mode = px4_mode_name(mavutil.mode_string_v10(msg))
                self._armed = bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
            else:
                self._pos = (msg.x, msg.y, msg.z)
            self.samples.append(Sample(now, self._mode, self._armed, *self._pos))
