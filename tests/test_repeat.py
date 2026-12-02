import json

from dronectl.repeat import spread


def write(run, name, **v):
    d = run / name
    d.mkdir(parents=True)
    base = {"fault_t": 1.0, "detect_s": 1.0, "excursion_m": 1.0, "safe": True,
            "reentered_offboard": False}  # fmt: skip
    (d / "verdict.json").write_text(json.dumps(base | v))


def test_spread_counts_expectation_and_ranges(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write(a, "process_kill", detect_s=0.97, excursion_m=3.8)
    write(b, "process_kill", detect_s=1.02, excursion_m=4.1)
    write(a, "frozen", detect_s=None, excursion_m=50, safe=False)
    write(b, "frozen", detect_s=None, excursion_m=49, safe=True)  # an unexpected pass
    rows = {s.scenario: s for s in spread([a, b])}
    assert rows["process_kill"].met == 2
    assert rows["process_kill"].detect_s == (0.97, 1.02)
    assert rows["frozen"].met == 1
    assert rows["frozen"].detect_s is None
    assert rows["frozen"].drift_m == (49, 50)
