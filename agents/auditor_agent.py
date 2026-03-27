"""
agents/auditor_agent.py

Replaces the human Outcome Approver role. Reads the factory's diagnostic
report and makes a structured approve/reject decision.

Decision routing:
  FAST PATH  -- all_passed: true, no escalation -> approve (high confidence, no LLM)
  SLOW PATH  -- any failure or escalation -> LLM reads iteration_log reflections
               and remaining_failures to categorise and recommend next step

Hard constraint enforced in code (not prompt):
  all_passed: false ALWAYS produces decision: reject. The LLM only determines
  category, confidence, and recommended_next_step -- never the decision itself.

Usage:
    python agents/auditor_agent.py --app taskflow
    python agents/auditor_agent.py --app taskflow --repo-root /path/to/factory
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

import anthropic

# ── Constants ─────────────────────────────────────────────────────────────────

import os
MODEL = os.getenv("AUDITOR_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 1024  # decisions are short; no need for large output

RESULTS_DIR = Path("results")

# ── Data types ────────────────────────────────────────────────────────────────

@dataclass
class AuditorDecision:
    decision: str           # "approve" | "reject"
    confidence: str         # "high" | "medium" | "low"
    reason: str             # one paragraph plain English
    failure_category: Optional[str]  # null | spec_ambiguity | coding_agent | scenario_coverage | unrecoverable
    recommended_next_step: str


# ── LLM system prompt ─────────────────────────────────────────────────────────

_AUDITOR_SYSTEM_PROMPT = """You are the Release Manager for an autonomous Flutter app factory. The factory has failed to produce a fully passing test suite. Your job is to read the diagnostic report and determine why.

## Your Input

You will receive a diagnostic_report.json. The most important fields are:

- escalation_reason: why the factory gave up (oscillation or max iterations)
- remaining_failures: the test names and stack traces still failing at exit
- iteration_log: each iteration's pass/fail count, patched files, and the coding agent's own reflection explaining what it thought was wrong and what it changed

The agent reflections in iteration_log are your primary signal. They are written by the coding agent itself and describe the root cause it identified each iteration.

## Output Format

Respond with ONLY a raw JSON object -- no markdown fences, no explanation. Exactly these keys:

{
  "confidence": "high" | "medium" | "low",
  "reason": "One paragraph describing what went wrong and why the factory could not resolve it.",
  "failure_category": "spec_ambiguity" | "coding_agent" | "scenario_coverage" | "unrecoverable",
  "recommended_next_step": "A specific, actionable instruction. Name the file to change and what to change."
}

## Category Definitions

spec_ambiguity: The agent's reflections show it was confused about what the spec required -- missing UI text, undefined navigation, ambiguous API contract, or a product decision that was never made explicit. The spec needs to be revised.

coding_agent: The agent understood what was needed but could not implement it correctly -- oscillation between states, BLoC not emitting after state update, widget not rebuilding, incorrect Flutter widget usage. The spec is fine; the code is wrong.

scenario_coverage: The failing tests assert behaviour, step definitions, or fixture keys that are not aligned with the spec. The holdout scenarios need revision, or the fixture mock is missing a required response.

unrecoverable: Build failed to compile and never produced any test results, or the environment is broken (flutter not found, timeout, etc.).

## Confidence Rules

high: The agent reflections consistently point to the same root cause across iterations. The category is unambiguous.
medium: The reflections are somewhat consistent but the factory tried multiple different fixes. The category is a best inference.
low: The reflections contradict each other or the failure is opaque. Manual review is needed.
"""


# ── Core logic ────────────────────────────────────────────────────────────────

def audit_app(app: str, repo_root: Optional[str] = None) -> tuple[AuditorDecision, dict[str, Any]]:
    """
    Audit the factory output for a given app.
    Returns the decision and a debug dict for logging.
    """
    root = Path(repo_root) if repo_root else Path.cwd()
    diag_path = root / "results" / app / "diagnostic_report.json"
    diag = _read_json(diag_path)

    if not diag:
        return _hard_reject(
            reason=f"diagnostic_report.json not found or unreadable at {diag_path}",
            category="unrecoverable",
            next_step="Check that the factory ran successfully and produced a diagnostic report.",
        ), {"tier": "missing_report"}

    all_passed = bool(diag.get("all_passed", False))
    escalated = bool(diag.get("escalated", False)) or bool(diag.get("escalation_reason", ""))
    iterations_run = int(diag.get("iterations_run", 0))
    scenarios_passed = diag.get("scenarios_passed", 0)
    scenarios_total = diag.get("scenarios_total", 0)

    debug: dict[str, Any] = {
        "app": app,
        "all_passed": all_passed,
        "escalated": escalated,
        "iterations_run": iterations_run,
        "scenarios_passed": scenarios_passed,
        "scenarios_total": scenarios_total,
    }

    # ── FAST PATH: clean green run ────────────────────────────────────────────
    if all_passed and not escalated:
        decision = AuditorDecision(
            decision="approve",
            confidence="high",
            reason=(
                f"All {scenarios_total} scenarios passed with no escalation. "
                f"Factory reached green in {iterations_run} iteration(s)."
            ),
            failure_category=None,
            recommended_next_step="Ship. No changes required.",
        )
        debug["tier"] = "fast_path_approval"
        _print(f"FAST PATH: approved ({scenarios_passed}/{scenarios_total} passing, {iterations_run} iterations)")
        return decision, debug

    # ── SLOW PATH: LLM categorisation ────────────────────────────────────────
    # Hard constraint: all_passed is false, so decision is always reject.
    # The LLM determines category, confidence, and recommended_next_step only.
    _print(f"SLOW PATH: {scenarios_passed}/{scenarios_total} passing -- calling LLM for categorisation")
    _print(f"Escalation reason: {diag.get('escalation_reason', 'none')}")

    llm_result = _call_llm(diag)

    decision = AuditorDecision(
        decision="reject",  # hard constraint -- never overrideable by LLM
        confidence=llm_result.get("confidence", "low"),
        reason=llm_result.get("reason", "LLM returned no reason."),
        failure_category=llm_result.get("failure_category", "unrecoverable"),
        recommended_next_step=llm_result.get("recommended_next_step", "Inspect diagnostic_report.json manually."),
    )

    debug["tier"] = "llm_semantic_rejection"
    debug["llm_raw"] = llm_result
    _print(f"Decision: reject | category: {decision.failure_category} | confidence: {decision.confidence}")
    return decision, debug


def write_audit_output(app: str, decision: AuditorDecision, repo_root: Optional[str] = None) -> Path:
    """Write auditor_decision.json to results/[app]/."""
    root = Path(repo_root) if repo_root else Path.cwd()
    out_path = root / "results" / app / "auditor_decision.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(asdict(decision), indent=2) + "\n", encoding="utf-8")
    _print(f"Decision written -> {out_path}")
    return out_path


# ── LLM call ─────────────────────────────────────────────────────────────────

def _call_llm(diag: dict[str, Any]) -> dict[str, Any]:
    """
    Send the diagnostic report to Claude for semantic categorisation.
    Returns a parsed dict with confidence, reason, failure_category,
    and recommended_next_step. Falls back to low-confidence unrecoverable
    on any parsing failure.
    """
    try:
        from agents.llm_router import generate_text
    except ImportError:
        from llm_router import generate_text

    # Build a focused payload -- include the fields the LLM needs,
    # drop large fields like raw repair response text
    payload = {
        "escalation_reason": diag.get("escalation_reason", ""),
        "iterations_run": diag.get("iterations_run", 0),
        "scenarios_passed": diag.get("scenarios_passed", 0),
        "scenarios_total": diag.get("scenarios_total", 0),
        "remaining_failures": diag.get("remaining_failures", []),
        "iteration_log": diag.get("iteration_log", []),
    }

    try:
        raw = generate_text(
            model=MODEL,
            system_prompt=_AUDITOR_SYSTEM_PROMPT,
            user_prompt=json.dumps(payload, indent=2),
            max_tokens=MAX_TOKENS
        ).strip()

        # Strip accidental markdown fencing
        if raw.startswith("```"):
            lines = raw.splitlines()
            raw = "\n".join(
                line for line in lines if not line.strip().startswith("```")
            ).strip()

        return json.loads(raw)

    except json.JSONDecodeError as e:
        _print(f"WARNING: LLM returned malformed JSON -- {e}")
        return {
            "confidence": "low",
            "reason": "Auditor LLM returned malformed JSON. Manual review required.",
            "failure_category": "unrecoverable",
            "recommended_next_step": "Inspect diagnostic_report.json manually.",
        }
    except Exception as e:
        _print(f"WARNING: LLM call failed -- {e}")
        return {
            "confidence": "low",
            "reason": f"Auditor LLM call failed: {e}",
            "failure_category": "unrecoverable",
            "recommended_next_step": "Check ANTHROPIC_API_KEY and network, then re-run audit.",
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _hard_reject(reason: str, category: str, next_step: str) -> AuditorDecision:
    return AuditorDecision(
        decision="reject",
        confidence="high",
        reason=reason,
        failure_category=category,
        recommended_next_step=next_step,
    )


def _print(msg: str) -> None:
    print(f"[auditor_agent] {msg}", flush=True)


# ── CLI entry point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Mobile Factory -- Auditor Agent")
    parser.add_argument("--app", required=True, help="App name slug (e.g. taskflow)")
    parser.add_argument("--repo-root", help="Path to factory root (default: cwd)")
    parser.add_argument("--dry-run", action="store_true", help="Print decision without writing to disk")
    args = parser.parse_args()

    decision, debug = audit_app(args.app, args.repo_root)

    print()
    print(f"  Decision:   {decision.decision.upper()}")
    print(f"  Confidence: {decision.confidence}")
    print(f"  Category:   {decision.failure_category or 'n/a'}")
    print(f"  Reason:     {decision.reason}")
    print(f"  Next step:  {decision.recommended_next_step}")
    print()

    if args.dry_run:
        _print("Dry run -- decision not written to disk")
        sys.exit(0 if decision.decision == "approve" else 1)

    out_path = write_audit_output(args.app, decision, args.repo_root)

    if decision.confidence == "low":
        print(f"  ⚠  Confidence is LOW -- review {out_path} before acting on this decision.")
        print()

    sys.exit(0 if decision.decision == "approve" else 1)


if __name__ == "__main__":
    main()
