import os

handoff_file = "HANDOFF.md"

tree = """./.askpass.sh
./.env
./.gitignore
./HANDOFF.md
./agents/__init__.py
./agents/auditor_agent.py
./agents/coding_agent.py
./agents/feedback_controller.py
./agents/scenario_author_agent.py
./agents/spec_author_agent.py
./agents/validation_harness.py
./cli/run.py
./docs/ARCHITECTURE.md
./docs/USER_MANUAL.md
./docs/diagrams/architecture_overview.drawio
./docs/diagrams/architecture_overview.drawio.svg
./docs/images/Screen Shot 2026-02-20 at 8.35.43 AM.png
./docs/images/Screen Shot 2026-02-20 at 8.36.02 AM.png
./docs/images/Screen Shot 2026-02-20 at 8.36.35 AM.png
./docs/images/decision_gate_flow.png
./docs/images/run_lifecycle_state.png
./relocate_cache.sh
./requirements-dev.txt
./requirements.txt
./scenarios/SCENARIO_SCHEMA.md
./setup_ubuntu.sh
./specs/SPEC_SCHEMA.md
./specs/taskflow.md
./twins/__init__.py
./twins/fixture_mock.py
./twins/twin_manager.py"""

bullet_points = """### Necessary Changes for v2.2.2 Overhaul

**1. `feedback_controller.py`**
- **Iteration Limit Pre-check**: Implement explicit check against `iteration_limit` from `controller_state.json` (Section 9).
- **Oscillation Detection**: Add "Stagnation" check (3 consecutive iterations with no Net Improvement) in addition to hash recurrence (Section 9.1).
- **Routing Logic**: Update routing rules to use `hard_constraint_violations` and `drift_signals` from `auditor_report.json` to trigger `AUTO_ROLLBACK`, `WARN`, `OK`, or `HALT_ESCALATE` (Section 9).
- **Auditor Spot-Check**: Implement round-robin deterministic spot-check of one metric per iteration and record mismatches (Section 6).
- **State Management**: Switch to managing `controller_state.json` exclusively, and generate `rollback_record.json` or `escalation_report.json` upon failure escalations.

**2. `auditor_agent.py`**
- **Schema Overhaul**: Change output to match `auditor_report.json` schema exactly (Section 7.1).
- **Analysis Execution**: Implement AST parsing (Section 5.2) and Traceability mapping (Section 5.3) for constraints like `BLOC-D-01` to `BLOC-D-06` and `SPEC-D-01`. The current LLM-only based approach is explicitly forbidden by the new rules.
- **Metric Collection**: Implement generation of deterministic metrics like `spec_clause_coverage`, `max_cyclomatic`, `churn_ratio_dart_to_feature`, etc., for the report.
- **Signal Catalog Emission**: Map detected anomalies onto the specific signals in Section 3 (`CRIT`/`MAJOR`/`WARN` and `HARD_CONSTRAINT`/`DRIFT`).

**3. `coding_agent.py`**
- **Pre-Flight Static Gates**: Add logic to run static checks (Section 8) on emitted `.dart` files before passing to the build/test loop. Reject generation if fatal violations (e.g., `setState` in wrong contexts, `dynamic` types, router violations) occur.
- **Strict Boot Prompt**: Catch the "Genesis recovery" condition when no Green-Compatible Commit exists, and use the Strict Architecture Boot Prompt (Section 2.3).
- **Command Restraint**: Ensure any internal tool calling rigidly respects the allowlist (Section 11).

**4. `spec_author_agent.py` & `scenario_author_agent.py`**
- No major functional logic rewrites needed at this level based on v2.2.2, as their outputs are validated downstream. However, ensure they do not perform un-allowed environment setup or commands out of scope."""

schema_files_info = """### Existing Config/Schema Files
- `specs/SPEC_SCHEMA.md` (Exists)
- `scenarios/SCENARIO_SCHEMA.md` (Exists)
- *Note: No existing `auditor_report.json`, `controller_state.json`, `rollback_record.json`, or `escalation_report.json` templates exist in the project yet. They must be newly constructed mapping exactly to Section 7 of the v2.2.2 rules.*"""

agent_filepaths = [
    "agents/coding_agent.py",
    "agents/auditor_agent.py",
    "agents/feedback_controller.py",
    "agents/spec_author_agent.py",
    "agents/scenario_author_agent.py"
]

with open(handoff_file, "w") as f:
    f.write("# Dark Factory v2.2.2 Overhaul Handoff\n\n")
    f.write("## 1. Project Tree\n```text\n")
    f.write(tree.strip() + "\n```\n\n")
    
    f.write("## 2. Existing Config/Schema Files\n")
    f.write(schema_files_info.strip() + "\n\n")
    
    f.write("## 3. Targeted Changes\n")
    f.write(bullet_points.strip() + "\n\n")
    
    f.write("## 4. Current Agent File Contents\n\n")
    
    for fp in agent_filepaths:
        f.write(f"### `{fp}`\n```python\n")
        try:
            with open(fp, "r") as code_f:
                f.write(code_f.read().strip())
        except Exception as e:
            f.write(f"# Error reading {fp}: {e}")
        f.write("\n```\n\n")
