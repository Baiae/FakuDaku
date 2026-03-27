# Mobile Factory — User Manual

_version: 0.2.0_
_last updated: 2026-02-20_
_repo: mobile-factory/_

---

## Table of Contents

1. [Quick Start](#1-quick-start)
2. [What This System Is](#2-what-this-system-is)
3. [Roles & Responsibilities](#3-roles--responsibilities)
4. [Concepts & Vocabulary](#4-concepts--vocabulary)
5. [Installation & Setup](#5-installation--setup)
6. [First Successful Run (Hello World)](#6-first-successful-run-hello-world)
7. [Daily Operator Workflow](#7-daily-operator-workflow)
8. [Spec Author Guide](#8-spec-author-guide)
9. [Scenario Author Guide (Holdouts)](#9-scenario-author-guide-holdouts)
10. [Runs, Iterations, and Logs](#10-runs-iterations-and-logs)
11. [Outcome Approval (Decision Logic)](#11-outcome-approval-decision-logic)
12. [Configuration & Customization](#12-configuration--customization)
13. [Troubleshooting](#13-troubleshooting)
14. [Governance & Quality Policy](#14-governance--quality-policy)
15. [Appendix: Templates](#15-appendix-templates)
16. [Appendix: Command Cheat Sheet](#16-appendix-command-cheat-sheet)
17. [Appendix: FAQ](#17-appendix-faq)
18. [Changelog](#18-changelog)

---

## 1. Quick Start

### 1.1 What this tool does

Imagine you want to build a phone app, but instead of writing all the code yourself, you just **describe what you want** in plain English. Mobile Factory reads your description, writes the code for you, tests it, fixes any bugs it finds, and then tells you whether the app is ready to ship.

Here is what happens under the hood:

1. **You write a spec** — a description of what the app should do (which screens it has, what buttons do, what data it shows).
2. **The factory generates the code** — an AI reads your spec and writes a complete Flutter app.
3. **The factory tests the code** — it runs your holdout test scenarios against the generated app.
4. **If tests fail, it tries to fix them** — up to 5 times. Each time, it looks at what went wrong, thinks about why, and patches the code.
5. **The factory makes a decision** — did everything pass? If yes: **approved**. If not: **rejected**, with a report explaining what went wrong.

### 1.2 The one rule that matters

> **FAST PATH APPROVE:** If all Flutter tests pass AND no oscillation occurred, the system approves **without calling the AI auditor**. This is the happy path — no extra cost, no delay.

What is "oscillation"? It means the factory tried to fix something, but kept going back and forth between the same two broken states — like a seesaw that never stops. If that happens, the factory gives up early and asks the auditor AI to figure out what went wrong.

### 1.3 Inputs you must have

Before you can run Mobile Factory, you need three things:

| What | Where | What it is |
| --- | --- | --- |
| App Spec | `specs/taskflow.md` | A markdown file describing what your app should do |
| Holdout Scenarios | `scenarios/taskflow.feature` | BDD test scenarios the factory tests against |
| API Key | `ANTHROPIC_API_KEY` env var | Your password to use the Claude AI that generates code |

### 1.4 Outputs you should expect

After a run finishes, you will find these files:

| What | Where | What it tells you |
| --- | --- | --- |
| Generated App | `workspace/taskflow/` | The actual Flutter app code |
| Diagnostic Report | `results/taskflow/diagnostic_report.json` | What happened during testing — how many tests passed, what failed, what the AI tried to fix |
| Auditor Decision | `results/taskflow/auditor_decision.json` | The final verdict: **approve** or **reject**, plus a reason why |

---

## 2. What This System Is

### 2.1 Pipeline overview

Think of Mobile Factory like an assembly line in a real factory, but for software. Each station on the line does one job, and the product moves from station to station until it is finished.

#### Station 1: Inputs (what you provide)

- `specs/taskflow.md` — Your app description. "I want a task management app with a login screen, a dashboard, and the ability to create/edit/delete tasks."
- `scenarios/taskflow.feature` — Your test cases. "When I tap the login button with valid credentials, I should see the dashboard."
- `ANTHROPIC_API_KEY` — Your key to access the AI. Think of it like a library card — you need it to borrow the AI's brain.

#### Station 2: Agents (the workers on the assembly line)

Each agent is a Python script that does one specific job:

| Agent | Job | Analogy |
| --- | --- | --- |
| `spec_author_agent.py` | Reads your idea and writes a detailed spec | The architect who draws the blueprints |
| `coding_agent.py` | Reads the spec and writes Flutter/Dart code | The builder who constructs the house |
| `validation_harness.py` | Runs `flutter test --machine` and reads the results | The building inspector who checks the house |
| `feedback_controller.py` | Manages the fix-and-retest cycle (up to 5 rounds) | The project manager who sends the builder back to fix problems |
| `fixture_mock.py` | Pretends to be a real web server so the app has fake data to work with | The movie set — it looks real but it is all pretend |
| `auditor_agent.py` | Looks at the final test results and decides: ship it or fix it | The quality control manager who stamps "APPROVED" or "REJECTED" |

#### Station 3: Outputs (what you get)

- `workspace/taskflow/` — A complete Flutter app you can open in your code editor
- `results/taskflow/diagnostic_report.json` — A detailed log of everything that happened
- `results/taskflow/auditor_decision.json` — The final approve/reject decision

### 2.2 Diagram: Architecture

The diagram below shows how all the pieces connect. Data flows from left (your inputs) through the center (the agents) to the right (your outputs).

![Architecture Overview](diagrams/architecture_overview.drawio.svg)

---

## 3. Roles & Responsibilities

Different people (or AI agents) play different roles in the factory. Here is who does what:

### 3.1 Spec Author (Intent Owner)

**Think of this role as:** The person who decides what the app should do.

**What they own:**

- The contents of `specs/*.md` — the app description files
- Clear, testable acceptance criteria — "When I do X, I should see Y"

**What they produce:**

- A spec file that follows the rules in `SPEC_SCHEMA.md`
- Every screen, every button, every API call must be described

**Example:** "The login screen has two text fields (Email and Password) and a Sign In button. If the email is empty when the user taps Sign In, the app shows 'Email is required'."

> **Can an AI do this?** Yes! `spec_author_agent.py` can write specs from a plain-English idea. But a human should still review the output.

### 3.2 Scenario Author (Behavior Owner)

**Think of this role as:** The person who writes the quiz questions that test whether the app was built correctly.

**What they own:**

- `scenarios/*.feature` holdout test files
- Deterministic assertions (tests that always give the same answer) and stable fixtures (fake data that does not change randomly)

**What they produce:**

- BDD scenarios in Gherkin format that describe what the app should do from a user's perspective

**Example:**

```gherkin
Scenario: Login - empty email - shows validation error
  Given the app is running
  And I see "Sign In"
  When I tap the "Sign In" button
  Then I see "Email is required"
```

**Important:** Holdout scenarios are **secret** — they are never shown to the Coding Agent. This is like a teacher keeping the test questions hidden from students. If the student (Coding Agent) saw the test, it might just memorize the answers instead of truly understanding the material.

> **Can an AI do this?** Yes! `scenario_author_agent.py` can generate scenarios from a spec. But a human should review them.

### 3.3 Outcome Approver (Ship Authority)

**Think of this role as:** The boss who makes the final call — "Ship it!" or "Send it back!"

**What they own:**

- The power to manually approve or reject an app with `approve` and `reject` CLI commands
- When overriding the auditor's recommendation, they must include a reason why

**What they produce:**

- A recorded decision with a rationale

> **Can an AI do this?** Partially! `auditor_agent.py` can auto-approve clean runs (fast path) and categorize failures (slow path). But a human can always override with `approve` or `reject`.

### 3.4 Operator / Engineer

**Think of this role as:** The person who keeps the factory running — makes sure the lights are on, the machines have power, and the conveyor belt is moving.

**What they own:**

- Environment setup (Python, Flutter, API keys)
- Making sure all the dependencies are installed
- Making sure ports are available (the mock server needs port 8001)
- CI/CD pipeline configuration

**What they produce:**

- Evidence bundles when things go wrong (logs, reports, steps to reproduce)

---

## 4. Concepts & Vocabulary

Here are the key terms you will see throughout this manual. Think of this as a glossary — come back here whenever you see a word you do not understand.

| Term | What it means | Analogy |
| --- | --- | --- |
| **Run** | One complete attempt to build and test an app. Each run has a name (like `taskflow`). | One trip through the assembly line |
| **Iteration** | One cycle of "test → find bugs → fix bugs → test again" within a single run. | One round of proofreading an essay |
| **Reflect-Refine Loop** | The process of testing, thinking about what went wrong, fixing it, and testing again. Up to 5 rounds per run. | A student checking their homework — they solve the problem, check the answer, fix mistakes, check again |
| **Oscillation** | When the factory keeps flipping between the same two broken states. The same bugs keep coming back after each fix. | A seesaw that never stops going up and down |
| **Fast Path** | All tests pass and no oscillation happened. The factory approves immediately without calling the AI auditor. | A car passing inspection on the first try — no need for a second opinion |
| **Slow Path** | Some tests still fail after all 5 attempts (or oscillation was detected). The AI auditor reads the diagnostic report and explains what went wrong. | A car failing inspection — the mechanic writes up what needs to be fixed |
| **Holdout** | Test scenarios that are kept secret from the Coding Agent. The agent never sees them while writing code. | A sealed exam envelope — opened only at test time |
| **Fixture** | Fake data that the mock server returns when the app makes API calls. | Props in a play — they look real but they are not |
| **Fixture Set** | A named collection of fixtures. Loading a fixture set configures multiple fake API responses at once. | A costume rack labeled "Act 1" — grab the whole rack and everyone is dressed for the scene |
| **Digital Twin** | The fake server (`fixture_mock.py`) that pretends to be a real backend API. | A flight simulator — it behaves like a real airplane but you are safe on the ground |
| **Diagnostic Report** | A JSON file that records everything that happened during a run: which tests passed, which failed, what the agent tried to fix, and why. | A doctor's chart — every visit, every symptom, every treatment |
| **Escalation** | When the factory cannot fix the problem on its own and hands it off to the auditor (or a human). | A cashier calling the manager because they cannot solve a customer's problem |

---

## 5. Installation & Setup

### 5.1 Repo layout (ground truth)

Here is what the project directory looks like. Think of it as the floor plan of the factory — each room has a purpose.

```text
mobile-factory/
├── agents/                          # The workers
│   ├── spec_author_agent.py         #   Writes specs from ideas
│   ├── scenario_author_agent.py     #   Writes test scenarios from specs
│   ├── coding_agent.py              #   Writes Flutter app code
│   ├── validation_harness.py        #   Runs tests and reads results
│   ├── feedback_controller.py       #   Manages the fix-and-retest loop
│   └── auditor_agent.py             #   Makes approve/reject decisions
├── twins/                           # The movie set (fake servers)
│   ├── fixture_mock.py              #   FastAPI server with fake API data
│   └── twin_manager.py              #   Starts and stops the fake server
├── cli/                             # The control panel
│   └── run.py                       #   All CLI commands live here
├── specs/                           # The blueprints
│   ├── SPEC_SCHEMA.md               #   Rules for writing specs
│   └── taskflow.md                  #   Example: TaskFlow app spec
├── scenarios/                       # The secret tests
│   └── SCENARIO_SCHEMA.md           #   Rules for writing scenarios
├── docs/                            # Documentation
│   ├── ARCHITECTURE.md              #   Technical architecture
│   ├── USER_MANUAL.md               #   You are reading this!
│   ├── images/                      #   Diagrams and screenshots
│   │   ├── decision_gate_flow.png
│   │   └── run_lifecycle_state.png
│   └── diagrams/
│       └── architecture_overview.drawio.svg
├── workspace/                       # Where generated apps go
│   └── taskflow/                    #   Example: generated TaskFlow app
├── results/                         # Run reports
│   └── taskflow/
│       ├── diagnostic_report.json   #   What happened during the run
│       └── auditor_decision.json    #   Approve or reject
├── requirements.txt                 # Python dependencies
├── requirements-dev.txt             # Dev/test dependencies
└── HANDOFF.md                       # Quick-reference for new team members
```

### 5.2 Environment variables

You only need one environment variable to get started:

| Variable | Required | Purpose | How to set it |
| --- | --- | --- | --- |
| `ANTHROPIC_API_KEY` | Yes | Lets the factory call Claude AI to generate code, write scenarios, and audit results | `export ANTHROPIC_API_KEY="YOUR_API_KEY_HERE"` |

**Where to get your API key:** Sign up at [console.anthropic.com](https://console.anthropic.com), create an API key, and copy it.

**Tip:** Add the `export` line to your shell profile (`~/.bashrc`, `~/.zshrc`, or `~/.profile`) so you do not have to type it every time you open a terminal.

### 5.3 Dependency checklist

Make sure you have all of these installed before running the factory:

| Dependency | Version | How to check | How to install |
| --- | --- | --- | --- |
| Python | 3.10 or newer | `python3 --version` | See [python.org](https://python.org) |
| Flutter SDK | Latest stable | `flutter --version` | See [flutter.dev/docs/get-started](https://flutter.dev/docs/get-started) |
| pip (Python packages) | Included with Python | `pip3 --version` | Comes with Python |

**Install Python dependencies** (one-time setup):

```bash
cd /Volumes/Caitlin/Downloads/mobile-factory
pip3 install -r requirements.txt
```

This installs:

| Package | Version | What it does |
| --- | --- | --- |
| `anthropic` | 0.40.0 | Talks to Claude AI |
| `fastapi` | 0.129.0 | Runs the fake API server |
| `uvicorn` | 0.41.0 | Serves FastAPI apps |
| `flask` | 3.1.3 | Web framework (used by some mock services) |
| `oidc-provider-mock` | 0.3.0 | Fakes a login/auth server |

**For development** (optional — only if you are modifying the factory itself):

```bash
pip3 install -r requirements-dev.txt
```

---

## 6. First Successful Run (Hello World)

Let us walk through your very first run, step by step. We will use the example `taskflow` app that comes with the repo.

### 6.1 Start a run

This tells the factory: "Read the TaskFlow spec and generate a Flutter app."

```bash
python cli/run.py start taskflow --spec specs/taskflow.md
```

**What happens behind the scenes:**

1. The Coding Agent reads `specs/taskflow.md`
2. It calls Claude AI and asks it to write a complete Flutter app
3. The generated code is saved to `workspace/taskflow/`
4. A run record is created at `results/taskflow/run_meta.json`

**What you should see:** A banner saying `GENERATE — taskflow` followed by progress messages, ending with a "Next Step" hint to run validation.

### 6.2 Validate

This tells the factory: "Run all the tests against the generated app and try to fix any failures."

```bash
python cli/run.py validate taskflow
```

**What happens behind the scenes:**

1. The Twin Manager starts the fixture mock server on port 8001
2. The Validation Harness runs `flutter test --machine` inside `workspace/taskflow/`
3. If tests fail, the Feedback Controller enters the Reflect-Refine loop:
   - **Reflect:** The Coding Agent looks at the failures and explains what it thinks went wrong
   - **Refine:** It patches the code to fix the problem
   - **Re-test:** The Validation Harness runs the tests again
   - This repeats up to 5 times
4. When the loop finishes (either all tests pass or max iterations reached), the result is saved to `results/taskflow/diagnostic_report.json`
5. The mock server is shut down

### 6.3 Audit

This tells the factory: "Look at the test results and make a decision."

```bash
python cli/run.py audit taskflow
```

**What happens behind the scenes:**

1. The Auditor Agent reads `results/taskflow/diagnostic_report.json`
2. **Fast path:** If all tests passed and there was no oscillation, it immediately approves — no AI call needed!
3. **Slow path:** If there are failures, it calls Claude AI to read the diagnostic report and categorize the problem
4. The decision is saved to `results/taskflow/auditor_decision.json`

### 6.4 Check status

Want to see where things stand? Run:

```bash
python cli/run.py status taskflow
```

This shows you the current state: running, generated, validating, approved, rejected, or escalated.

### 6.5 Confirm outputs

After everything finishes, you should see these files:

```text
workspace/taskflow/          ← The generated Flutter app
results/taskflow/
  ├── run_meta.json          ← Status tracking
  ├── diagnostic_report.json ← What happened during testing
  └── auditor_decision.json  ← The final approve/reject decision
```

Open `auditor_decision.json` to see the verdict:

```json
{
  "decision": "approve",
  "confidence": "high",
  "reason": "All 12 scenarios passed with no escalation. Factory reached green in 2 iteration(s).",
  "failure_category": null,
  "recommended_next_step": "Ship. No changes required."
}
```

If you see `"decision": "approve"` — congratulations! Your app is ready.

---

## 7. Daily Operator Workflow

### 7.1 Normal run procedure

Once you have done the Hello World run, every future run follows this pattern:

```text
Step 1: START   → python cli/run.py start myapp --spec specs/myapp.md
Step 2: VALIDATE → python cli/run.py validate myapp
Step 3: AUDIT   → python cli/run.py audit myapp
Step 4: REVIEW  → open results/myapp/auditor_decision.json
Step 5: DECIDE  → if auto-approved, you are done!
                   if rejected, read the diagnostic report and fix the spec or scenarios
```

**How long does each step take?**

| Step | Typical time | Why |
| --- | --- | --- |
| Start | 30-90 seconds | One AI call to generate the app |
| Validate | 1-10 minutes | Depends on how many test failures and fix iterations |
| Audit | 0-15 seconds | Fast path: instant. Slow path: one AI call |

### 7.2 Manual overrides

Sometimes you might disagree with the auditor. Maybe the auditor rejected an app, but you inspected the failures and they are cosmetic issues you are fine with. Or maybe the auditor approved, but you spotted something it missed.

**Manually approve an app:**

```bash
python cli/run.py approve taskflow
```

**Manually reject an app with a reason:**

```bash
python cli/run.py reject taskflow --reason "Navigation between settings and dashboard is broken"
```

> **Rule:** When manually overriding, always include a reason. This creates an audit trail so future you (or your team) can understand why the override happened.

### 7.3 Listing all apps

To see all the apps the factory has worked on and their current status:

```bash
python cli/run.py list
```

This shows a table like:

```text
  APP NAME                  STATUS               ITERATION
  ------------------------ ------------------- ---------
  taskflow                  ✓ approved           3
  shopping-app              ✗ rejected           5
  weather-widget            ⟳ validating          2
```

---

## 8. Spec Author Guide

### 8.1 Where specs live

- Your spec files go in: `specs/`
- Each spec is named after your app: `specs/taskflow.md`, `specs/shopping-app.md`, etc.
- The rules for writing specs are in: `specs/SPEC_SCHEMA.md`

### 8.2 What a good spec looks like

A spec is a detailed description of your app. Think of it like a recipe — it needs to be specific enough that someone (or an AI) who has never seen the app can build it from scratch.

**The minimal quality bar — every spec MUST have:**

| Section | What it covers | Example |
| --- | --- | --- |
| Purpose | What the app does in one sentence | "A task management app for individuals" |
| Screens | Every screen the user sees | LoginScreen, DashboardScreen, TaskDetailScreen |
| Data Models | The shape of every piece of data | Task has id, title, description, status, createdAt |
| API Contracts | Every network call the app makes | `GET /api/tasks` returns a list of tasks |
| BLoC Definitions | Every state management unit | TaskBLoC has Loading, Success, Failure states |
| Error Handling | What the user sees when things go wrong | "If the server returns 500, show 'Something went wrong'" |
| Non-Goals | What the app does NOT do | "No offline mode. No push notifications." |

**Common mistakes that cause failures:**

| Mistake | What goes wrong | How to fix it |
| --- | --- | --- |
| Missing error text | The scenario tests for "Server error" but the spec never defined what text to show | Add explicit error messages to every failure path |
| Ambiguous navigation | The spec says "go back" but does not say which screen is "back" | Use explicit screen names: "Navigate to DashboardScreen" |
| Undefined empty states | What does the task list look like when there are zero tasks? | Add an explicit empty state: "Show 'No tasks yet'" |

### 8.3 Using the Spec Author Agent

You can also have AI write your spec from a plain-English idea:

```bash
python agents/spec_author_agent.py --idea "A task management app where users can create, edit, and delete tasks. Tasks have priorities." --app-name taskflow
```

> **Always review AI-generated specs** before running the factory. The agent makes product decisions (like choosing screen names or error messages) that you might want to change.

---

## 9. Scenario Author Guide (Holdouts)

### 9.1 Where scenarios live

- Your scenario files go in: `scenarios/`
- Each file is named after your app: `scenarios/taskflow.feature`
- The rules for writing scenarios are in: `scenarios/SCENARIO_SCHEMA.md`

### 9.2 What holdout scenarios are (and why they matter)

Holdout scenarios are like **sealed exam questions**. They test whether the generated app actually works, but the Coding Agent never sees them while writing code.

**Why keep them secret?** If the Coding Agent could see the test questions while writing code, it might write code that just passes those specific tests without truly implementing the feature correctly. By keeping them secret, we force the agent to write genuinely correct code.

### 9.3 How to write good scenarios

Scenarios are written in **Gherkin** format — a structured English language for describing behavior:

```gherkin
Feature: Task Management
  As a user
  I want to manage my tasks
  So that I can stay organized

  Background:
    Given the app is running
    And the Digital Twin mock server is running
    And the mock server loads the "taskflow_happy" fixture set

  Scenario: Dashboard - view tasks - shows task list
    Given I see "My Tasks"
    Then I see "Buy groceries"
    And I see "Walk the dog"

  Scenario: Dashboard - server error - shows error message
    Given the mock server returns 500 for "GET /api/tasks"
    When I see "My Tasks"
    Then I see "Something went wrong"
```

**Key principles:**

1. **Be deterministic** — Your tests should give the same result every time. Do not rely on the current time, random numbers, or network calls to real servers.
2. **Use fixtures** — Load fake data from the mock server instead of relying on a real backend.
3. **Test what the user sees** — Write "Then I see 'Email is required'" not "Then the TextFormField validator returns false."
4. **Cover failure paths** — For every API call, test what happens when the server returns an error.

### 9.4 Using the Scenario Author Agent

You can have AI write your scenarios from a spec:

```bash
python agents/scenario_author_agent.py --spec specs/taskflow.md --app-name taskflow
```

The agent will generate scenarios that cover:

- Every screen in the spec
- Every BLoC state (Loading, Success, Failure)
- Every API endpoint (happy path + error path)
- Every form (valid submit + empty submit)

> **Always review AI-generated scenarios** before running validation. The agent might generate steps that do not match your intended UI text.

---

## 10. Runs, Iterations, and Logs

### 10.1 Lifecycle states

Every run goes through a series of states, like stations on a train route. Here is the journey:

```text
INIT → GENERATING → VALIDATING → (REFLECT-REFINE loop, up to 5x) → AUDITING → DONE
```

**Terminal states** (the train stops here):

| State | What it means | What to do |
| --- | --- | --- |
| DONE/APPROVED | All tests passed, auditor approved | Ship it! |
| DONE/REJECTED | Failures persist, auditor explained why | Read the diagnostic report, fix the spec or scenarios, re-run |
| DONE/MANUAL | A human used the `approve` or `reject` command | Check `run_meta.json` for the reason |
| OSCILLATING | The loop detected the same bug coming back after a fix, and stopped early | The spec is ambiguous or the scenario is testing something the agent cannot figure out |

#### Diagram: Run Lifecycle

![Run Lifecycle State Diagram](images/run_lifecycle_state.png)

### 10.2 What happens in each iteration

During the Reflect-Refine loop, each iteration looks like this:

```text
Iteration 1:
  1. Run tests          → 8/12 passing, 4 failing
  2. Reflect            → Agent says: "The TaskBLoC is not emitting Failure state on 500 errors"
  3. Refine             → Agent patches lib/features/task/bloc/task_bloc.dart
  4. Check for oscillation → Hash the workspace → no duplicate hash → continue

Iteration 2:
  1. Run tests          → 11/12 passing, 1 failing
  2. Reflect            → Agent says: "The login form validation message says 'Required' instead of 'Email is required'"
  3. Refine             → Agent patches lib/features/auth/ui/login_screen.dart
  4. Check for oscillation → Hash the workspace → no duplicate hash → continue

Iteration 3:
  1. Run tests          → 12/12 passing!
  2. All passed!        → Exit loop → proceed to auditing
```

### 10.3 Where to find run evidence

After a run, all the evidence is in `results/taskflow/`:

| File | What it contains |
| --- | --- |
| `run_meta.json` | Status, timestamps, which agent approved/rejected |
| `diagnostic_report.json` | Full iteration log, remaining failures, escalation reason |
| `auditor_decision.json` | The approve/reject decision, confidence, category, next step |

---

## 11. Outcome Approval (Decision Logic)

### 11.1 Decision gate logic

Here is exactly how the factory decides whether to approve or reject your app:

```text
Did all Flutter tests pass?
│
├── NO → Coding Agent patches code → retry
│        (up to 5 iterations)
│        │
│        └── Still failing after 5 tries?
│            │
│            ├── YES → Auditor LLM reads diagnostic report
│            │         → Categorizes the failure
│            │         → REJECT (always — this is a hard rule)
│            │
│            └── NO (they eventually pass!) → Continue below ↓
│
└── YES → Did oscillation occur?
          │
          ├── YES → Early exit → Auditor LLM diagnoses → REJECT
          │
          └── NO → 🎉 FAST PATH: No LLM call needed → APPROVE
```

**The hard rule:** When tests are still failing after all iterations, the decision is **always reject**. The AI auditor cannot override this — it only explains _why_ the tests are failing and suggests what to fix. This safety rule is enforced in the code itself, not in the AI prompt, so the AI cannot accidentally approve a broken app.

#### Diagram: Decision Gate Flow

![Decision Gate Flow](images/decision_gate_flow.png)

### 11.2 Understanding failure categories

When the auditor rejects an app, it assigns a **failure category** to help you know what to fix:

| Category | What it means | What to fix |
| --- | --- | --- |
| `spec_ambiguity` | The spec was unclear — the Coding Agent was confused about what to build | Revise `specs/taskflow.md` with clearer requirements |
| `coding_agent` | The spec was fine, but the Coding Agent wrote buggy code | Re-run the factory (it might succeed on the next attempt) |
| `scenario_coverage` | The test scenarios are testing something that does not match the spec | Revise `scenarios/taskflow.feature` |
| `unrecoverable` | Something broke at a fundamental level (build failed, Flutter not found, timeout) | Fix the environment, then re-run |

### 11.3 Interpreting auditor output

Open `results/taskflow/auditor_decision.json`:

```json
{
  "decision": "reject",
  "confidence": "high",
  "reason": "The coding agent could not resolve the TaskBLoC Failure state. Across 5 iterations, it oscillated between emitting a generic error and not emitting at all.",
  "failure_category": "coding_agent",
  "recommended_next_step": "Re-run the factory. If the same failure persists, add explicit error text to Section 7 of the spec."
}
```

- **confidence: high** — The auditor is very sure about its diagnosis. You can trust this.
- **confidence: medium** — The auditor is fairly sure, but the factory tried different fixes. Use as a guide.
- **confidence: low** — The auditor is not sure. You should read the diagnostic report yourself.

---

## 12. Configuration & Customization

### 12.1 Agent code locations

If you need to modify how an agent behaves (for example, change the AI model it uses or adjust the system prompt), here is where to look:

| Agent | File | Key constant |
| --- | --- | --- |
| Spec Author | `agents/spec_author_agent.py` | `MODEL`, `SYSTEM_PROMPT` |
| Scenario Author | `agents/scenario_author_agent.py` | `MODEL`, `SYSTEM_PROMPT_TEMPLATE` |
| Coding Agent | `agents/coding_agent.py` | `MODEL`, `SYSTEM_PROMPT` |
| Auditor | `agents/auditor_agent.py` | `MODEL`, `_AUDITOR_SYSTEM_PROMPT` |
| Feedback Controller | `agents/feedback_controller.py` | `MAX_ITERATIONS` |

### 12.2 Twin/fixture service

The mock server settings:

| Setting | File | Default |
| --- | --- | --- |
| Mock server port | `twins/twin_manager.py` | `MOCK_PORT = 8001` |
| Health check timeout | `twins/twin_manager.py` | `HEALTH_TIMEOUT = 15` (seconds) |
| Built-in fixture sets | `twins/fixture_mock.py` | `_BUILTIN_FIXTURE_SETS` dict |

### 12.3 CLI entrypoint

All CLI commands are defined in `cli/run.py`. Each command is a function named `cmd_[command]` (e.g., `cmd_start`, `cmd_validate`, `cmd_audit`).

---

## 13. Troubleshooting

### 13.1 Common failure signatures

Here are the most common problems and how to fix them:

---

**Problem:** `Error: ANTHROPIC_API_KEY not set`

**What it means:** The factory cannot talk to Claude AI because it does not have your API key.

**Fix:**

```bash
export ANTHROPIC_API_KEY="YOUR_API_KEY_HERE"
```

Add this to your `~/.zshrc` or `~/.bashrc` so it persists.

---

**Problem:** `flutter: command not found`

**What it means:** Flutter is not installed, or it is not on your system's PATH.

**Fix:** Install Flutter from [flutter.dev](https://flutter.dev/docs/get-started) and make sure `flutter` is accessible from your terminal. Test with `flutter --version`.

---

**Problem:** `[Errno 98] Address already in use (port 8001)`

**What it means:** Something else is already using port 8001, which the mock server needs.

**Fix:** Find and stop whatever is using that port:

```bash
lsof -i :8001        # Find the process
kill -9 <PID>         # Stop it
```

---

**Problem:** `OscillationDetected: identical output hash on iterations 3 and 4`

**What it means:** The factory tried to fix the code, but its fixes keep going back and forth between the same two broken states. It is stuck.

**Fix:**

1. Read `results/taskflow/diagnostic_report.json` — look at the `iteration_log` to see what the agent was trying to fix
2. Check your spec — is there an ambiguous requirement that the agent keeps interpreting differently?
3. Check your scenarios — are you testing for something the spec does not define?
4. Tighten the spec or scenarios, then re-run

---

**Problem:** `AssertionError: expected 200 got 404 on /api/v1/tasks`

**What it means:** The app tried to call an API endpoint that the mock server does not have a fixture for.

**Fix:** Check that the endpoint format in your scenario matches the mock server's fixture. The endpoint key must be `"METHOD /path"` format. For example, `"GET /api/v1/tasks"` not `"GET /api/v1/tasks?page=1"` (no query strings in keys).

---

**Problem:** `Build failed to compile and never produced any test results`

**What it means:** The generated Flutter code has syntax errors so severe that it cannot even run.

**Fix:** This usually means the spec is missing critical information (like a required data model). Check the diagnostic report's `stack_trace` field for the compiler error, fix the spec, and re-run.

---

### 13.2 Evidence bundle for rejections/oscillation

When reporting a problem (to your team, in a bug tracker, or to improve the factory), always include:

1. **Commands you ran** — copy-paste the exact CLI commands
2. **`diagnostic_report.json`** — the full iteration log
3. **`auditor_decision.json`** — the auditor's analysis
4. **Failing test output** — if you ran `flutter test` manually, include the output
5. **Notes on reproducibility** — "This fails every time" vs. "This fails about half the time"

---

## 14. Governance & Quality Policy

### 14.1 Fast path approve rules

An app is automatically approved (no AI auditor call) when:

- All Flutter tests pass
- No oscillation was detected during the Reflect-Refine loop
- The run completed normally (no crashes, timeouts, or environment errors)

### 14.2 Manual override rules

Any human with access to the CLI can override the auditor's decision. When doing so:

- **You MUST include a reason** when rejecting (`--reason "..."`)
- Your override is recorded in `run_meta.json` with your timestamp
- The `approved_by` or `rejected_by` field will say your override source

### 14.3 Auditability requirement

**Never delete results files.** The `results/` directory is your audit trail. Every decision, every iteration log, every agent reflection is recorded there.

For compliance and quality improvement:

- Keep `diagnostic_report.json` for every run
- Keep `auditor_decision.json` for every run
- Archive `run_meta.json` before re-running the same app name

---

## 15. Appendix: Templates

For the authoritative, up-to-date templates, see these files in the repo:

| Template | Path | Purpose |
| --- | --- | --- |
| Spec Schema | `specs/SPEC_SCHEMA.md` | Rules and structure for app specifications |
| Scenario Schema | `scenarios/SCENARIO_SCHEMA.md` | Rules and structure for holdout BDD scenarios |

---

## 16. Appendix: Command Cheat Sheet

```bash
# List all apps and their status
python cli/run.py list

# Start a new run (generate code from spec)
python cli/run.py start taskflow --spec specs/taskflow.md

# Run the feedback loop (test + fix, up to 5x)
python cli/run.py validate taskflow

# Run the auditor (auto approve/reject)
python cli/run.py audit taskflow

# Check the current status of a run
python cli/run.py status taskflow

# Manually approve an app
python cli/run.py approve taskflow

# Manually reject an app with a reason
python cli/run.py reject taskflow --reason "Login screen missing email validation"
```

---

## 17. Appendix: FAQ

**Q: When does the auditor LLM run?**
A: Only when there are persistent failures after all retry iterations, or when oscillation is detected. If all tests pass cleanly, the auditor approves instantly without any AI call (this is the "fast path").

**Q: What causes oscillation?**
A: Oscillation happens when the Coding Agent's fix for Bug A reintroduces Bug B, and its fix for Bug B reintroduces Bug A. The factory detects this by hashing the workspace files after each iteration — if it sees the same hash twice, it knows the agent is going in circles.

**Q: What is the authoritative output of a run?**
A: Two files: `results/<app>/auditor_decision.json` (the verdict) and `results/<app>/diagnostic_report.json` (the evidence).

**Q: Can I re-run the same app?**
A: Yes. Just run `start` again with the same app name. The previous workspace will be overwritten, but previous results files will be updated.

**Q: How many iterations does the factory try before giving up?**
A: Up to 5 iterations (configurable in `feedback_controller.py`). If tests are still failing after 5 rounds, the factory escalates to the auditor.

**Q: Can I use a different AI model?**
A: Yes. Each agent has a `MODEL` constant at the top of its file. Change it to the model name you want (e.g., `claude-sonnet-4-6`). All agents currently use the same model.

**Q: What happens if I run `audit` before `validate`?**
A: The audit command looks for `diagnostic_report.json`. If it does not exist (because you have not run `validate` yet), the auditor will report "diagnostic_report.json not found" and reject.

**Q: Is the generated app production-ready?**
A: The factory produces a working Flutter app that passes its test suite. However, generated code should still be reviewed by a human before shipping to real users. Think of it as a very strong first draft.

**Q: What is the Digital Twin?**
A: It is a fake server that pretends to be your real backend API. When the generated app makes a network request (like "get all tasks"), the Digital Twin responds with pre-configured fake data called "fixtures." This lets you test the app without needing a real server running.

---

## 18. Changelog

- **2026-02-20** v0.2.0 — Initial manual aligned to repo structure. Covers all agents, CLI commands, fixture system, and auditor decision logic.
