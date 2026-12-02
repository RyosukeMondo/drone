"""Re-render logged flights in Gazebo: the real x500 model, posed from the ULog.

These are not screenshots of the judged runs (rendering during a run would
load the machine and perturb its timing). The flight is replayed afterwards:
every pose comes from vehicle_local_position / vehicle_attitude, trails are
coloured by the flight mode PX4 logged, and cameras are placed freely.

A figure is one wide view plus close-up insets of each vehicle. The close-ups
are rendered in a second world with thinner trails, so a tube sized to be
visible from 60 m does not swamp a 0.5 m drone.
"""

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from dronectl.companion import PLAN_ALTITUDE_M, PLAN_SIDE_M
from dronectl.report import MODE_COLOR, OTHER, Row
from dronectl.scene3d import (
    LANDED_Z_M,
    Camera,
    Flight,
    box_visual,
    frame,
    load_flight,
    segment_visual,
    sphere_visual,
    static_model,
)
from dronectl.sim import IMAGE

SIM_DIR = Path(__file__).resolve().parents[2] / "sim"
MODELS = "/px4/Tools/simulation/gz/models"
FAULT = "#C2312F"
GROUND, GRID, PLAN, SHADOW = "#F3F5F6", "#B9C4CC", "#6F7E8A", "#DCE2E6"
WIDE_W, WIDE_H, INSET_W, INSET_H = 1360, 766, 664, 420


@dataclass
class Actor:
    model: str  # gazebo model name
    row: Row
    flight: Flight
    t_end: float  # ULog seconds: the trail and the pose stop here

    @property
    def pose(self) -> list[float]:
        return self.flight.pose_at(self.t_end)

    def position(self, t: float | None = None) -> tuple[float, float, float]:
        return tuple(self.flight.pose_at(self.t_end if t is None else t)[:3])


@dataclass
class Inset:
    actor: int  # index into Scene.actors
    label: str
    corner: str  # where the close-up sits on the wide view: tl, tr, bl, br
    azimuth: float = -120.0  # close-up camera direction, degrees (ENU, from +x)
    elevation: float = 20.0
    distance: float = 2.4  # m from the vehicle
    badge: tuple[float, float] = (34, -30)  # letter marker offset from the vehicle, px


@dataclass
class Label:
    text: str
    anchor: tuple[float, float, float]  # world point the label points at
    offset: tuple[float, float]  # label centre relative to the anchor, px


@dataclass
class Scene:
    name: str
    actors: list[Actor]
    wide: Camera
    insets: list[Inset] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)
    extent: tuple[float, float, float, float] = (-10, 25, -10, 25)  # ground grid x0 x1 y0 y1
    trail_r: float = 0.12

    def inset_camera(self, i: Inset) -> Camera:
        p = np.array(self.actors[i.actor].position())
        az, el = np.radians(i.azimuth), np.radians(i.elevation)
        d = i.distance * np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
        return Camera(tuple(p + d), tuple(p), 0.8, INSET_W, INSET_H)


def framed(points: list, azimuth: float, elevation: float, margin: float = 0.1) -> Camera:
    return frame(points, azimuth, elevation, 0.9, WIDE_W, WIDE_H, margin)


# ── world ────────────────────────────────────────────────────────────────────


def trail(actor: Actor, radius: float, step_m: float = 0.2) -> tuple[list[str], list[str]]:
    """Mode-coloured tube along the flown path, and its shadow on the ground."""
    f, r = actor.flight, actor.row
    airborne = np.flatnonzero(f.pos[:, 2] > 0.3)
    if airborne.size == 0:
        return [], []
    keep = [int(airborne[0])]
    for i in range(int(airborne[0]) + 1, len(f.t)):
        if f.t[i] > actor.t_end:
            break
        # keep every mode change, so a segment never spans two modes
        moved = np.linalg.norm(f.pos[i] - f.pos[keep[-1]]) >= step_m
        if moved or r.mode_at(float(f.t[i])) != r.mode_at(float(f.t[keep[-1]])):
            keep.append(i)
    tubes, shadows = [], []
    for k, (i, j) in enumerate(zip(keep, keep[1:], strict=False)):
        mode = r.mode_at(float(f.t[i]))
        if mode == "DISARMED":
            break
        a, b = tuple(f.pos[i]), tuple(f.pos[j])
        tubes.append(segment_visual(f"t{k}", a, b, radius, MODE_COLOR.get(mode, OTHER), glow=1))
        shadow = segment_visual(
            f"s{k}", (a[0], a[1], 0.01), (b[0], b[1], 0.01), radius * 0.6, SHADOW, glow=0.0
        )
        shadows.append(shadow)
    return tubes, shadows


def ground(extent: tuple[float, float, float, float]) -> str:
    x0, x1, y0, y1 = extent
    vis = [box_visual("g", (0, 0, -0.01), (3000, 3000, 0.02), GROUND, glow=0.8)]
    for k, x in enumerate(range(int(x0), int(x1) + 1, 5)):
        vis.append(
            box_visual(f"gx{k}", (x, (y0 + y1) / 2, 0.002), (0.06, y1 - y0, 0.004), GRID, glow=0.3)
        )
    for k, y in enumerate(range(int(y0), int(y1) + 1, 5)):
        vis.append(
            box_visual(f"gy{k}", ((x0 + x1) / 2, y, 0.002), (x1 - x0, 0.06, 0.004), GRID, glow=0.3)
        )
    vis.append(box_visual("home", (0, 0, 0.004), (1.2, 1.2, 0.008), GRID, glow=0.3))
    return static_model("ground", vis)


def plan_square(alt: float, radius: float, side: float = 10.0, dash: float = 0.6) -> str:
    """The planned square, dashed, at flight altitude (north = ENU y, east = x)."""
    corners = [(0, 0), (0, side), (side, side), (side, 0), (0, 0)]
    vis = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:], strict=False):
        for i in range(int(side / (2 * dash))):
            s0, s1 = 2 * i * dash / side, (2 * i + 1) * dash / side
            a = (ax + (bx - ax) * s0, ay + (by - ay) * s0, alt)
            b = (ax + (bx - ax) * s1, ay + (by - ay) * s1, alt)
            vis.append(segment_visual(f"p{len(vis)}", a, b, radius, PLAN, glow=1))
    return static_model("plan", vis)


def fault_marker(actor: Actor, name: str, radius: float) -> str:
    p = actor.position(actor.row.fault_s)
    return static_model(name, [
        sphere_visual("m", p, radius * 2.2, FAULT, glow=1),
        segment_visual("drop", (p[0], p[1], 0.0), (p[0], p[1], p[2]), radius * 0.3, FAULT, glow=1),
    ])  # fmt: skip


def _pose_xml(xyz, q) -> str:
    """SDF pose from position and (w, x, y, z) quaternion."""
    return (
        f'<pose rotation_format="quat_xyzw">{xyz[0]:.3f} {xyz[1]:.3f} {xyz[2]:.3f} '
        f"{q[1]:.6f} {q[2]:.6f} {q[3]:.6f} {q[0]:.6f}</pose>"
    )


def camera_model(name: str, cam: Camera) -> str:
    return (
        f'<model name="{name}"><static>true</static>{_pose_xml(cam.eye, cam.quat)}'
        '<link name="l"><sensor name="camera" type="camera"><update_rate>5</update_rate>'
        f"<always_on>1</always_on><camera><horizontal_fov>{cam.hfov}</horizontal_fov>"
        f"<image><width>{cam.width}</width><height>{cam.height}</height></image>"
        "<clip><near>0.05</near><far>1500</far></clip></camera></sensor></link></model>"
    )


def drone_model(a: Actor) -> str:
    p = a.pose  # x y z qw qx qy qz
    return (
        f"<include><uri>model://x500_base</uri><name>{a.model}</name>"
        f"<static>true</static>{_pose_xml(p[:3], p[3:])}</include>"
    )


WORLD_HEAD = """<?xml version="1.0"?>
<sdf version="1.9"><world name="replay">
<physics type="ode"><max_step_size>0.01</max_step_size>
  <real_time_factor>1</real_time_factor></physics>
<plugin filename="gz-sim-scene-broadcaster-system"
        name="gz::sim::systems::SceneBroadcaster"/>
<plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
  <render_engine>ogre2</render_engine></plugin>
<scene><ambient>0.78 0.79 0.8 1</ambient><background>0.86 0.9 0.93 1</background>
  <grid>false</grid><shadows>true</shadows></scene>
<light type="directional" name="sun"><cast_shadows>true</cast_shadows>
  <diffuse>0.62 0.62 0.6 1</diffuse><specular>0.2 0.2 0.2 1</specular>
  <direction>-0.35 0.45 -0.82</direction></light>
"""


def world_sdf(scene: Scene, cameras: dict[str, Camera], trail_r: float) -> str:
    models = [ground(scene.extent)]
    models.append(plan_square(PLAN_ALTITUDE_M + LANDED_Z_M, trail_r * 0.45, PLAN_SIDE_M))
    for k, a in enumerate(scene.actors):
        tubes, shadows = trail(a, trail_r)
        models += [static_model(f"trail{k}", tubes), static_model(f"shadow{k}", shadows)]
        if a.row.fault_s is not None and a.t_end >= a.row.fault_s:
            models.append(fault_marker(a, f"fault{k}", trail_r))
        models.append(drone_model(a))
    models += [camera_model(n, c) for n, c in cameras.items()]
    return WORLD_HEAD + "".join(models) + "\n</world></sdf>\n"


def render_world(sdf: str, cameras: list[str], job: Path) -> dict[str, Path]:
    """Start Gazebo once in its own network namespace, grab a frame per camera."""
    job.mkdir(parents=True, exist_ok=True)
    (job / "world.sdf").write_text(sdf)
    topics = {c: f"/world/replay/model/{c}/link/l/sensor/camera/image" for c in cameras}
    (job / "job.json").write_text(json.dumps({"world": "/job/world.sdf", "cameras": topics}))
    script = SIM_DIR / "render_shots.py"
    cmd = [
        "docker", "run", "--rm", "--entrypoint", "python3",
        "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
        "-e", f"GZ_SIM_RESOURCE_PATH={MODELS}", "-e", "GZ_IP=127.0.0.1",
        "-v", f"{job.resolve()}:/job", "-v", f"{script}:/render_shots.py:ro",
        IMAGE, "/render_shots.py",
    ]  # fmt: skip
    done = subprocess.run(cmd, timeout=600, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"gazebo render failed ({job}):\n{done.stderr[-2000:]}")
    out = {}
    for c in cameras:
        png = job / f"{c}.png"
        Image.open(job / "out" / f"{c}.ppm").save(png)
        out[c] = png
    return out


def render_scene(scene: Scene, job: Path) -> dict[str, Path]:
    sdf = world_sdf(scene, {"wide": scene.wide}, scene.trail_r)
    shots = render_world(sdf, ["wide"], job / "wide")
    if scene.insets:
        cams = {f"inset{k}": scene.inset_camera(i) for k, i in enumerate(scene.insets)}
        shots |= render_world(world_sdf(scene, cams, 0.025), list(cams), job / "insets")
    return shots


def actor(rows: dict[str, Row], run_dir: Path, name: str, model: str, t_end: float) -> Actor:
    return Actor(model, rows[name], load_flight(run_dir / name / "flight.ulg"), t_end)
