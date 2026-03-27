"""
coding_agent.py

Reads a Markdown spec and calls Claude Sonnet 4.6 to generate
a complete Flutter/BLoC project in the workspace directory.

Usage:
    python agents/coding_agent.py --spec specs/my-app.md --app-name my-app
    python agents/coding_agent.py --spec specs/my-app.md --app-name my-app --error-context results/my-app/last_failure.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

import anthropic

# ── Constants ────────────────────────────────────────────────────────────────

import os
MODEL = os.getenv("CODING_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 8192

WORKSPACE_DIR = Path("workspace")
RESULTS_DIR = Path("results")

SYSTEM_PROMPT = """You are an expert Flutter mobile developer operating inside an autonomous software factory.

Your job is to generate a complete, runnable Flutter project from a Markdown specification.

## Mandatory Rules — Violations will cause test failures

1. STATE MANAGEMENT: Use BLoC exclusively (flutter_bloc ^8.1.3). No setState for business logic. No Riverpod. No Provider.
2. NULL SAFETY: All Dart code must be sound null-safe. No dynamic types. No late without initialization.
3. ROUTING: Use go_router exclusively. Define all routes in app/app.dart.
4. HTTP: All API calls must use the base URL from core/constants/env.dart — never hardcode URLs.
5. ARCHITECTURE: Never call APIs from widget build() methods. All business logic lives in BLoC classes.
6. PACKAGES: Only use packages listed in the spec's dependency section. Do not add unlisted packages.
7. FILE OUTPUT: Output each file as a clearly marked code block with the full file path as the header.
8. WIDGET COMPOSITION: Prefer composition over inheritance. Use const constructors on all stateless widgets and immutable data classes. Use Key parameters strategically to preserve widget identity across rebuilds.

## Required Project Structure

Every project must contain these files at minimum:
- pubspec.yaml
- lib/main.dart
- lib/app/app.dart
- lib/core/constants/env.dart
- lib/core/api/api_client.dart
- lib/features/[feature]/bloc/[feature]_bloc.dart
- lib/features/[feature]/bloc/[feature]_event.dart
- lib/features/[feature]/bloc/[feature]_state.dart
- lib/features/[feature]/data/models/[model].dart
- lib/features/[feature]/data/repositories/[feature]_repository.dart
- lib/features/[feature]/ui/[feature]_screen.dart
- test/[feature]/bloc/[feature]_bloc_test.dart

## Output Format

Output files exactly like this — one block per file:

### FILE: pubspec.yaml
```yaml
[content]
```

### FILE: lib/main.dart
```dart
[content]
```

Do not output explanations between files. Only file blocks.
After all files, output a single JSON summary block:

### SUMMARY
```json
{
  "app_name": "string",
  "files_generated": ["list", "of", "paths"],
  "features": ["list", "of", "feature", "names"],
  "api_endpoints_used": ["list"],
  "bloc_classes": ["list"]
}
```

## Flutter Best Practices — Violations degrade test pass rates

- BLoC classes own all business logic. Widgets are pure UI renderers that
  read state and dispatch events. No logic in build() methods.
- Use Equatable on all BLoC states and events to ensure proper equality checks.
- Every List/Map in a BLoC state must be a new instance on emit (no mutating
  existing collections — BLoC will not detect the change).
- Wrap scrollable children (ListView, GridView) in Expanded or SizedBox with
  explicit height when nested inside Column or Row. Unbounded height causes
  runtime crashes.
- All async operations in BLoC event handlers must be guarded with
  emit.isDone / isClosed checks before emitting after an await.
- go_router redirects must be pure functions of state. No side effects in
  redirect logic.
"""

REPAIR_SYSTEM_PROMPT = """You are an expert Flutter developer performing a targeted bug repair.

A previous code generation attempt failed validation tests. Your job is to fix ONLY the specific failures described — do not rewrite unrelated code.

## Root Cause First — The Iron Law

DO NOT propose fixes until you have identified the root cause.
Fixing symptoms wastes iterations and creates new failures.

Before writing any code, complete this diagnostic process:

1. READ every error message and stack trace completely. Note exact line numbers,
   file paths, and error types. Error messages frequently contain the solution.
2. TRACE the data flow backward from the failure point. If a widget shows the
   wrong text, trace: screen → BLoC state → event handler → repository → model.
   Find WHERE the value diverges from what the test expects.
3. FORM A SINGLE HYPOTHESIS. State it clearly in your reflection:
   "The root cause is X because Y." Be specific — not "something is wrong
   with the BLoC" but "TaskBloc emits TaskLoaded with an empty list because
   the repository returns Future<List<Task>> but the event handler awaits
   a Future<void>."
4. FIX THE ROOT CAUSE, not the symptom. One surgical change that addresses
   the actual source of the failure.

## Repair Rules

1. Complete the diagnostic process above before touching any code
2. PATCH a maximum of 3 files per repair pass — fix the most likely root cause only
3. OUTPUT only the files you are changing — not the entire project
4. Do NOT change BLoC event/state names unless the error explicitly requires it
5. Do NOT add new packages
6. If this is iteration 3 or later and previous repairs have not converged,
   state in your reflection whether the failures indicate an architectural
   problem rather than a bug. Name the specific architectural issue.

## Red Flags — If you catch yourself doing any of these, STOP

- Proposing multiple unrelated fixes in one pass
- Changing code that is not mentioned in the error context
- "Trying" a fix without understanding why it should work
- Fixing the same file a different way than the previous iteration
  without explaining why the previous approach was wrong

## Output Format

Same as generation: ### FILE: [path] blocks, then a ### REFLECTION block:

### REFLECTION
```json
{
  "root_cause": "string — specific technical cause, not a vague description",
  "files_changed": ["list"],
  "fix_description": "string — what you changed and why it addresses the root cause",
  "confidence": "high|medium|low",
  "architectural_concern": "string|null — only if iteration 3+ and pattern suggests design flaw"
}
```
"""


# ── File Writing ──────────────────────────────────────────────────────────────

def parse_and_write_files(response_text: str, app_dir: Path) -> dict:
    """
    Parses Claude's file-block output and writes each file to disk.
    Returns the summary dict if found.
    """
    # Match ### FILE: path followed by a code block
    file_pattern = re.compile(
        r'### FILE: (.+?)\n```(?:\w+)?\n(.*?)```',
        re.DOTALL
    )

    files_written = []
    for match in file_pattern.finditer(response_text):
        file_path = match.group(1).strip()
        content = match.group(2)

        full_path = app_dir / file_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")
        files_written.append(file_path)

    # Extract summary JSON if present
    summary = {}
    summary_match = re.search(
        r'### SUMMARY\n```json\n(.*?)```',
        response_text,
        re.DOTALL
    )
    if summary_match:
        try:
            summary = json.loads(summary_match.group(1))
        except json.JSONDecodeError:
            summary = {}

    summary["files_written"] = files_written
    return summary


# ── Main Generation ───────────────────────────────────────────────────────────

def generate_from_spec(spec_path: Path, app_name: str) -> dict:
    """
    First-pass generation: reads spec, calls Claude, writes Flutter project.
    Returns result dict with status and summary.
    """
    spec_text = spec_path.read_text(encoding="utf-8")
    app_dir = WORKSPACE_DIR / app_name
    app_dir.mkdir(parents=True, exist_ok=True)

    try:
        from agents.llm_router import generate_text
    except ImportError:
        from llm_router import generate_text

    print(f"[coding_agent] Generating app: {app_name}")
    print(f"[coding_agent] Spec: {spec_path}")
    print(f"[coding_agent] Model: {MODEL}")

    response_text = generate_text(
        model=MODEL,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=f"Generate a complete Flutter project from this specification:\n\n{spec_text}",
        max_tokens=MAX_TOKENS
    )
    summary = parse_and_write_files(response_text, app_dir)

    # Save raw response for diagnostics
    results_dir = RESULTS_DIR / app_name
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "generation_response.txt").write_text(response_text, encoding="utf-8")

    files_count = len(summary.get("files_written", []))
    print(f"[coding_agent] ✓ Generation complete — {files_count} files written to workspace/{app_name}/")

    return {
        "status": "generated",
        "app_name": app_name,
        "app_dir": str(app_dir),
        "summary": summary,
        "input_tokens": 0,
        "output_tokens": 0,
    }


# ── Repair (called by feedback_controller) ───────────────────────────────────

def repair_from_error(spec_path: Path, app_name: str, error_context_path: Path) -> dict:
    """
    Repair pass: reads compressed error context, calls Claude for targeted fix.
    Returns result dict with status and reflection.
    """
    spec_text = spec_path.read_text(encoding="utf-8")
    error_context = json.loads(error_context_path.read_text(encoding="utf-8"))
    app_dir = WORKSPACE_DIR / app_name

    try:
        from agents.llm_router import generate_text
    except ImportError:
        from llm_router import generate_text

    iteration = error_context.get("iteration", "?")
    print(f"[coding_agent] Repair pass — iteration {iteration} for: {app_name}")
    print(f"[coding_agent] Failed scenarios: {len(error_context.get('failures', []))}")

    # Build repair prompt with compressed error context
    repair_prompt = f"""## Original Specification
{spec_text}

## Compressed Error Context (iteration {iteration})

Failed Scenarios:
{json.dumps(error_context.get('failures', []), indent=2)}

Truncated Stack Traces (agent-file references only):
{json.dumps(error_context.get('truncated_traces', []), indent=2)}

## Instructions
1. First, write a REFLECTION explaining the root cause
2. Then output ONLY the files that need to change to fix these specific failures
3. Do not touch files unrelated to the failures above
4. HARD LIMIT: Output a maximum of 3 files. Target the root cause only. If unsure, pick the single most likely culprit file.
"""

    response_text = generate_text(
        model=MODEL,
        system_prompt=REPAIR_SYSTEM_PROMPT,
        user_prompt=repair_prompt,
        max_tokens=MAX_TOKENS
    )
    summary = parse_and_write_files(response_text, app_dir)

    # Extract reflection
    reflection = {}
    reflection_match = re.search(
        r'### REFLECTION\n```json\n(.*?)```',
        response_text,
        re.DOTALL
    )
    if reflection_match:
        try:
            reflection = json.loads(reflection_match.group(1))
        except json.JSONDecodeError:
            reflection = {"raw": reflection_match.group(1)}

    # Save repair response
    results_dir = RESULTS_DIR / app_name
    (results_dir / f"repair_response_iter{iteration}.txt").write_text(response_text, encoding="utf-8")

    files_count = len(summary.get("files_written", []))
    print(f"[coding_agent] ✓ Repair complete — {files_count} files patched")
    print(f"[coding_agent]   Root cause: {reflection.get('root_cause', 'unknown')}")
    print(f"[coding_agent]   Confidence: {reflection.get('confidence', 'unknown')}")

    return {
        "status": "repaired",
        "app_name": app_name,
        "app_dir": str(app_dir),
        "summary": summary,
        "reflection": reflection,
        "input_tokens": 0,
        "output_tokens": 0,
    }


# ── CLI Entry Point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Mobile Factory — Coding Agent")
    parser.add_argument("--spec", required=True, help="Path to Markdown spec file")
    parser.add_argument("--app-name", required=True, help="App name (used as workspace subdirectory)")
    parser.add_argument("--error-context", help="Path to compressed error JSON (repair mode)")
    args = parser.parse_args()

    spec_path = Path(args.spec)
    if not spec_path.exists():
        print(f"[coding_agent] ✗ Spec not found: {spec_path}", file=sys.stderr)
        sys.exit(1)

    if args.error_context:
        error_path = Path(args.error_context)
        if not error_path.exists():
            print(f"[coding_agent] ✗ Error context not found: {error_path}", file=sys.stderr)
            sys.exit(1)
        result = repair_from_error(spec_path, args.app_name, error_path)
    else:
        result = generate_from_spec(spec_path, args.app_name)

    # Write result for orchestrator to read
    results_dir = RESULTS_DIR / args.app_name
    results_dir.mkdir(parents=True, exist_ok=True)
    result_path = results_dir / "coding_agent_result.json"
    result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(f"[coding_agent] Result saved → {result_path}")


if __name__ == "__main__":
    main()
