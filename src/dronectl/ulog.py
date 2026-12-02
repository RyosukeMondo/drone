"""Extract the facts a reviewer would check from a PX4 ULog.

The observer judges in wall-clock time over MAVLink; this module re-derives
the same story from the autopilot's own log, which is the primary record:
when did the setpoint stream stop, when did PX4 leave OFFBOARD, where did
the vehicle go, and were the estimator and vibration healthy throughout.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pyulog import ULog

from dronectl.verdict import Sample

# vehicle_status.nav_state (PX4 msg/VehicleStatus.msg, v1.17)
NAV_STATE = {
    0: "MANUAL", 1: "ALTCTL", 2: "POSCTL", 3: "AUTO_MISSION", 4: "AUTO_LOITER",
    5: "AUTO_RTL", 10: "ACRO", 12: "DESCEND", 13: "TERMINATION", 14: "OFFBOARD",
    15: "STAB", 17: "AUTO_TAKEOFF", 18: "AUTO_LAND", 19: "AUTO_FOLLOW_TARGET",
    20: "AUTO_PRECLAND", 21: "ORBIT", 22: "AUTO_VTOL_TAKEOFF",
}  # fmt: skip
OFFBOARD = 14
ARMING_STATE_ARMED = 2


@dataclass
class Track:
    t: np.ndarray  # seconds since log start
    x: np.ndarray  # north, m
    y: np.ndarray  # east, m
    z: np.ndarray  # down, m


@dataclass
class FlightFacts:
    path: Path
    track: Track
    modes: list[tuple[float, str]]  # (t_s, nav_state name) at each change
    armed: list[tuple[float, bool]]  # (t_s, armed) at each change
    setpoint_t: np.ndarray  # timestamps of trajectory_setpoint messages
    offboard_exit_s: float | None  # first time nav_state left OFFBOARD
    last_setpoint_before_exit_s: float | None
    max_setpoint_gap_s: float  # largest gap in the stream while in OFFBOARD
    vibration_max: float | None  # accel_vibration_metric, m/s^2
    innovation_ratio_max: float | None  # estimator_status test ratios (pass < 1)
    signal_lost_s: float | None  # failsafe_flags.offboard_control_signal_lost rising edge
    params: dict[str, float]  # failsafe-relevant parameters at boot

    @property
    def offboard_entered_s(self) -> float | None:
        return next((t for t, m in self.modes if m == "OFFBOARD"), None)

    def mode_at(self, t: float) -> str:
        return _state_at(self.modes, t)

    def armed_at(self, t: float) -> bool:
        return _state_at(self.armed, t)

    def samples(self) -> list[Sample]:
        """Track samples labelled with mode and arming state, for the judge."""
        tr = self.track
        return [
            Sample(float(t), self.mode_at(t), self.armed_at(t), float(x), float(y), float(z))
            for t, x, y, z in zip(tr.t, tr.x, tr.y, tr.z, strict=True)
        ]

    def fault_time(self, offboard_started_wall: float, fault_wall: float) -> float | None:
        """Map a wall-clock fault instant into ULog time via the OFFBOARD entry,
        which both clocks record (companion event vs. vehicle_status)."""
        if self.offboard_entered_s is None:
            return None
        return self.offboard_entered_s + (fault_wall - offboard_started_wall)


def _state_at(changes, t):
    current = changes[0][1]
    for ts, value in changes:
        if ts > t:
            break
        current = value
    return current


FAILSAFE_PARAMS = ("COM_OF_LOSS_T", "COM_OBL_RC_ACT", "COM_FAIL_ACT_T", "NAV_DLL_ACT",
                   "NAV_RCL_ACT", "COM_RC_IN_MODE")  # fmt: skip


def _topic(ulog: ULog, name: str, multi_id: int = 0):
    for d in ulog.data_list:
        if d.name == name and d.multi_id == multi_id:
            return d.data
    return None


def load(path: Path) -> FlightFacts:
    ulog = ULog(str(path))
    t0 = ulog.start_timestamp

    def sec(ts):
        return (np.asarray(ts, dtype=np.int64) - t0) / 1e6

    lp = _topic(ulog, "vehicle_local_position")
    if lp is None:
        raise ValueError(f"{path}: no vehicle_local_position topic")
    track = Track(sec(lp["timestamp"]), lp["x"], lp["y"], lp["z"])

    vs = _topic(ulog, "vehicle_status")
    modes: list[tuple[float, str]] = []
    for t, n in zip(sec(vs["timestamp"]), vs["nav_state"], strict=True):
        name = NAV_STATE.get(int(n), f"NAV_{int(n)}")
        if not modes or modes[-1][1] != name:
            modes.append((float(t), name))

    armed: list[tuple[float, bool]] = []
    for t, a in zip(sec(vs["timestamp"]), vs["arming_state"], strict=True):
        value = int(a) == ARMING_STATE_ARMED
        if not armed or armed[-1][1] != value:
            armed.append((float(t), value))

    sp = _topic(ulog, "trajectory_setpoint")
    setpoint_t = sec(sp["timestamp"]) if sp is not None else np.array([])

    entered = next((t for t, m in modes if m == "OFFBOARD"), None)
    exit_s = None
    if entered is not None:
        exit_s = next((t for t, m in modes if t > entered and m != "OFFBOARD"), None)

    last_sp = None
    if exit_s is not None and setpoint_t.size:
        before = setpoint_t[setpoint_t <= exit_s]
        last_sp = float(before[-1]) if before.size else None

    gap = 0.0
    if entered is not None and setpoint_t.size > 1:
        end = exit_s if exit_s is not None else setpoint_t[-1]
        window = setpoint_t[(setpoint_t >= entered) & (setpoint_t <= end)]
        if window.size > 1:
            gap = float(np.max(np.diff(window)))
        if exit_s is not None and last_sp is not None:
            gap = max(gap, exit_s - last_sp)

    imu = _topic(ulog, "vehicle_imu_status")
    vib = float(np.max(imu["accel_vibration_metric"])) if imu is not None else None

    est = _topic(ulog, "estimator_status")
    ratio = None
    if est is not None:
        keys = [k for k in ("vel_test_ratio", "pos_test_ratio", "hgt_test_ratio") if k in est]
        if keys:
            ratio = float(max(np.nanmax(est[k]) for k in keys))

    lost_s = None
    ff = _topic(ulog, "failsafe_flags")
    if ff is not None and entered is not None:
        t_ff = sec(ff["timestamp"])
        hits = t_ff[(t_ff > entered) & (np.asarray(ff["offboard_control_signal_lost"]) == 1)]
        lost_s = float(hits[0]) if hits.size else None

    init = ulog.initial_parameters
    params = {k: init[k] for k in FAILSAFE_PARAMS if k in init}
    return FlightFacts(
        path, track, modes, armed, setpoint_t, exit_s, last_sp, gap, vib, ratio, lost_s, params,
    )  # fmt: skip
