from pathlib import Path

import pytest

from dronectl.figures import build_figures

RUN = Path("runs/final-1")


@pytest.mark.skipif(not (RUN / "frozen_hardened" / "flight.ulg").exists(), reason="no run data")
def test_build_figures_writes_every_png(tmp_path):
    paths = build_figures([RUN], tmp_path)
    assert {p.stem for p in paths} == {
        "architecture", "failsafe_decision", "timeline_silent", "timeline_reentry",
        "timeline_takeover", "sequence_frozen", "matrix",
    }  # fmt: skip
    assert all(p.stat().st_size > 10_000 for p in paths)
