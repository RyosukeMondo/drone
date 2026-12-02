"""Geometry for the Gazebo re-render: frames, poses from the ULog, the world SDF.

PX4 logs position in NED and attitude as a NED<-FRD quaternion; Gazebo is
ENU with FLU bodies. Everything here is pure (no docker, no gz) so it is
unit-tested on its own.
"""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pyulog import ULog

Quat = tuple[float, float, float, float]  # w, x, y, z
Vec = tuple[float, float, float]

_S = math.sqrt(0.5)
Q_ENU_NED: Quat = (0.0, _S, _S, 0.0)  # rotates NED vectors into ENU
Q_FRD_FLU: Quat = (0.0, 1.0, 0.0, 0.0)  # body FLU -> FRD (its own inverse)
LANDED_Z_M = 0.227  # x500_base origin above its skids: collision at z=-0.2195, 0.015 thick


def qmul(a: Quat, b: Quat) -> Quat:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)  # fmt: skip


def qrot(q: Quat, v: Vec) -> Vec:
    w, x, y, z = qmul(qmul(q, (0.0, *v)), (q[0], -q[1], -q[2], -q[3]))
    return (x, y, z)


def ned_to_enu(p: Vec) -> Vec:
    return (p[1], p[0], -p[2] + LANDED_Z_M)


def att_ned_frd_to_enu_flu(q: Quat) -> Quat:
    return qmul(qmul(Q_ENU_NED, q), Q_FRD_FLU)


def look_at(eye: Vec, target: Vec) -> Quat:
    """Gazebo camera orientation (looks along +X, Z up) from eye to target."""
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    yaw = math.atan2(dy, dx)
    pitch = math.atan2(-dz, math.hypot(dx, dy))  # positive pitch looks down
    cy, sy, cp, sp = math.cos(yaw / 2), math.sin(yaw / 2), math.cos(pitch / 2), math.sin(pitch / 2)
    return (cy * cp, -sy * sp, cy * sp, sy * cp)  # Rz(yaw) * Ry(pitch)


@dataclass(frozen=True)
class Camera:
    eye: Vec
    target: Vec
    hfov: float = 0.9
    width: int = 1600
    height: int = 900

    @property
    def quat(self) -> Quat:
        return look_at(self.eye, self.target)

    def project(self, p: Vec) -> tuple[float, float] | None:
        """Pixel (u, v) of a world point, or None if it is behind the camera."""
        q = self.quat
        rel = tuple(p[i] - self.eye[i] for i in range(3))
        fwd, left, up = qrot((q[0], -q[1], -q[2], -q[3]), rel)
        if fwd <= 0.01:
            return None
        f = (self.width / 2) / math.tan(self.hfov / 2)
        return (self.width / 2 - f * left / fwd, self.height / 2 - f * up / fwd)


def frame(points: list[Vec], azimuth_deg: float, elevation_deg: float, hfov: float = 0.9,
          width: int = 1600, height: int = 900, margin: float = 0.08) -> Camera:  # fmt: skip
    """Camera looking from the given direction at the points' bounding-box
    centre, pulled back until every point lies inside the frame margin."""
    pts = np.asarray(points, dtype=float)
    centre = (pts.min(axis=0) + pts.max(axis=0)) / 2
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    direction = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    lo_px = (width * margin, height * margin)
    hi_px = (width * (1 - margin), height * (1 - margin))

    def fits(d: float) -> bool:
        cam = Camera(tuple(centre + d * direction), tuple(centre), hfov, width, height)
        for p in pts:
            uv = cam.project(tuple(p))
            if uv is None or not (lo_px[0] <= uv[0] <= hi_px[0] and lo_px[1] <= uv[1] <= hi_px[1]):
                return False
        return True

    lo, hi = 0.5, 2000.0
    if not fits(hi):
        raise ValueError("points cannot be framed from this direction")
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if fits(mid) else (mid, hi)
    return Camera(tuple(centre + hi * direction), tuple(centre), hfov, width, height)


@dataclass
class Flight:
    """Position (ENU) and attitude (ENU<-FLU) over ULog time."""

    t: np.ndarray
    pos: np.ndarray  # (n, 3) ENU
    att_t: np.ndarray
    att: np.ndarray  # (m, 4) w x y z, ENU<-FLU

    def pose_at(self, t: float) -> list[float]:
        p = [float(np.interp(t, self.t, self.pos[:, i])) for i in range(3)]
        q = self.att[min(int(np.searchsorted(self.att_t, t)), len(self.att_t) - 1)]
        return [*p, *map(float, q)]


def load_flight(ulg: Path) -> Flight:
    u = ULog(str(ulg), ["vehicle_local_position", "vehicle_attitude"])
    topics = {d.name: d.data for d in u.data_list if d.multi_id == 0}
    lp, va = topics["vehicle_local_position"], topics["vehicle_attitude"]
    t0 = u.start_timestamp

    def sec(ts) -> np.ndarray:  # int64: samples may precede start_timestamp (uint64 wraps)
        return (np.asarray(ts, dtype=np.int64) - t0) / 1e6

    t = sec(lp["timestamp"])
    pos = np.array([ned_to_enu((x, y, z)) for x, y, z in zip(lp["x"], lp["y"], lp["z"],
                                                              strict=True)])  # fmt: skip
    q = np.stack([va[f"q[{i}]"] for i in range(4)], axis=1)
    att = np.array([att_ned_frd_to_enu_flu(tuple(r)) for r in q])
    return Flight(t, pos, sec(va["timestamp"]), att)


def hex_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def material(hex_color: str, glow: float = 0.35) -> str:
    """Lit material; glow >= 1 means flat: the exact colour, no shading (data overlays).
    Ogre2 treats material colours as linear and gamma-encodes its output, so the
    sRGB design colour is linearised here (measured: #2B62A6 rendered as #72A6D3
    before this)."""
    r, g, b = (srgb_to_linear(c) for c in hex_rgb(hex_color))
    rgb = f"{r:.3f} {g:.3f} {b:.3f} 1"
    if glow >= 1:
        return (
            "<material><ambient>0 0 0 1</ambient><diffuse>0 0 0 1</diffuse>"
            f"<specular>0 0 0 1</specular><emissive>{rgb}</emissive></material>"
        )
    e = f"{r * glow:.3f} {g * glow:.3f} {b * glow:.3f} 1"
    return (
        f"<material><ambient>{rgb}</ambient><diffuse>{rgb}</diffuse>"
        f"<emissive>{e}</emissive></material>"
    )


def segment_visual(
    name: str, a: Vec, b: Vec, radius: float, color: str, glow: float = 0.35
) -> str:  # fmt: skip
    """A cylinder from a to b (SDF cylinders run along their local Z)."""
    d = np.subtract(b, a)
    length = float(np.linalg.norm(d))
    mid = np.add(a, b) / 2
    z = np.array([0.0, 0.0, 1.0])
    u = d / length
    axis = np.cross(z, u)
    s = float(np.linalg.norm(axis))
    if s < 1e-9:
        q = (1.0, 0.0, 0.0, 0.0) if u[2] > 0 else (0.0, 1.0, 0.0, 0.0)
    else:
        ang = math.atan2(s, float(np.dot(z, u)))
        ax = axis / s * math.sin(ang / 2)
        q = (math.cos(ang / 2), *map(float, ax))
    pose = f"{mid[0]:.3f} {mid[1]:.3f} {mid[2]:.3f} {q[1]:.5f} {q[2]:.5f} {q[3]:.5f} {q[0]:.5f}"
    return (
        f'<visual name="{name}"><pose rotation_format="quat_xyzw">{pose}</pose>'
        f"<geometry><cylinder><radius>{radius}</radius><length>{length:.3f}</length>"
        f"</cylinder></geometry>{material(color, glow)}<cast_shadows>false</cast_shadows></visual>"
    )


def sphere_visual(name: str, p: Vec, radius: float, color: str, glow: float = 0.35) -> str:
    return (
        f'<visual name="{name}"><pose>{p[0]:.3f} {p[1]:.3f} {p[2]:.3f} 0 0 0</pose>'
        f"<geometry><sphere><radius>{radius}</radius></sphere></geometry>"
        f"{material(color, glow)}</visual>"
    )


def box_visual(name: str, center: Vec, size: Vec, color: str, yaw: float = 0.0,
               glow: float = 0.0) -> str:  # fmt: skip
    return (
        f'<visual name="{name}"><pose>{center[0]:.3f} {center[1]:.3f} {center[2]:.3f} '
        f"0 0 {yaw:.4f}</pose><geometry><box><size>{size[0]:.3f} {size[1]:.3f} "
        f"{size[2]:.3f}</size></box></geometry>{material(color, glow)}"
        "<cast_shadows>false</cast_shadows></visual>"
    )


def static_model(name: str, visuals: list[str]) -> str:
    return (
        f'<model name="{name}"><static>true</static><link name="l">'
        + "".join(visuals)
        + "</link></model>"
    )
