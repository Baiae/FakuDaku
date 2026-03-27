"""
feedback_controller.py  v2.2.2
Reflect-Refine repair loop orchestrator.

v2.2.2 additions over v2.0:
  • controller_state.json — persisted loop state (iteration, stagnation count,
    hash history, last-green snapshot path) survives process restarts.
  • Iteration limit — reads iteration_limit from controller_state.json to allow
    per-run overrides; falls back to compile-time MAX_ITERATIONS constant.
  • Stagnation detection — STAGNATION_THRESHOLD (3) consecutive iterations with
    no net improvement in passing scenario count → HALT_ESCALATE.
  • Hard constraint violation routing — if validation_report contains
    hard_constraint_violations, triggers AUTO_ROLLBACK to the last-green
    workspace snapshot, or HALT_ESCALATE if no snapshot exists yet.
  • Signal enum — OK / WARN / AUTO_ROLLBACK / HALT_ESCALATE replaces ad-hoc
    escalation strings and makes routing explicit.
  • rollback_record.json — written when AUTO_ROLLBACK fires.
  • escalation_report.json — written on every HALT_ESCALATE / AUTO_ROLLBACK
    exit path; authoritative human-review trigger.
  • diagnostic_report.json — still written for backward-compat with auditor_agent.

Usage (called by cli/run.py validate):
    from agents.feedback_controller import run_feedback_loop
    report = run_feedback_loop(app_name, spec_path, flutter_project_path)
"""

import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from agents.validation_harness import run_validation
from agents.coding_agent import repair_from_error
from twins.twin_manager import TwinManager

# ── Constants ─────────────────────────────────────────────────────────────────

MAX_ITERATIONS = 5           # compile-time default; overrideable via controller_state.json
MAX_FAILURES_IN_CONTEXT = 5
MAX_TRACE_CHARS = 800
STAGNATION_THRESHOLD = 3     # consecutive no-improvement iterations before HALT_ESCALATE

RESULTS_DIR = Path("results")

# File extensions whose contents are hashed for oscillation detection
_HASH_EXTENSIONS = {".dart", ".yaml", ".json"}


# ── Routing signal ─────────────────────────────────────────────────────────────

class Signal(str, Enum):
    OK            = "OK"            # all tests pass — exit clean
    WARN          = "WARN"          # drift detected but not fatal — continue loop
    AUTO_ROLLBACK = "AUTO_ROLLBACK" # hard constraint violated — restore last-green snapshot
    HALT_ESCALATE = "HALT_ESCALATE" # unrecoverable — write escalation_report, stop


# ── Workspace hasher ──────────────────────────────────────────────────────────

def _workspace_hash(flutter_project_path: str) -> str:
    """
    Return a single SHA256 digest representing the entire state of the
    generated Flutter project's source files.

    Files are sorted by path before hashing so the result is stable
    regardless of filesystem ordering.
    """
    project = Path(flutter_project_path)
    hasher = hashlib.sha256()
    for path in sorted(project.rglob("*")):
        if path.is_file() and path.suffix in _HASH_EXTENSIONS:
            hasher.update(path.as_posix().encode())
            hasher.update(path.read_bytes())
    return hasher.hexdigest()


# ── Pre-flight checks ─────────────────────────────────────────────────────────

def _run_preflight_checks(flutter_project_path: str) -> dict:
    """
    Run dart fix --apply and dart analyze before validation.
    Auto-corrects trivial issues (formatting, deprecated APIs, missing imports)
    so they don't waste a Sonnet repair cycle.

    Returns a dict with fix/analyze results for the iteration log.
    """
    project = Path(flutter_project_path)
    preflight = {"fixes_applied": False, "analyze_errors": 0, "analyze_warnings": 0}

    # Step 1: Auto-fix what we can
    try:
        fix_result = subprocess.run(
            ["dart", "fix", "--apply"],
            cwd=project,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if "Nothing to fix" not in fix_result.stdout:
            preflight["fixes_applied"] = True
            _print("  dart fix applied corrections")
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        _print(f"  dart fix skipped: {e}")

    # Step 2: Analyze remaining issues
    try:
        analyze_result = subprocess.run(
            ["dart", "analyze", "--no-fatal-warnings"],
            cwd=project,
            capture_output=True,
            text=True,
            timeout=60,
        )
        for line in analyze_result.stdout.splitlines():
            lower = line.lower()
            if "error" in lower and ("error -" in lower or "error •" in lower):
                preflight["analyze_errors"] += 1
            elif "warning" in lower and ("warning -" in lower or "warning •" in lower):
                preflight["analyze_warnings"] += 1

        errors = preflight["analyze_errors"]
        warnings = preflight["analyze_warnings"]
        _print(f"  dart analyze: {errors} error(s), {warnings} warning(s)")
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        _print(f"  dart analyze skipped: {e}")

    return preflight


# ── Controller state (persistence) ────────────────────────────────────────────

def _load_controller_state(results_dir: Path) -> dict[str, Any]:
    """Load controller_state.json; return defaults if absent or corrupt."""
    state_path = results_dir / "controller_state.json"
    if state_path.exists():
        try:
            return json.loads(state_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {
        "iteration_limit": MAX_ITERATIONS,
        "iteration": 0,
        "stagnation_count": 0,
        "last_passed_count": -1,
        "hash_history": [],
        "last_green_snapshot": None,
    }


def _save_controller_state(results_dir: Path, state: dict[str, Any]) -> None:
    state_path = results_dir / "controller_state.json"
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")


# ── Snapshot helpers (for AUTO_ROLLBACK) ──────────────────────────────────────

def _save_green_snapshot(app_dir: Path, results_dir: Path) -> Path:
    """
    Copy the current workspace into a timestamped snapshot directory.
    Called when all tests pass so we have a known-good baseline to roll back to.
    """
    snap_dir = results_dir / "snapshots" / datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    if snap_dir.exists():
        shutil.rmtree(snap_dir)
    shutil.copytree(app_dir, snap_dir)
    return snap_dir


def _restore_green_snapshot(snapshot_path: str, app_dir: Path) -> None:
    """Overwrite the workspace with the last-green snapshot."""
    snap = Path(snapshot_path)
    if not snap.exists():
        raise FileNotFoundError(f"Snapshot not found: {snapshot_path}")
    if app_dir.exists():
        shutil.rmtree(app_dir)
    shutil.copytree(snap, app_dir)


# ── Routing decision ──────────────────────────────────────────────────────────

def _routing_signal(
    validation_report: dict[str, Any],
    stagnation_count: int,
    current_hash: str,
    hash_history: list[str],
    iteration: int,
    iteration_limit: int,
) -> tuple[Signal, str]:
    """
    Compute the routing signal for the current iteration.

    Priority order (highest wins):
      1. Hard constraint violations  → AUTO_ROLLBACK (or HALT_ESCALATE if no snapshot)
      2. Hash-based oscillation       → HALT_ESCALATE
      3. Stagnation                   → HALT_ESCALATE
      4. Max iterations hit           → HALT_ESCALATE
      5. Drift signals only           → WARN (loop continues)
      6. All passed                   → OK

    Returns (Signal, human-readable reason string).
    """
    # 1. Hard constraint violations (highest priority)
    hard_violations = validation_report.get("hard_constraint_violations", [])
    if hard_violations:
        names = ", ".join(str(v) for v in hard_violations[:3])
        ellipsis = "..." if len(hard_violations) > 3 else ""
        reason = (
            f"Hard constraint violation(s) at iteration {iteration}: "
            f"{names}{ellipsis}"
        )
        return Signal.AUTO_ROLLBACK, reason

    # 2. Oscillation (content hash recurrence)
    if current_hash in hash_history:
        reason = (
            f"Oscillation at iteration {iteration}: workspace returned to a "
            f"previously seen failing state (hash {current_hash[:12]}...)"
        )
        return Signal.HALT_ESCALATE, reason

    # 3. Stagnation
    if stagnation_count >= STAGNATION_THRESHOLD:
        reason = (
            f"Stagnation at iteration {iteration}: "
            f"no net improvement in {STAGNATION_THRESHOLD} consecutive iterations"
        )
        return Signal.HALT_ESCALATE, reason

    # 4. Max iterations
    if iteration >= iteration_limit:
        reason = f"Iteration limit ({iteration_limit}) reached without all scenarios passing"
        return Signal.HALT_ESCALATE, reason

    # 5. Drift signals (non-fatal — log and continue)
    drift_signals = validation_report.get("drift_signals", [])
    if drift_signals:
        names = ", ".join(str(d) for d in drift_signals[:3])
        return Signal.WARN, f"Drift signals: {names}"

    # 6. All passed
    if validation_report.get("all_passed", False):
        return Signal.OK, "All scenarios passing"

    # No special signal — normal failing iteration, continue loop
    return Signal.WARN, ""


# ── Output writers ─────────────────────────────────────────────────────────────

def _write_escalation_report(
    app_name: str,
    signal: Signal,
    reason: str,
    iteration: int,
    final_report: dict[str, Any],
    iteration_log: list[dict],
) -> Path:
    """
    Write escalation_report.json — the authoritative human-review trigger.
    Written on every AUTO_ROLLBACK and HALT_ESCALATE exit path.
    """
    results_dir = RESULTS_DIR / app_name
    results_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "app_name": app_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "signal": signal.value,
        "reason": reason,
        "iteration": iteration,
        "scenarios_passed": final_report.get("passed", 0),
        "scenarios_total": final_report.get("total", 0),
        "remaining_failures": final_report.get("failures", []),
        "iteration_log": iteration_log,
    }
    out = results_dir / "escalation_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return out


def _write_rollback_record(
    app_name: str,
    reason: str,
    snapshot_path: str | None,
    iteration: int,
) -> Path:
    """Write rollback_record.json documenting an AUTO_ROLLBACK event."""
    results_dir = RESULTS_DIR / app_name
    results_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "app_name": app_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "signal": Signal.AUTO_ROLLBACK.value,
        "reason": reason,
        "iteration": iteration,
        "restored_snapshot": snapshot_path,
    }
    out = results_dir / "rollback_record.json"
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return out


def _write_diagnostic_report(
    app_name: str,
    outcome: str,
    iterations_run: int,
    final_report: dict,
    iteration_log: list[dict],
    escalation_reason: str = "",
) -> Path:
    """
    Write diagnostic_report.json — consumed by auditor_agent.
    Kept for backward compatibility; escalation_report.json is the new
    authoritative signal for human review.
    """
    results_dir = RESULTS_DIR / app_name
    results_dir.mkdir(parents=True, exist_ok=True)
    diag = {
        "app_name": app_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "outcome": outcome,
        "escalated": outcome == "escalated",
        "escalation_reason": escalation_reason,
        "iterations_run": iterations_run,
        "scenarios_passed": final_report.get("passed", 0),
        "scenarios_failed": final_report.get("failed", 0),
        "scenarios_errors": final_report.get("errors", 0),
        "scenarios_total": final_report.get("total", 0),
        "all_passed": final_report.get("all_passed", False),
        "remaining_failures": final_report.get("failures", []),
        "iteration_log": iteration_log,
    }
    report_path = results_dir / "diagnostic_report.json"
    report_path.write_text(json.dumps(diag, indent=2), encoding="utf-8")
    return report_path


# ── Helpers ───────────────────────────────────────────────────────────────────

def _compress_failures(failures: list[dict]) -> list[dict]:
    """Trim failure list and cap stack traces to keep agent context tight."""
    compressed = []
    for f in failures[:MAX_FAILURES_IN_CONTEXT]:
        compressed.append({
            "test_name": f.get("test_name", ""),
            "message": f.get("message", ""),
            "stack_trace": f.get("stack_trace", "")[:MAX_TRACE_CHARS],
        })
    return compressed


def _escalate_and_return(
    app_name: str,
    signal: Signal,
    reason: str,
    iteration: int,
    validation_report: dict[str, Any],
    iteration_log: list[dict],
) -> dict[str, Any]:
    """
    Common exit path for HALT_ESCALATE and AUTO_ROLLBACK after rollback attempt.
    Writes both escalation_report.json and diagnostic_report.json, returns the
    diagnostic dict (what the CLI reads).
    """
    esc_path = _write_escalation_report(
        app_name, signal, reason, iteration, validation_report, iteration_log
    )
    _write_diagnostic_report(
        app_name, "escalated", iteration,
        validation_report, iteration_log, escalation_reason=reason,
    )
    _print(f"Escalation report → {esc_path}")
    return json.loads((RESULTS_DIR / app_name / "diagnostic_report.json").read_text())


# ── Main Loop ─────────────────────────────────────────────────────────────────

def run_feedback_loop(
    app_name: str,
    spec_path: str,
    flutter_project_path: str,
    use_twins: bool = True,
) -> dict[str, Any]:
    """
    Run the v2.2.2 Reflect-Refine loop for a generated Flutter project.

    Args:
        app_name:              e.g. "taskflow"
        spec_path:             e.g. "specs/taskflow.md"
        flutter_project_path:  e.g. "workspace/taskflow"
        use_twins:             Start/stop Digital Twin servers (default True).
                               Set False in unit tests to skip twin lifecycle.
    """
    results_dir = RESULTS_DIR / app_name
    results_dir.mkdir(parents=True, exist_ok=True)

    # ── Load persisted controller state ──────────────────────────────────────
    state = _load_controller_state(results_dir)
    iteration_limit: int = int(state.get("iteration_limit", MAX_ITERATIONS))
    hash_history: list[str] = list(state.get("hash_history", []))
    stagnation_count: int = int(state.get("stagnation_count", 0))
    last_passed_count: int = int(state.get("last_passed_count", -1))
    app_dir = Path(flutter_project_path)

    iteration_log: list[dict] = []

    _print(f"Starting feedback loop v2.2.2 — limit {iteration_limit} iterations")
    _print(f"App:  {app_name}")
    _print(f"Spec: {spec_path}")
    if stagnation_count:
        _print(f"Resuming — stagnation_count={stagnation_count}, last_passed={last_passed_count}")

    twin_manager = TwinManager() if use_twins else None
    if twin_manager:
        twin_manager.start()

    validation_report: dict[str, Any] = {}

    try:
        for iteration in range(1, iteration_limit + 1):
            _print(f"\n── Iteration {iteration}/{iteration_limit} ──────────────────────")

            # Persist current iteration number immediately
            state["iteration"] = iteration
            _save_controller_state(results_dir, state)

            # ── Step 0: Pre-flight checks ─────────────────────────────────────
            _print("  Running pre-flight checks …")
            preflight = _run_preflight_checks(flutter_project_path)

            # ── Step 1: Validate ──────────────────────────────────────────────
            _print("  Running flutter test --machine ...")
            validation_report = run_validation(flutter_project_path)
            passed = validation_report["passed"]
            total = validation_report["total"]
            _print(f"  Results: {passed}/{total} passing")

            log_entry: dict[str, Any] = {
                "iteration": iteration,
                "passed": passed,
                "total": total,
                "all_passed": validation_report["all_passed"],
                "failures": [f["test_name"] for f in validation_report["failures"]],
                "preflight": preflight,
            }

            # ── Step 2: Clean pass — exit OK ──────────────────────────────────
            if validation_report["all_passed"]:
                _print("  ✓ All scenarios passing — loop complete")
                log_entry["action"] = "passed"
                log_entry["signal"] = Signal.OK.value
                iteration_log.append(log_entry)
                report_path = _write_diagnostic_report(
                    app_name, "passed", iteration, validation_report, iteration_log,
                )
                # Save green snapshot so future iterations can roll back to it
                snap = _save_green_snapshot(app_dir, results_dir)
                state["last_green_snapshot"] = str(snap)
                state["stagnation_count"] = 0
                state["last_passed_count"] = passed
                _save_controller_state(results_dir, state)
                _print(f"  Green snapshot saved → {snap}")
                _print(f"\nDiagnostic report → {report_path}")
                return json.loads(report_path.read_text())

            # ── Step 3: Update stagnation counter ─────────────────────────────
            # "No improvement" means pass count did not increase vs. last iteration.
            # last_passed_count == -1 on the first iteration — never counts as stagnation.
            if last_passed_count >= 0 and passed <= last_passed_count:
                stagnation_count += 1
                _print(
                    f"  ⚠ No improvement ({passed} ≤ {last_passed_count}) — "
                    f"stagnation {stagnation_count}/{STAGNATION_THRESHOLD}"
                )
            else:
                if stagnation_count > 0:
                    _print(f"  ↑ Improvement ({last_passed_count} → {passed}) — stagnation reset")
                stagnation_count = 0

            last_passed_count = passed
            state["stagnation_count"] = stagnation_count
            state["last_passed_count"] = last_passed_count

            # ── Step 4: Compute workspace hash ────────────────────────────────
            current_hash = _workspace_hash(flutter_project_path)
            _print(f"  Workspace hash: {current_hash[:12]}...")

            # ── Step 5: Routing decision ──────────────────────────────────────
            signal, reason = _routing_signal(
                validation_report,
                stagnation_count,
                current_hash,
                hash_history,
                iteration,
                iteration_limit,
            )
            log_entry["signal"] = signal.value
            if reason:
                _print(f"  Signal: [{signal.value}] {reason}")
            else:
                _print(f"  Signal: [{signal.value}]")

            # ── Step 6: Act on signal ─────────────────────────────────────────

            if signal == Signal.AUTO_ROLLBACK:
                snap_path = state.get("last_green_snapshot")
                if snap_path:
                    _print(f"  AUTO_ROLLBACK → restoring snapshot: {snap_path}")
                    try:
                        _restore_green_snapshot(snap_path, app_dir)
                        log_entry["action"] = "auto_rollback"
                        rollback_path = _write_rollback_record(
                            app_name, reason, snap_path, iteration
                        )
                        _print(f"  Rollback record → {rollback_path}")
                    except Exception as exc:
                        _print(f"  ✗ Rollback failed: {exc} — escalating")
                        reason = f"AUTO_ROLLBACK attempted but failed: {exc}. Original: {reason}"
                        log_entry["action"] = "halt_escalate"
                else:
                    _print("  ✗ No green snapshot available — escalating without rollback")
                    reason = f"Hard constraint violation with no green snapshot to restore. {reason}"
                    log_entry["action"] = "halt_escalate"

                iteration_log.append(log_entry)
                return _escalate_and_return(
                    app_name, Signal.AUTO_ROLLBACK, reason, iteration,
                    validation_report, iteration_log
                )

            if signal == Signal.HALT_ESCALATE:
                log_entry["action"] = "halt_escalate"
                iteration_log.append(log_entry)
                return _escalate_and_return(
                    app_name, Signal.HALT_ESCALATE, reason, iteration,
                    validation_report, iteration_log
                )

            # WARN or blank — log drift if any, then continue to repair
            if signal == Signal.WARN and reason:
                _print(f"  ⚠ WARN: {reason}")

            # ── Step 7: Record hash after deciding to continue ────────────────
            # Only appended when we are NOT escalating, so the history tracks
            # confirmed-failing-but-not-fatal states only.
            hash_history.append(current_hash)
            state["hash_history"] = hash_history
            _save_controller_state(results_dir, state)

            # ── Step 8: Compress failures for repair agent ────────────────────
            compressed = _compress_failures(validation_report["failures"])
            error_context = {
                "iteration": iteration,
                "failures": compressed,
                "truncated_traces": [f["stack_trace"] for f in compressed],
            }
            error_context_path = results_dir / "last_failure.json"
            error_context_path.write_text(json.dumps(error_context, indent=2))

            # ── Step 9: Repair ────────────────────────────────────────────────
            _print(f"  Calling repair agent — {len(compressed)} failure(s) in context ...")
            repair_result = repair_from_error(
                Path(spec_path), app_name, error_context_path,
            )

            log_entry["action"] = "repaired"
            log_entry["patched_files"] = sorted(
                repair_result.get("summary", {}).get("files_written", [])
            )
            log_entry["reflection"] = repair_result.get("reflection", {})
            iteration_log.append(log_entry)

            # ── Step 10: Purge twin state before next iteration ───────────────
            if twin_manager:
                twin_manager.purge()

        # ── Fell off the loop end without hitting a HALT signal ───────────────
        # (Can only happen if iteration_limit was already recorded as the last
        #  iteration by _routing_signal failing to fire — run one final validation.)
        _print(f"\n  Iteration limit ({iteration_limit}) reached — running final validation")
        _print("  Running pre-flight checks on final attempt …")
        _run_preflight_checks(flutter_project_path)
        validation_report = run_validation(flutter_project_path)

        if validation_report["all_passed"]:
            _print("  ✓ Final repair passed all scenarios!")
            report_path = _write_diagnostic_report(
                app_name, "passed", iteration_limit,
                validation_report, iteration_log,
            )
            snap = _save_green_snapshot(app_dir, results_dir)
            state["last_green_snapshot"] = str(snap)
            _save_controller_state(results_dir, state)
            _print(f"\nDiagnostic report → {report_path}")
            return json.loads(report_path.read_text())

        reason = f"Iteration limit ({iteration_limit}) reached without all scenarios passing"
        _print(f"  ⚠ {reason}")
        return _escalate_and_return(
            app_name, Signal.HALT_ESCALATE, reason, iteration_limit,
            validation_report, iteration_log
        )

    finally:
        if twin_manager:
            twin_manager.stop()


def _print(msg: str) -> None:
    print(f"[feedback_controller] {msg}", flush=True)


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Mobile Factory — Feedback Controller v2.2.2"
    )
    parser.add_argument("--app-name", required=True)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument(
        "--iteration-limit", type=int, default=None,
        help="Override iteration_limit (stored in controller_state.json)"
    )
    args = parser.parse_args()

    # Allow CLI to override the iteration limit before the loop starts
    if args.iteration_limit is not None:
        override_dir = RESULTS_DIR / args.app_name
        override_dir.mkdir(parents=True, exist_ok=True)
        override_state = _load_controller_state(override_dir)
        override_state["iteration_limit"] = args.iteration_limit
        _save_controller_state(override_dir, override_state)

    result = run_feedback_loop(args.app_name, args.spec, args.project)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result.get("all_passed") else 1)
