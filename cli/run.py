"""
cli/run.py

Human Control Layer CLI — optimized for SSH access from iPad Pro via Termius/Prompt 3.
Clean, readable output designed for mobile terminal screens.

Usage:
    python cli/run.py start <app-name> --spec specs/my-app.md
    python cli/run.py validate <app-name>
    python cli/run.py audit <app-name>
    python cli/run.py status <app-name>
    python cli/run.py approve <app-name>
    python cli/run.py reject <app-name> --reason "Routing logic incorrect"
    python cli/run.py list
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure the root directory is in sys.path so 'agents' can be imported anywhere
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

RESULTS_DIR = Path("results")
WORKSPACE_DIR = Path("workspace")
SPECS_DIR = Path("specs")

# ── Display Helpers (iPad-friendly: wide chars, clear sections) ──────────────

WIDTH = 60  # Comfortable for iPad SSH terminal in landscape

def banner(text: str):
    print()
    print("=" * WIDTH)
    print(f"  {text}")
    print("=" * WIDTH)

def section(text: str):
    print()
    print(f"── {text} {'─' * (WIDTH - len(text) - 4)}")

def ok(text: str):
    print(f"  ✓  {text}", flush=True)

def fail(text: str):
    print(f"  ✗  {text}", flush=True)

def info(text: str):
    print(f"     {text}", flush=True)

def warn(text: str):
    print(f"  ⚠  {text}", flush=True)


# ── Commands ──────────────────────────────────────────────────────────────────

def cmd_start(app_name: str, spec_path: str):
    """Kick off the factory for a given app spec."""
    from agents.coding_agent import generate_from_spec

    spec = Path(spec_path)
    if not spec.exists():
        fail(f"Spec not found: {spec_path}")
        sys.exit(1)

    banner(f"FACTORY START — {app_name}")
    info(f"Spec:  {spec_path}")
    info(f"Time:  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    info(f"Model: claude-sonnet-4-6")
    print()

    results_dir = RESULTS_DIR / app_name
    results_dir.mkdir(parents=True, exist_ok=True)

    run_meta = {
        "app_name": app_name,
        "spec": spec_path,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "status": "running",
        "iteration": 0,
    }
    (results_dir / "run_meta.json").write_text(json.dumps(run_meta, indent=2))

    print("  Starting Coding Agent...")
    print("  (This may take 30-90 seconds)")
    print()

    try:
        agent_result = generate_from_spec(spec, app_name)
        result_path = results_dir / "coding_agent_result.json"
        result_path.write_text(json.dumps(agent_result, indent=2), encoding="utf-8")
    except Exception as e:
        fail(f"Coding Agent failed: {e}")
        run_meta["status"] = "error"
        (results_dir / "run_meta.json").write_text(json.dumps(run_meta, indent=2))
        sys.exit(1)

    run_meta["status"] = "generated"
    run_meta["generated_at"] = datetime.now(timezone.utc).isoformat()
    (results_dir / "run_meta.json").write_text(json.dumps(run_meta, indent=2))

    section("Next Step")
    info("Run validation:")
    info("  python cli/run.py validate " + app_name)
    print()


def cmd_status(app_name: str):
    """Show current factory status for an app."""
    banner(f"STATUS — {app_name}")

    meta_path = RESULTS_DIR / app_name / "run_meta.json"
    if not meta_path.exists():
        warn("No run found for this app")
        info("Start with:  python cli/run.py start " + app_name + " --spec specs/[app].md")
        return

    meta = json.loads(meta_path.read_text())

    section("Run Info")
    info(f"Status:     {meta.get('status', 'unknown').upper()}")
    info(f"Started:    {meta.get('started_at', 'N/A')}")
    info(f"Iteration:  {meta.get('iteration', 0)}")

    # Check for coding agent result
    agent_result_path = RESULTS_DIR / app_name / "coding_agent_result.json"
    if agent_result_path.exists():
        agent_result = json.loads(agent_result_path.read_text())
        summary = agent_result.get("summary", {})
        section("Generated Code")
        files = summary.get("files_written", [])
        ok(f"{len(files)} files in workspace/{app_name}/")
        for f in files[:8]:
            info(f"  {f}")
        if len(files) > 8:
            info(f"  ... and {len(files) - 8} more")
        info(f"Tokens used: {agent_result.get('input_tokens', 0)} in / {agent_result.get('output_tokens', 0)} out")

    # Check for diagnostic report
    diag_path = RESULTS_DIR / app_name / "diagnostic_report.json"
    if diag_path.exists():
        diag = json.loads(diag_path.read_text())
        section("Validation Results")
        passed = diag.get("scenarios_passed", 0)
        total = diag.get("scenarios_total", 0)
        if passed == total:
            ok(f"All {total} scenarios passing")
        else:
            fail(f"{passed}/{total} scenarios passing")

        if diag.get("escalated"):
            warn("Factory escalated — requires human review")
            info(f"Reason: {diag.get('escalation_reason', 'unknown')}")

    # Pending approval
    if meta.get("status") == "awaiting_approval":
        section("Action Required")
        warn("Awaiting Outcome Approver decision")
        info("Auto:     python cli/run.py audit " + app_name)
        info("Manual:   python cli/run.py approve " + app_name)
        info("          python cli/run.py reject " + app_name + ' --reason "..."')

    print()


def cmd_approve(app_name: str):
    """Outcome Approver approves the generated app for release."""
    banner(f"APPROVAL — {app_name}")

    meta_path = RESULTS_DIR / app_name / "run_meta.json"
    if not meta_path.exists():
        fail("No run found for this app")
        sys.exit(1)

    meta = json.loads(meta_path.read_text())

    if meta.get("status") not in ("awaiting_approval", "generated"):
        warn(f"Current status is '{meta.get('status')}' — are you sure?")
        confirm = input("  Type 'yes' to approve anyway: ").strip().lower()
        if confirm != "yes":
            info("Approval cancelled")
            return

    meta["status"] = "approved"
    meta["approved_at"] = datetime.now(timezone.utc).isoformat()
    (meta_path).write_text(json.dumps(meta, indent=2))

    section("Approved")
    ok(f"App '{app_name}' approved for release")
    ok(f"Timestamp: {meta['approved_at']}")
    info(f"Artifact:  workspace/{app_name}/")
    print()


def cmd_reject(app_name: str, reason: str):
    """Outcome Approver rejects — routes back for spec revision."""
    banner(f"REJECTION — {app_name}")

    meta_path = RESULTS_DIR / app_name / "run_meta.json"
    if not meta_path.exists():
        fail("No run found for this app")
        sys.exit(1)

    meta = json.loads(meta_path.read_text())
    meta["status"] = "rejected"
    meta["rejected_at"] = datetime.now(timezone.utc).isoformat()
    meta["rejection_reason"] = reason
    meta_path.write_text(json.dumps(meta, indent=2))

    section("Rejected")
    fail(f"App '{app_name}' rejected")
    info(f"Reason:  {reason}")
    info(f"Time:    {meta['rejected_at']}")
    print()
    section("Next Step")
    info("Spec Author should revise:  specs/" + app_name + ".md")
    info("Then restart:  python cli/run.py start " + app_name + " --spec specs/" + app_name + ".md")
    print()


def cmd_validate(app_name: str):
    """Run the Reflect-Refine feedback loop on a generated app."""
    from agents.feedback_controller import run_feedback_loop

    banner(f"VALIDATION — {app_name}")

    workspace_path = WORKSPACE_DIR / app_name
    meta_path = RESULTS_DIR / app_name / "run_meta.json"

    if not workspace_path.exists():
        fail(f"No workspace found: {workspace_path}")
        info("Run first:  python cli/run.py start " + app_name + " --spec specs/" + app_name + ".md")
        sys.exit(1)

    # Read spec path from run_meta.json if available, else fall back to convention
    spec_path = SPECS_DIR / f"{app_name}.md"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        recorded_spec = meta.get("spec")
        if recorded_spec:
            spec_path = Path(recorded_spec)
    else:
        meta = {"app_name": app_name, "started_at": datetime.now(timezone.utc).isoformat()}

    if not spec_path.exists():
        fail(f"Spec not found: {spec_path}")
        sys.exit(1)

    info(f"App:   {app_name}")
    info(f"Spec:  {spec_path}")
    info(f"Code:  {workspace_path}")
    info(f"Time:  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    # Update run_meta status
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
    else:
        meta = {"app_name": app_name, "started_at": datetime.now(timezone.utc).isoformat()}
    meta["status"] = "validating"
    meta["validation_started_at"] = datetime.now(timezone.utc).isoformat()
    (RESULTS_DIR / app_name).mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2))

    try:
        result = run_feedback_loop(
            app_name=app_name,
            spec_path=str(spec_path),
            flutter_project_path=str(workspace_path),
        )
    except Exception as e:
        fail(f"Feedback loop crashed: {e}")
        meta["status"] = "error"
        meta_path.write_text(json.dumps(meta, indent=2))
        sys.exit(1)

    # Update status based on outcome
    if result.get("all_passed"):
        meta["status"] = "awaiting_approval"
        meta["validated_at"] = datetime.now(timezone.utc).isoformat()
        section("Result")
        ok(f"All {result.get('scenarios_total', 0)} scenarios passing!")
        section("Next Step")
        info("Approve:  python cli/run.py approve " + app_name)
        info("Reject:   python cli/run.py reject " + app_name + ' --reason "..."')
    else:
        meta["status"] = "escalated"
        meta["escalated_at"] = datetime.now(timezone.utc).isoformat()
        section("Result")
        fail(f"{result.get('scenarios_passed', 0)}/{result.get('scenarios_total', 0)} scenarios passing")
        warn(f"Escalated: {result.get('escalation_reason', 'see diagnostic report')}")
        section("Next Step")
        info("Review:  results/" + app_name + "/diagnostic_report.json")

    meta_path.write_text(json.dumps(meta, indent=2))
    print()


def cmd_audit(app_name: str):
    """Run the Auditor Agent to auto-approve or categorise failures."""
    from agents.auditor_agent import audit_app, write_audit_output

    banner(f"AUDIT -- {app_name}")

    meta_path = RESULTS_DIR / app_name / "run_meta.json"
    diag_path = RESULTS_DIR / app_name / "diagnostic_report.json"

    if not diag_path.exists():
        fail("No diagnostic report found")
        info("Run validation first:  python cli/run.py validate " + app_name)
        sys.exit(1)

    info(f"App:   {app_name}")
    info(f"Time:  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    decision, debug = audit_app(app_name)
    out_path = write_audit_output(app_name, decision)

    section("Audit Result")
    if decision.decision == "approve":
        ok(f"APPROVED (confidence: {decision.confidence})")
    else:
        fail(f"REJECTED (confidence: {decision.confidence})")
        info(f"Category:  {decision.failure_category}")
    info(f"Reason:    {decision.reason}")
    info(f"Next step: {decision.recommended_next_step}")

    # Update run_meta
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
    else:
        meta = {"app_name": app_name}

    if decision.decision == "approve":
        meta["status"] = "approved"
        meta["approved_at"] = datetime.now(timezone.utc).isoformat()
        meta["approved_by"] = "auditor_agent"
        section("Next Step")
        info("App approved. Ready to ship.")
    else:
        meta["status"] = "rejected"
        meta["rejected_at"] = datetime.now(timezone.utc).isoformat()
        meta["rejected_by"] = "auditor_agent"
        meta["rejection_reason"] = decision.reason
        meta["failure_category"] = decision.failure_category
        section("Next Step")
        info(decision.recommended_next_step)

    meta_path.write_text(json.dumps(meta, indent=2))

    if decision.confidence == "low":
        print()
        warn(f"Confidence is LOW -- review {out_path}")

    print()


def cmd_list():
    """List all apps and their current status."""
    banner("ALL APPS")

    if not RESULTS_DIR.exists():
        info("No apps found — factory hasn't run yet")
        return

    apps = [d for d in RESULTS_DIR.iterdir() if d.is_dir()]
    if not apps:
        info("No apps found")
        return

    STATUS_ICONS = {
        "running":           "⟳",
        "generated":         "◎",
        "validating":        "⟳",
        "awaiting_approval": "⚑",
        "approved":          "✓",
        "rejected":          "✗",
        "escalated":         "⚠",
        "error":             "!",
    }

    print()
    print(f"  {'APP NAME':<25} {'STATUS':<20} {'ITERATION'}")
    print(f"  {'-'*24} {'-'*19} {'-'*9}")

    for app_dir in sorted(apps):
        meta_path = app_dir / "run_meta.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text())
        status = meta.get("status", "unknown")
        icon = STATUS_ICONS.get(status, "?")
        iteration = meta.get("iteration", 0)
        print(f"  {app_dir.name:<25} {icon} {status:<18} {iteration}")

    print()


# ── Entry Point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Mobile Factory CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  start <app>   --spec <path>     Start the factory for a spec
  validate <app>                  Run feedback loop on generated code
  audit <app>                     Auto-approve or categorise failures
  status <app>                    Show current run status
  approve <app>                   Approve generated app for release
  reject <app>  --reason <text>   Reject and route back for revision
  list                            List all apps and statuses
        """
    )

    sub = parser.add_subparsers(dest="command")

    p_start = sub.add_parser("start")
    p_start.add_argument("app_name")
    p_start.add_argument("--spec", required=True)

    p_validate = sub.add_parser("validate")
    p_validate.add_argument("app_name")

    p_audit = sub.add_parser("audit")
    p_audit.add_argument("app_name")

    p_status = sub.add_parser("status")
    p_status.add_argument("app_name")

    p_approve = sub.add_parser("approve")
    p_approve.add_argument("app_name")

    p_reject = sub.add_parser("reject")
    p_reject.add_argument("app_name")
    p_reject.add_argument("--reason", default="No reason provided")

    sub.add_parser("list")

    args = parser.parse_args()

    if args.command == "start":
        cmd_start(args.app_name, args.spec)
    elif args.command == "validate":
        cmd_validate(args.app_name)
    elif args.command == "audit":
        cmd_audit(args.app_name)
    elif args.command == "status":
        cmd_status(args.app_name)
    elif args.command == "approve":
        cmd_approve(args.app_name)
    elif args.command == "reject":
        cmd_reject(args.app_name, args.reason)
    elif args.command == "list":
        cmd_list()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
