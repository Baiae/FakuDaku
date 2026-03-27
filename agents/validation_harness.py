"""
agents/validation_harness.py
Runs `flutter test --machine` against a generated Flutter project and
parses the JSON event stream into a structured pass/fail report.

The --machine flag causes flutter test to output one JSON object per line,
with event types: testStart, testDone, error, print, done, allSuites, suite, group.

This harness:
  - Spawns the subprocess and captures stdout
  - Parses each JSON line into an event
  - Tracks test names, passes, failures, and errors
  - Trims stack traces to remove Flutter engine noise
  - Detects build errors (non-zero exit with no test events) as synthetic failures

The output is a standardized report dict consumed by feedback_controller.py.

Usage:
    from agents.validation_harness import run_validation
    report = run_validation("workspace/taskflow")
    # report = {"all_passed": False, "passed": 3, "failed": 1, ...}
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

# ── Constants ─────────────────────────────────────────────────────────────────

# Stack trace lines from these packages are noise — remove them
_NOISE_PACKAGES = frozenset([
    "package:flutter/",
    "package:flutter_test/",
    "dart:async",
    "dart:ui",
    "package:stream_channel/",
    "package:test_api/",
    "package:test_core/",
])

MAX_TRACE_LINES = 15  # keep the top N lines after filtering


# ── Stack Trace Trimming ─────────────────────────────────────────────────────

def _trim_stack_trace(raw: str) -> str:
    """
    Remove Flutter engine frames from stack traces.
    Keep only lines referencing the generated app or test code.
    """
    if not raw:
        return ""

    lines = raw.strip().splitlines()
    filtered = []
    for line in lines:
        stripped = line.strip()
        # Keep lines that don't match noise patterns
        if not any(noise in stripped for noise in _NOISE_PACKAGES):
            filtered.append(line)

    # Cap length to prevent large traces from bloating the context
    trimmed = filtered[:MAX_TRACE_LINES]
    if len(filtered) > MAX_TRACE_LINES:
        trimmed.append(f"    ... ({len(filtered) - MAX_TRACE_LINES} more lines)")

    return "\n".join(trimmed)


# ── JSON Stream Parser ───────────────────────────────────────────────────────

def _parse_machine_stream(stream_lines: list[str]) -> dict[str, Any]:
    """
    Parse the JSON event stream from `flutter test --machine`.

    Returns a report dict:
    {
        "all_passed": bool,
        "passed": int,
        "failed": int,
        "errors": int,
        "total": int,
        "failures": [
            {
                "test_id": int,
                "test_name": str,
                "message": str,
                "stack_trace": str,
            }
        ]
    }
    """
    tests: dict[int, str] = {}       # testID → test name
    passed = 0
    failed = 0
    error_count = 0
    failures: list[dict[str, Any]] = []

    # Accumulate errors per test ID (error events come before testDone)
    pending_errors: dict[int, dict] = {}

    for line in stream_lines:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
            if not isinstance(event, dict):
                continue
        except json.JSONDecodeError:
            continue

        event_type = event.get("type")

        if event_type == "testStart":
            test = event.get("test", {})
            test_id = test.get("id")
            test_name = test.get("name", f"unknown-{test_id}")
            if test_id is not None:
                tests[test_id] = test_name

        elif event_type == "error":
            test_id = event.get("testID")
            message = event.get("error", "")
            stack_trace = _trim_stack_trace(event.get("stackTrace", ""))
            if test_id is not None:
                pending_errors[test_id] = {
                    "test_id": test_id,
                    "test_name": tests.get(test_id, f"unknown-{test_id}"),
                    "message": message,
                    "stack_trace": stack_trace,
                }

        elif event_type == "testDone":
            test_id = event.get("testID")
            result = event.get("result", "")
            hidden = event.get("hidden", False)

            # Skip hidden/synthetic tests (e.g., setup/teardown)
            if hidden:
                continue

            if result == "success":
                passed += 1
            elif result == "failure":
                failed += 1
                if test_id in pending_errors:
                    failures.append(pending_errors.pop(test_id))
                else:
                    failures.append({
                        "test_id": test_id,
                        "test_name": tests.get(test_id, f"unknown-{test_id}"),
                        "message": "Test failed (no error event received)",
                        "stack_trace": "",
                    })
            elif result == "error":
                error_count += 1
                if test_id in pending_errors:
                    failures.append(pending_errors.pop(test_id))
                else:
                    failures.append({
                        "test_id": test_id,
                        "test_name": tests.get(test_id, f"unknown-{test_id}"),
                        "message": "Test errored (no error event received)",
                        "stack_trace": "",
                    })

    total = passed + failed + error_count

    return {
        "all_passed": total > 0 and failed == 0 and error_count == 0,
        "passed": passed,
        "failed": failed,
        "errors": error_count,
        "total": total,
        "failures": failures,
    }


# ── Main Entry Point ─────────────────────────────────────────────────────────

def run_validation(flutter_project_path: str) -> dict[str, Any]:
    """
    Run `flutter test --machine` on a Flutter project and return a
    structured pass/fail report.

    If the project fails to build (flutter exits non-zero with no test events),
    a synthetic build-error failure is returned so the feedback loop can
    diagnose compile errors.
    """
    project = Path(flutter_project_path)

    if not project.exists():
        return {
            "all_passed": False,
            "passed": 0,
            "failed": 1,
            "errors": 0,
            "total": 1,
            "failures": [{
                "test_id": -1,
                "test_name": "project_exists",
                "message": f"Flutter project not found: {flutter_project_path}",
                "stack_trace": "",
            }],
        }

    _print(f"Running: flutter test --machine in {project}")

    try:
        result = subprocess.run(
            ["flutter", "test", "--machine"],
            cwd=str(project),
            capture_output=True,
            text=True,
            timeout=300,  # 5 minute timeout
        )
    except subprocess.TimeoutExpired:
        return {
            "all_passed": False,
            "passed": 0,
            "failed": 1,
            "errors": 0,
            "total": 1,
            "failures": [{
                "test_id": -1,
                "test_name": "build_timeout",
                "message": "flutter test timed out after 300 seconds",
                "stack_trace": "",
            }],
        }
    except FileNotFoundError:
        return {
            "all_passed": False,
            "passed": 0,
            "failed": 1,
            "errors": 0,
            "total": 1,
            "failures": [{
                "test_id": -1,
                "test_name": "flutter_not_found",
                "message": "flutter executable not found on PATH",
                "stack_trace": "",
            }],
        }

    stdout_lines = result.stdout.strip().splitlines() if result.stdout else []

    # Parse the JSON stream
    report = _parse_machine_stream(stdout_lines)

    # If flutter exited non-zero but we got no test events, it's a build error
    if result.returncode != 0 and report["total"] == 0:
        # Extract the useful part of stderr (last 1500 chars)
        stderr_tail = (result.stderr or "")[-1500:].strip()
        report = {
            "all_passed": False,
            "passed": 0,
            "failed": 1,
            "errors": 0,
            "total": 1,
            "failures": [{
                "test_id": -1,
                "test_name": "build_error",
                "message": "Flutter project failed to build. Compiler output below.",
                "stack_trace": _trim_stack_trace(stderr_tail),
            }],
        }

    _print(f"Results: {report['passed']}/{report['total']} passing, "
           f"{report['failed']} failed, {report['errors']} errors")

    return report


def _print(msg: str) -> None:
    print(f"[validation_harness] {msg}", flush=True)


# ── CLI entry point ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Mobile Factory — Validation Harness")
    parser.add_argument("--project", required=True, help="Path to Flutter project")
    args = parser.parse_args()

    report = run_validation(args.project)
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["all_passed"] else 1)
