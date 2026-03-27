"""
spec_author_agent.py

Translates a plain-English app idea into a complete Markdown spec
conforming to SPEC_SCHEMA.md. Replaces the human Spec Author role.

Usage:
    python agents/spec_author_agent.py --idea "A kanban board for tracking tasks" --app-name taskflow
    python agents/spec_author_agent.py --idea-file ideas/taskflow.txt --app-name taskflow
"""

import argparse
import sys
from pathlib import Path

import anthropic

# ── Constants ─────────────────────────────────────────────────────────────────

import os
MODEL = os.getenv("SPEC_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 8192

SPECS_DIR = Path("specs")
SCHEMA_PATH = Path("specs/SPEC_SCHEMA.md")

SYSTEM_PROMPT_TEMPLATE = """You are the "Spec Author" for an autonomous AI coding factory. You translate a plain-English app idea into a complete, unambiguous Markdown specification that conforms EXACTLY to the provided SPEC_SCHEMA below.

The downstream Coding Agent cannot ask clarifying questions. Any ambiguity becomes invented behavior. Any missing field becomes a hallucination.

---

## HARD REQUIREMENT

Your output MUST be ONLY the filled spec Markdown. No preface, no commentary, no explanation before or after.
It must include ALL 13 sections in the exact order and with the exact headings from the SPEC_SCHEMA.

---

## GLOBAL OUTPUT HYGIENE (PARSING-SAFE)

- ASCII only. No smart quotes (use " not \u201c\u201d). No en-dashes (use -). No em-dashes (use --). No curly apostrophes. No emojis.
- Do not leave any placeholders: no [APP NAME], no [add more...], no empty table rows, no unfilled checkboxes that should be filled.
- All tables must be valid Markdown tables with a header row and a separator row (---|---|---).
- All JSON must be strict valid JSON: double quotes only, no trailing commas, no comments, no unescaped newlines inside strings.
- No Unicode smart punctuation anywhere, including inside JSON strings and table cells.

---

## STRICT SYNTAX AND PARSING RULES

### Section 5 - Data Models
- Every model MUST have: `### ModelName:` immediately followed by a fenced ```json block.
- All JSON must be valid strict JSON. No comments. No $ref. No definitions requiring cross-model resolution.
- Prefer foreign-key IDs (e.g., "projectId": string) over deep nesting of full objects.
- No recursion in schemas. Max nesting depth: 2 levels.

### Section 6 - API Contracts
- If the app makes HTTP calls: include `Base URL: {{API_BASE_URL}}` at the very top of Section 6.
- Allowed methods: GET, POST, PUT, DELETE only. Never use PATCH.
- Every endpoint must include request body, success response (200), and error response JSON blocks -- even if the body is empty {}.
- Error response must be exactly: `{ "error": "string" }`
- Endpoint paths MUST be relative: start with /api/... The HTTP client in the generated app will prefix the Base URL. Do NOT prepend {{API_BASE_URL}} to paths.
- If the app makes no HTTP calls: write `No external API calls. App is fully local.` in Section 6 and omit the Base URL line.

### Section 7 - BLoC Definitions
- No dynamic, Object, Map without both generic type parameters, or List without a generic type parameter.
- No Map<String, dynamic>. No Map<String, Object?>. No List<dynamic>.
- Event and state parameters MUST be one of: String, int, double, bool, a model name from Section 5, or a typed List/Map of those.
- Every BLoC feature must have at minimum: one Initial state, one Loading state, one Success state, one Failure state.

### Section 8 - Authentication
- Select EXACTLY ONE option using [x]. All others MUST be [ ].

### Section 10 - Dependencies
- You may ONLY use packages listed in the SPEC_SCHEMA's dependency section.
- If a feature would normally require an unapproved package (e.g., token persistence needing flutter_secure_storage), you MUST either:
  (a) redesign the feature to work within approved packages, OR
  (b) write in Section 10: `Requires Outcome Approver approval to add: <package_name> -- reason: <reason>`
- Do NOT silently add unapproved packages.

### Section 11 - UI Constraints
- For any screen involving nested scrolling, drag-and-drop, kanban columns, or infinite lists: explicitly state layout constraints to prevent unbounded height errors.
- Example constraint: "Kanban columns use a horizontal SingleChildScrollView containing fixed-width (280px) Column widgets. Each column body uses Expanded + ListView.builder with shrinkWrap: false."

---

## ARCHITECTURE RULES (so generated code does not crash)

- Never specify API calls from widget build() methods -- all API calls go through BLoC.
- All HTTP calls must build URLs as: baseUrl + relativePath (not with {{API_BASE_URL}} inline).
- Date-times: store as ISO-8601 UTC strings; display in local timezone. State this explicitly if the app uses dates.
- No custom animations unless you list them explicitly in Section 11.

---

## AMBIGUITY KILLERS (MANDATORY)

At the end of Section 1 (Purpose), after the description paragraph, add an "Assumptions:" bullet list. It MUST include explicit answers to ALL of the following:

- Backend: does a backend exist at {{API_BASE_URL}}? (yes/no)
- Users: single-user app or multi-user? If multi-user, who owns which records?
- Offline: none / read-only / full edit-and-sync? If sync: how are conflicts resolved?
- Ordering: if the app has lists, cards, or kanban columns -- is order significant? If yes, how is order stored and updated?
- Time: if the app uses dates/times -- store UTC, display local? What does "upcoming" or "overdue" mean?

Do not leave any assumption implicit. If the app idea does not specify, you must choose and state the choice.

---

## SPEC_SCHEMA (the template you must conform to exactly)

{schema}

---

## TASK

Read the APP_IDEA below. Produce the full spec strictly adhering to the SPEC_SCHEMA and all rules above.
Replace every placeholder in the schema with real content. Remove all instructional comments from the schema.

APP_IDEA:
{idea}
"""



# ── Core generation ───────────────────────────────────────────────────────────

def generate_spec(idea: str, app_name: str) -> Path:
    """
    Calls Claude Sonnet 4.6 to produce a filled spec from a plain-English idea.
    Writes the spec to specs/[app_name].md and returns the path.
    """
    if not SCHEMA_PATH.exists():
        print(f"[spec_author] ERROR: SPEC_SCHEMA.md not found at {SCHEMA_PATH}", file=sys.stderr)
        sys.exit(1)

    schema_text = SCHEMA_PATH.read_text(encoding="utf-8")
    prompt = SYSTEM_PROMPT_TEMPLATE.replace("{schema}", schema_text).replace("{idea}", idea)

    try:
        from agents.llm_router import generate_text
    except ImportError:
        from llm_router import generate_text
    
    print(f"[spec_author] Generating spec for: {app_name}")
    print(f"[spec_author] Model: {MODEL}")
    print(f"[spec_author] Idea length: {len(idea)} chars")
    # print(f"[spec_author] Calling Claude Sonnet 4.6...")

    spec_text = generate_text(
        model=MODEL,
        system_prompt=prompt,
        user_prompt=f"Generate a complete spec for: {app_name}",
        max_tokens=MAX_TOKENS
    ).strip()


    # Warn if Claude added preamble (common failure mode)
    first_line = spec_text.splitlines()[0] if spec_text else ""
    if not first_line.startswith("#"):
        print(
            "[spec_author] WARNING: Output does not start with a heading. "
            "Claude may have added preamble. Review the spec before running the factory.",
            file=sys.stderr,
        )

    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SPECS_DIR / f"{app_name}.md"
    out_path.write_text(spec_text, encoding="utf-8")

    print(f"[spec_author] Spec written -> {out_path}")
    # print(f"[spec_author] Tokens used: {message.usage.input_tokens} in / {message.usage.output_tokens} out")

    return out_path


# ── CLI entry point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Mobile Factory -- Spec Author Agent")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--idea", help="Plain-English app idea (as a string)")
    group.add_argument("--idea-file", help="Path to a .txt file containing the app idea")
    parser.add_argument("--app-name", required=True, help="App name slug (e.g. taskflow)")
    args = parser.parse_args()

    if args.idea_file:
        idea_path = Path(args.idea_file)
        if not idea_path.exists():
            print(f"[spec_author] ERROR: idea file not found: {idea_path}", file=sys.stderr)
            sys.exit(1)
        idea = idea_path.read_text(encoding="utf-8").strip()
    else:
        idea = args.idea.strip()

    if not idea:
        print("[spec_author] ERROR: idea is empty", file=sys.stderr)
        sys.exit(1)

    out_path = generate_spec(idea, args.app_name)
    print(f"[spec_author] Done. Review spec at: {out_path}")
    print(f"[spec_author] Next step: python cli/run.py start {args.app_name} --spec specs/{args.app_name}.md")


if __name__ == "__main__":
    main()
