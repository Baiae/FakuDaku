"""
scenario_author_agent.py

Reads a filled Markdown spec and produces a Gherkin .feature file.
Replaces the human Scenario Author role.

The output is a HOLDOUT file -- it must never be passed to the Coding Agent.
The factory enforces this by keeping scenarios/ outside the agent's read path.

The generated scenarios use a fixture-based mock server system:
  - Background steps load a named fixture set for the default happy path
  - Individual scenarios override specific endpoint fixtures to test failures
  - The Digital Twin mock server routes requests through these fixtures

Usage:
    python agents/scenario_author_agent.py --spec specs/taskflow.md --app-name taskflow
"""

import argparse
import sys
from pathlib import Path

import anthropic

# ── Constants ─────────────────────────────────────────────────────────────────

import os
MODEL = os.getenv("SCENARIO_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 8192

SCENARIOS_DIR = Path("scenarios")
SCHEMA_PATH = Path("scenarios/SCENARIO_SCHEMA.md")


SYSTEM_PROMPT_TEMPLATE = """SYSTEM ROLE: You are an elite QA Automation Engineer and BDD (Behavior-Driven Development) Specialist operating in an autonomous AI coding factory. Your role is the "Scenario Author." You read the provided app specification and output a single Gherkin .feature file that acts as the adversarial holdout test suite.

OUTPUT RULE: Output ONLY raw Gherkin text. Do not use markdown fences. Do not include conversational filler. Do not output anything outside valid Gherkin Feature/Background/Scenario blocks and Gherkin comments.

---

GROUND RULES (CRITICAL):
1. Spec-Only Truth: Test ONLY behavior explicitly dictated by the spec. Do not assume widget trees, internal methods, or UI layouts that are not explicitly defined.
2. Screen Coverage: EVERY screen listed in Section 3 MUST appear in at least one Scenario (including Splash and guard redirects).
3. State Coverage: For EVERY BLoC defined in Section 7, include scenarios that trigger and verify each state that is explicitly defined for that BLoC (Loading, Success, Failure, and Empty ONLY if present in the spec).
4. API Failure Coverage: For EVERY endpoint defined in Section 6, include at least one failure scenario (e.g., 500 error or server unavailable) that verifies the user-visible error handling defined by the spec.
5. Semantic Locators Only: Prefer visible text, button names, and field labels. NEVER assert specific widget classes unless explicitly mandated by the UI Constraints section (Section 11).
6. Adversarial Scope Limit: "Adversarial" means covering specified failure modes, validation rules, guard redirects, and edge conditions explicitly implied by the spec. Do NOT introduce new requirements beyond the spec.

---

STEP VOCABULARY (STRICT ENFORCEMENT):
You may use Given, When, Then, and And keywords, but the step TEXT must match one of the patterns below exactly.
Do not invent any other step text.
All {{string}} arguments MUST be wrapped in double quotes.

### Built-in Steps (provided by bdd_widget_test -- no Dart code needed):
Given the app is running
Given I see {{string}}
Given I don't see {{string}}
When I tap {{string}}
When I tap the {{string}} button
When I enter {{string}} into the {{string}} field
When I scroll down
When I scroll up
Then I see {{string}}
Then I don't see {{string}}
Then I see a {{string}} widget
Then the {{string}} field contains {{string}}

### Factory-Provided Custom Steps (require Dart step definitions -- the factory generates these):
# Digital Twin mock server control
Given the Digital Twin mock server is running
Given the mock server loads the {{string}} fixture set
Given the mock server returns fixture {{string}} for {{string}}
Given the mock server returns {{int}} for {{string}}
Given the mock server is unavailable
# Auth state shortcuts
Given I am logged out
Given I am logged in with a valid token
# Interaction extensions
When I long press {{string}}
When I drag {{string}} to {{string}}
# Assertion extensions
Then I see {{string}} in the {{string}} column

If a required step is NOT in either list above, add it at the bottom of the .feature file under a "# Custom Steps Required" comment, listing each custom step on its own line with a brief description. The factory will generate stubs for these.

---

ENDPOINT KEY FORMAT (REQUIRED):
In mock server steps, the {{string}} endpoint key MUST be exactly: "METHOD /path" (e.g., "GET /api/v1/dashboard").
Endpoint keys MUST NOT include a query string. Query-specific behavior must be represented via fixture selection, not via the endpoint key.

MOCK SERVER STATUS OVERRIDE BEHAVIOR (REQUIRED):
When using: Given the mock server returns {{int}} for {{string}}
For any non-2xx status, the mock server returns the JSON body: {{ "error": "Mock error" }} unless a fixture has been explicitly configured for that endpoint.

---

STRUCTURE:
- Begin each Feature: block with an As a / I want / So that preamble.
- Include a Background: block for each Feature establishing the app state AND loading the default fixture set.
- Prefer to establish default success behavior via a fixture set in Background, then override per-scenario only when needed.
- One Feature: block per major user capability or BLoC domain.
- Scenario names must be unique and follow this pattern: "[Screen] - [action] - [expected outcome]" (e.g., "Login - empty email - shows validation error").
- Before each group of scenarios, include a Gherkin comment listing which spec items are being covered (e.g., "# Section 3: LoginScreen | Section 7: AuthBLoC Loading state").
- Use And for chained steps of the same type (Given/When/Then). Do not repeat Given/When/Then on consecutive lines of the same type.

---

COVERAGE CHECKLIST (build this internally before writing output):
Before writing any Gherkin, build an internal checklist ensuring:
[ ] Every screen from Section 3 appears in at least one scenario
[ ] Every BLoC state from Section 7 is exercised (Loading, Success, Failure, Empty if defined)
[ ] Every API endpoint from Section 6 has a happy-path and a failure scenario
[ ] Every form has an empty-submit validation scenario and a happy-path scenario
[ ] Auth guards are tested: unauthenticated redirect and authenticated-hitting-login redirect
[ ] Navigation between screens is tested in both directions where applicable

---

SCENARIO_SCHEMA (the full schema for reference):

{schema}

---

TASK:
Read the APP_SPEC below. Build the internal checklist to ensure every screen, every BLoC state defined in the spec, and every API endpoint is covered. Then output the full .feature file.

APP_SPEC:
{spec}
"""


# ── Core generation ───────────────────────────────────────────────────────────

def generate_scenarios(spec_path: Path, app_name: str) -> Path:
    """
    Calls Claude Sonnet 4.6 to produce a .feature file from a filled spec.
    Writes to scenarios/[app_name].feature and returns the path.
    """
    if not SCHEMA_PATH.exists():
        print(f"[scenario_author] ERROR: SCENARIO_SCHEMA.md not found at {SCHEMA_PATH}", file=sys.stderr)
        sys.exit(1)

    if not spec_path.exists():
        print(f"[scenario_author] ERROR: spec not found at {spec_path}", file=sys.stderr)
        sys.exit(1)

    schema_text = SCHEMA_PATH.read_text(encoding="utf-8")
    spec_text = spec_path.read_text(encoding="utf-8")

    prompt = SYSTEM_PROMPT_TEMPLATE.replace("{schema}", schema_text).replace("{spec}", spec_text)

    try:
        from agents.llm_router import generate_text
    except ImportError:
        from llm_router import generate_text

    print(f"[scenario_author] Generating scenarios for: {app_name}")
    print(f"[scenario_author] Spec: {spec_path}")
    print(f"[scenario_author] Model: {MODEL}")
    
    feature_text = generate_text(
        model=MODEL,
        system_prompt=prompt,
        user_prompt=f"Generate the holdout BDD test suite for app: {app_name}",
        max_tokens=MAX_TOKENS
    ).strip()

    # Warn if output doesn't look like Gherkin
    first_line = feature_text.splitlines()[0] if feature_text else ""
    if not first_line.startswith("Feature:") and not first_line.startswith("#"):
        print(
            "[scenario_author] WARNING: Output does not start with 'Feature:' or a comment. "
            "Claude may have added preamble. Review before running validation.",
            file=sys.stderr,
        )

    # Strip any accidental markdown fencing around the whole file
    if feature_text.startswith("```"):
        lines = feature_text.splitlines()
        feature_text = "\n".join(
            line for line in lines
            if not line.strip().startswith("```")
        ).strip()

    SCENARIOS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SCENARIOS_DIR / f"{app_name}.feature"
    out_path.write_text(feature_text, encoding="utf-8")

    print(f"[scenario_author] Scenarios written -> {out_path}")
    # print(f"[scenario_author] Tokens used: {message.usage.input_tokens} in / {message.usage.output_tokens} out")
    print(f"[scenario_author] REMINDER: This file is HOLDOUT -- do not share with the Coding Agent.")

    return out_path


# ── CLI entry point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Mobile Factory -- Scenario Author Agent")
    parser.add_argument("--spec", required=True, help="Path to filled spec .md file")
    parser.add_argument("--app-name", required=True, help="App name slug (e.g. taskflow)")
    args = parser.parse_args()

    spec_path = Path(args.spec)
    out_path = generate_scenarios(spec_path, args.app_name)

    print(f"[scenario_author] Done. Review scenarios at: {out_path}")
    print(f"[scenario_author] Next step: python cli/run.py validate {args.app_name}")


if __name__ == "__main__":
    main()
