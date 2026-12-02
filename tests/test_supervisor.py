"""The supervisor must kill a companion whose loop stops, however it stops,
and must leave alone one that keeps kicking or finishes on purpose."""

import subprocess
import sys
import textwrap
import time

KICKER = textwrap.dedent("""
    import ctypes, os, sys, time
    fd = int(os.environ["DRONECTL_KICK_FD"])
    mode = sys.argv[1]
    for _ in range(10):
        os.write(fd, b"K")
        time.sleep(0.02)
    if mode == "gil":
        ctypes.PyDLL(None).sleep(30)   # holds the GIL: no Python thread can run
    elif mode == "sleep":
        time.sleep(30)
    elif mode == "finish":
        os.write(fd, b"S")
        time.sleep(0.6)                 # quiet, but disarmed on purpose
    print("survived", flush=True)
""")


def run(mode: str, timeout_s: float = 0.25):
    t0 = time.monotonic()
    out = subprocess.run(
        [sys.executable, "-m", "dronectl.supervisor", "--timeout-s", str(timeout_s), "--",
         sys.executable, "-c", KICKER, mode],
        capture_output=True, text=True, timeout=20,
    )  # fmt: skip
    return out, time.monotonic() - t0


def test_kills_a_gil_holding_hang_quickly():
    out, elapsed = run("gil")
    assert "watchdog_trip" in out.stdout
    assert "survived" not in out.stdout
    assert elapsed < 3, f"took {elapsed:.2f} s"


def test_kills_a_sleeping_hang():
    out, _ = run("sleep")
    assert "watchdog_trip" in out.stdout


def test_does_not_kill_a_loop_that_ended_on_purpose():
    out, _ = run("finish")
    assert "watchdog_trip" not in out.stdout
    assert "survived" in out.stdout
    assert out.returncode == 0
