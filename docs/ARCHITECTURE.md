# Mobile Software Factory — Architecture Documentation

> **Living document.** Updated as the system evolves.
> Last updated: Milestone 2 — Scenario Author Agent + Fixture System

---

## Overview

A fully autonomous multi-agent software factory that accepts a plain-English app idea and produces a validated Flutter mobile application. All three former human roles (Spec Author, Scenario Author, Outcome Approver) are now agent-replaceable. The only required human action is the final ship/no-ship decision.

```
Intent Layer (Human provides idea; agents do the rest)
    |
    +-- spec_author_agent.py    -> translates plain-English idea -> specs/[app].md
    +-- scenario_author_agent.py -> writes scenarios/[app].feature  (HOLDOUT)
    +-- Outcome Approver         -> reviews diagnostic_report.json -> approve/reject
          |
          v
Software Factory (Fully Automated)
    |
    +-- coding_agent.py         -> Calls Claude Sonnet 4.6 -> generates Flutter/BLoC project
    +-- validation_harness.py   -> flutter test --machine -> parses JSON stream
    +-- feedback_controller.py  -> Reflect-Refine loop -> escalates or surfaces to approver
          |
          v
Digital Twin (Fixture-Based Mock Server)
    +-- twins/fixture_mock.py   -> Single FastAPI catch-all with fixture routing
    +-- twins/twin_manager.py   -> Subprocess lifecycle (start/stop/purge)
          |
          v
Output: workspace/[app]/ -- validated Flutter project
        results/[app]/diagnostic_report.json -- full audit trail
```

---

## Execution Environment

| Layer | Technology | Notes |
|---|---|---|
| Host machine | Mac mini (Late 2014, 8GB RAM) | Dev editing, Claude.ai interface |
| VM | UTM + Ubuntu Server 24.04 (headless) | ~3GB RAM allocation, SSH access |
| Containers | Docker inside Ubuntu VM | Agent sandbox, Principle of Least Privilege |
| Python env | virtualenv inside Docker | Isolated deps per container |

All agent execution happens inside Docker containers within the Ubuntu VM. The Mac host never executes agent code directly.

---

## Human Roles

### Spec Author -> **Replaced by spec_author_agent.py**

- You provide a plain-English app idea (a paragraph or a `.txt` file)
- `spec_author_agent.py` calls Claude Sonnet 4.6 and writes `specs/[app].md`
- The agent enforces all schema rules, ambiguity-killers, and governance constraints
- **You should review the output spec before proceeding** -- the agent may make product decisions you want to override

### Scenario Author -> **Replaced by scenario_author_agent.py**

- You provide the filled spec (`specs/[app].md`)
- `scenario_author_agent.py` calls Claude Sonnet 4.6 and writes `scenarios/[app].feature`
- The agent derives coverage from the spec: every screen, every BLoC state, every API endpoint (happy + failure path), every form field
- Scenarios use a **fixture-based mock server system** -- Background loads a fixture set, individual scenarios override specific endpoints
- The output is **holdout** -- the agent enforces this; the file is never passed to the Coding Agent
- **You should review the output scenarios before running validation**

### Outcome Approver (Ship Authority)

- Reviews `results/[app-name]/diagnostic_report.json`
- Evaluates: test coverage, iteration log, agent reflection summaries, final code state
- Runs: `python cli/run.py approve [app]` or `python cli/run.py reject [app]`

---

## Agent Components

### spec_author_agent.py

- **Input:** Plain-English app idea (string or `.txt` file)
- **Model:** Claude Sonnet 4.6 (`claude-sonnet-4-6`)
- **Output:** `specs/[app].md` -- fully populated spec conforming to `SPEC_SCHEMA.md`
- **Constraints imposed on agent:**
  - ASCII-only output (no smart quotes, em-dashes, curly apostrophes)
  - All JSON must be strict valid JSON (no comments, no trailing commas)
  - Endpoint paths must be relative (no `{{API_BASE_URL}}` inline)
  - Only approved packages from SPEC_SCHEMA may be used; unapproved packages require explicit Outcome Approver note
  - Section 1 must include an "Assumptions:" bullet list covering backend, users, offline, ordering, and time semantics
  - Exactly one authentication option selected with `[x]`
  - Allowed HTTP methods: GET, POST, PUT, DELETE only (no PATCH)

### scenario_author_agent.py

- **Input:** Filled spec (`specs/[app].md`)
- **Model:** Claude Sonnet 4.6 (`claude-sonnet-4-6`)
- **Output:** `scenarios/[app].feature` -- Gherkin BDD test file (holdout)
- **Coverage derived from spec:**
  - Every screen in Section 3 -> at least one scenario
  - Every BLoC state in Section 7 -> Loading, Success, Failure each exercised
  - Every API endpoint in Section 6 -> happy path + failure path
  - Every form -> all fields validated (empty submit), plus happy path
  - Auth guards -> unauthenticated redirect, authenticated-hitting-login redirect
- **Fixture system:**
  - Background loads a named fixture set for default happy-path API responses
  - Per-scenario overrides set specific endpoint failures (`Given the mock server returns {int} for {string}`)
  - Endpoint keys use `"METHOD /path"` format (e.g., `"POST /api/auth/login"`)
- **Safety:** strips accidental markdown fencing; warns if output doesn't start with `Feature:`
- **Never passes output to the Coding Agent** -- architecturally enforced

### auditor_agent.py

- **Input:** `results/[app]/diagnostic_report.json`
- **Model:** Claude Sonnet 4.6 (slow path only)
- **Output:** `results/[app]/auditor_decision.json`
- **Decision routing:**
  - **FAST PATH:** `all_passed: true`, no escalation -> approve immediately (no LLM call)
  - **SLOW PATH:** any failure or escalation -> LLM categorises root cause
- **Hard constraint (code-enforced, not prompt):** `all_passed: false` always produces `decision: reject`. The LLM only determines category, confidence, and recommended next step.
- **Failure categories:** `spec_ambiguity`, `coding_agent`, `scenario_coverage`, `unrecoverable`
- **Confidence levels:** `high` (consistent reflections), `medium` (multiple fix attempts), `low` (contradictory or opaque)

### coding_agent.py

- **Input:** Markdown spec + (on retry) compressed error context
- **Model:** Claude Sonnet 4.6 (`claude-sonnet-4-6`)
- **Output:** Flutter project written to `workspace/[app]/`
- **Constraints imposed on agent:**
  - Must use BLoC state management
  - Must use sound null safety
  - All HTTP calls must target localhost Digital Twin endpoints
  - No package installs outside pre-vetted `pubspec.yaml` template

### validation_harness.py

- **Input:** Path to generated Flutter project
- **Mechanism:** `subprocess.run(['flutter', 'test', '--machine', ...])`
- **Output:** Structured pass/fail payload -- parsed from `--machine` JSON stream
- **Stack trace trimming:** Removes Flutter engine frames (`package:flutter/`, `dart:async`, etc.)
- **Build error detection:** Non-zero exit with no test events produces a synthetic build-error failure
- **Never shows raw stdout to agent** -- only the structured payload goes to feedback_controller

### feedback_controller.py

- **Input:** Failure payload from validation_harness
- **Loop logic:**
  1. **Error truncation** -- strips Flutter engine frames, keeps only agent-file references
  2. **Reflect phase** -- agent must output diagnostic paragraph before touching code
  3. **Refine phase** -- agent applies targeted patches only
  4. **Oscillation check** -- SHA256 hash of workspace files; if hash seen before -> ESCALATE
  5. **Max iterations** -- default 5 -> ESCALATE if exceeded
- **Twin lifecycle:** Starts mock server before loop, purges state between iterations, stops on exit
- **On escalation:** generates `diagnostic_report.json` and routes to Outcome Approver

---

## Digital Twin — Fixture-Based Mock Server

All external services are simulated by a single fixture-aware mock server (`twins/fixture_mock.py`).

### How It Works

| Concept | Description |
|---|---|
| Fixture set | Named collection of endpoint -> response mappings (e.g., `"taskflow_happy"`) |
| Endpoint key | `"METHOD /path"` -- exact match with path parameter support |
| Default | Unconfigured endpoints return `501 {"error": "No fixture configured"}` |
| Override | Per-scenario: `Given the mock server returns 500 for "POST /api/auth/login"` |
| Reset | `/admin/reset` clears all fixtures between feedback loop iterations |

### Admin Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /admin/load-fixture-set` | Load a named fixture set (`{"name": "taskflow_happy"}`) |
| `POST /admin/set-fixture` | Override one endpoint (`{"endpoint": "GET /api/tasks", "status": 500}`) |
| `POST /admin/reset` | Clear all state (called between iterations) |
| `GET /admin/state` | Debug: inspect current fixture config |

**Critical:** All Flutter app environment variables point to `localhost:8001`. Fixture state is wiped between every feedback loop iteration to prevent hallucination bleed.

---

## Generated App Architecture (Flutter)

All generated apps must conform to:

```
lib/
+-- main.dart
+-- app/
|   +-- app.dart              # Root widget, routing setup
+-- features/
|   +-- [feature]/
|       +-- bloc/
|       |   +-- [feature]_bloc.dart
|       |   +-- [feature]_event.dart
|       |   +-- [feature]_state.dart
|       +-- data/
|       |   +-- models/
|       |   +-- repositories/
|       +-- ui/
|           +-- [feature]_screen.dart
+-- core/
    +-- api/
    |   +-- api_client.dart   # All HTTP -- points to Digital Twin URLs
    +-- constants/
        +-- env.dart          # Environment config (localhost URLs injected here)
```

State management: **BLoC only.** No direct API calls from UI layer. No setState for business logic.

---

## File Conventions

| Path | Owner | Visible to Agent? |
|---|---|---|
| `specs/[app].md` | Spec Author | Yes -- primary input |
| `scenarios/[app].feature` | Scenario Author | No -- holdout |
| `workspace/[app]/` | Coding Agent | Yes -- writes here |
| `results/[app]/` | Factory / Approver | No -- output only |

---

## CLI Commands

```
python cli/run.py start <app> --spec specs/<app>.md    # Generate code
python cli/run.py validate <app>                        # Run feedback loop
python cli/run.py audit <app>                           # Auto-approve or categorise
python cli/run.py status <app>                          # Check status
python cli/run.py approve <app>                         # Manual approve
python cli/run.py reject <app> --reason "..."           # Manual reject
python cli/run.py list                                  # List all apps
```

---

## Security Model

- Agent runs in Docker container with no host filesystem access beyond `workspace/`
- All outbound network blocked except localhost Digital Twin port (8001)
- Python orchestrator sanitizes all shell commands via `security/command_sanitizer.py`
- No arbitrary `pub.dev` package installs -- only packages in the approved template `pubspec.yaml`

---

## Milestones

| # | Name | Status |
|---|---|---|
| 1 | Spec -> Code (Coding Agent + Spec Author Agent) | Done |
| 2 | Scenario -> Tests (Scenario Author Agent + Fixture System) | Done |
| 3 | Validation Bridge (validation_harness.py) | Done |
| 4 | Feedback Loop (feedback_controller.py + CLI validate) | Done |
| 5 | Digital Twins (Fixture Mock Server) | Done |
| 6 | Auditor Agent (Auto Outcome Approver) | Done |
| 7 | End-to-End Pipeline Test | Pending |
| 8 | Docker Containerization | Pending |
