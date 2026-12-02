import math

import pytest

from dronectl.scene3d import (
    Camera,
    att_ned_frd_to_enu_flu,
    look_at,
    ned_to_enu,
    qrot,
)


def close(a, b, tol=1e-9):
    return all(math.isclose(x, y, abs_tol=tol) for x, y in zip(a, b, strict=True))


def test_ned_position_maps_to_enu():
    from dronectl.scene3d import LANDED_Z_M

    # north 10, east 2, up 5; the model origin sits LANDED_Z_M above its skids
    assert ned_to_enu((10.0, 2.0, -5.0)) == (2.0, 10.0, 5.0 + LANDED_Z_M)


def test_level_vehicle_facing_north_faces_enu_y():
    # identity NED<-FRD: nose north, belly down
    q = att_ned_frd_to_enu_flu((1.0, 0.0, 0.0, 0.0))
    assert close(qrot(q, (1, 0, 0)), (0, 1, 0))  # FLU forward -> ENU north
    assert close(qrot(q, (0, 0, 1)), (0, 0, 1))  # FLU up -> ENU up
    assert close(qrot(q, (0, 1, 0)), (-1, 0, 0))  # FLU left -> ENU west


def test_vehicle_yawed_east_faces_enu_x():
    h = math.sqrt(0.5)
    q = att_ned_frd_to_enu_flu((h, 0.0, 0.0, h))  # +90 deg yaw in NED = east
    assert close(qrot(q, (1, 0, 0)), (1, 0, 0))


@pytest.mark.parametrize("target", [(10, 0, 0), (0, 10, -3), (-4, -4, 2)])
def test_look_at_points_camera_x_axis_at_target(target):
    eye = (0.0, 0.0, 0.0)
    fwd = qrot(look_at(eye, target), (1, 0, 0))
    n = math.dist(eye, target)
    assert close(fwd, tuple(c / n for c in target), 1e-9)


def test_projection_centre_left_and_up():
    cam = Camera(eye=(0, 0, 0), target=(10, 0, 0))
    u, v = cam.project((10, 0, 0))
    assert (u, v) == pytest.approx((800, 450))
    ul, _ = cam.project((10, 1, 0))  # +Y is left of a camera looking along +X
    _, vu = cam.project((10, 0, 1))
    assert ul < 800 and vu < 450
    assert cam.project((-1, 0, 0)) is None


def test_frame_fits_every_point_inside_the_margin():
    from dronectl.scene3d import frame

    pts = [(0, 0, 0), (40, 10, 5), (1, 1, 30), (10, 10, 5)]
    cam = frame(pts, azimuth_deg=-120, elevation_deg=25)
    for p in pts:
        u, v = cam.project(p)
        assert 0.08 * 1600 - 1 <= u <= 0.92 * 1600 + 1
        assert 0.08 * 900 - 1 <= v <= 0.92 * 900 + 1


def test_flat_material_is_linearised_so_the_render_shows_the_design_colour():
    from dronectl.scene3d import material, srgb_to_linear

    m = material("#2B62A6", glow=1)
    r = srgb_to_linear(0x2B / 255)
    assert f"<emissive>{r:.3f}" in m and "<diffuse>0 0 0 1</diffuse>" in m
