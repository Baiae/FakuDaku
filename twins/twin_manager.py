"""
twins/twin_manager.py
Lifecycle manager for Digital Twin mock servers.

Manages starting, stopping, and resetting fixture state between
feedback loop iterations. Used by feedback_controller.py.

Architecture:
    - Starts fixture_mock.py as a subprocess on port 8001
    - Health-checks the /admin/state endpoint before returning
    - purge() calls /admin/reset to clear all fixtures between iterations
    - stop() terminates the subprocess

Usage:
    from twins.twin_manager import TwinManager
    manager = TwinManager()
    manager.start()         # spawn server, wait for healthy
    manager.purge()         # reset state between iterations
    manager.stop()          # terminate server
"""

import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError

# ── Constants ─────────────────────────────────────────────────────────────────

MOCK_PORT = 8001
MOCK_BASE_URL = f"http://localhost:{MOCK_PORT}"
HEALTH_TIMEOUT = 15  # seconds to wait for server startup
HEALTH_INTERVAL = 0.5  # seconds between health checks

MOCK_SCRIPT = Path(__file__).parent / "fixture_mock.py"


class TwinManager:
    """Manages the lifecycle of the fixture mock server subprocess."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None

    # ── Public API ────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the fixture mock server and wait until it's healthy."""
        if self._process and self._process.poll() is None:
            _print("Mock server already running")
            return

        _print(f"Starting fixture mock on port {MOCK_PORT}...")
        self._process = subprocess.Popen(
            [sys.executable, str(MOCK_SCRIPT)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        if not self._wait_for_healthy():
            stderr_tail = ""
            if self._process.stderr:
                stderr_tail = self._process.stderr.read().decode(errors="replace")[-500:]
            self._process.kill()
            self._process = None
            raise RuntimeError(
                f"Fixture mock failed to start within {HEALTH_TIMEOUT}s.\n"
                f"stderr: {stderr_tail}"
            )

        _print("Mock server healthy ✓")

    def purge(self) -> None:
        """Reset all fixture state. Called between feedback loop iterations."""
        try:
            req = Request(
                f"{MOCK_BASE_URL}/admin/reset",
                method="POST",
                data=b"",
                headers={"Content-Type": "application/json"},
            )
            with urlopen(req, timeout=5) as resp:
                _print(f"Fixtures purged (HTTP {resp.status})")
        except URLError as e:
            _print(f"WARNING: purge failed — {e}")

    def stop(self) -> None:
        """Terminate the mock server subprocess."""
        if self._process is None:
            return

        _print("Stopping mock server...")
        self._process.terminate()
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _print("Force-killing mock server")
            self._process.kill()
            self._process.wait(timeout=3)

        self._process = None
        _print("Mock server stopped ✓")

    # ── Health check ──────────────────────────────────────────────────────────

    def _wait_for_healthy(self) -> bool:
        """Poll the admin/state endpoint until the server responds."""
        deadline = time.monotonic() + HEALTH_TIMEOUT
        while time.monotonic() < deadline:
            # Check if the process died
            if self._process and self._process.poll() is not None:
                return False
            try:
                with urlopen(f"{MOCK_BASE_URL}/admin/state", timeout=2):
                    return True
            except (URLError, OSError):
                time.sleep(HEALTH_INTERVAL)
        return False


def _print(msg: str) -> None:
    print(f"[twin_manager] {msg}", flush=True)
