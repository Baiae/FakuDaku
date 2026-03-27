# Dark Factory v2.2.2 — Handoff Document

> Paste at the start of any new Claude thread to resume instantly.
> Last updated: 2026-03-10

---

## Quick Status (Milestones 1-8 Complete, OCI Live)

- [x] Milestone 1: Spec → Code
- [x] Milestone 2: Scenario → Tests
- [x] Milestone 3: Validation Bridge
- [x] Milestone 4: Feedback Loop
- [x] Milestone 5: Digital Twins
- [x] Milestone 6: Auditor Agent
- [x] Milestone 7: End-to-End Pipeline Test
- [x] Milestone 8: Docker Containerization

**Factory is LIVE on OCI at `132.226.107.110` (`~/mobile-factory/`)**

---

## Confirmed Accomplishments

- **Generalization verified (Pomofocus):** Factory ran end-to-end on a
  completely new spec (Pomodoro timer, local storage). 18/19 scenarios
  passing autonomously. Architecture is not overfit to taskflow.
- **Tiered model routing live:** All four agents read model from env vars.
  GLM 4.5 Air on spec/scenario/auditor; Sonnet on coding.
- **`llm_router.py` added:** Single routing module handles all LLM calls.
  OpenRouter prefix (`openrouter/`) routes via OpenRouter API. Direct
  model strings route via Anthropic SDK. Special case:
  `thudm/glm-4.5-air` → `z-ai/glm-4.5-air` on OpenRouter.
- **`feedback_controller.py` is live v2.2.2** (NOT deferred — built and
  deployed Mar 6). See details below.
- **AST parsing / pre-flight static gates: still deferred.** Zero
  observed failures justify it. Build when data exists.

---

## feedback_controller.py — v2.2.2 Features (LIVE)

The controller on disk is the full v2.2.2 overhaul, not the v2.0 described
in earlier handoffs. Key additions over v2.0:

- **`controller_state.json`** — persisted loop state survives restarts
- **Iteration limit** — reads `iteration_limit` from `controller_state.json`,
  falls back to `MAX_ITERATIONS` constant
- **Stagnation detection** — 3 consecutive iterations with no net improvement
  in passing count → `HALT_ESCALATE`
- **Hard constraint violation routing** — `hard_constraint_violations` in
  validation report triggers `AUTO_ROLLBACK` to last-green snapshot, or
  `HALT_ESCALATE` if no snapshot exists
- **Signal enum** — `OK / WARN / AUTO_ROLLBACK / HALT_ESCALATE` replaces
  ad-hoc escalation strings
- **`rollback_record.json`** — written on `AUTO_ROLLBACK`
- **`escalation_report.json`** — written on every `HALT_ESCALATE` /
  `AUTO_ROLLBACK` exit path
- **`diagnostic_report.json`** — still written for backward-compat with
  `auditor_agent`

---

## Model Routing (Current .env on OCI)

```
SPEC_MODEL=openrouter/thudm/glm-4.5-air
SCENARIO_MODEL=openrouter/thudm/glm-4.5-air
CODING_MODEL=claude-sonnet-4-6
AUDITOR_MODEL=openrouter/thudm/glm-4.5-air
OPENROUTER_API_KEY=<key>
ANTHROPIC_API_KEY=<key>
```

`llm_router.generate_text(model, system, user)` is the single call point
for all agents. Never call Anthropic SDK or OpenRouter directly from agents.

---

## Model Authentication Management

Managed via `antigravity auth [command]`:
`add`, `login`, `login-github-copilot` (TTY), `order --agent <id>`,
`paste-token`

---

## Project Tree

```text
./.askpass.sh
./.env
./.gitignore
./HANDOFF.md
./agents/__init__.py
./agents/auditor_agent.py
./agents/coding_agent.py
./agents/feedback_controller.py
./agents/llm_router.py              ← OpenRouter + Anthropic routing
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
./twins/twin_manager.py
```

---

## Infrastructure

| Component       | Detail                                            |
| --------------- | ------------------------------------------------- |
| Factory VM      | OCI Always Free AMD — `132.226.107.110`           |
| Factory path    | `~/mobile-factory/`                               |
| SSH key         | `~/Desktop/shAIte/theCLAW/ssh-key-2026-02-12.key` |
| Primary control | iPad Pro M1 via Termius SSH                       |
| Mac Mini        | Local dev only — factory runs on OCI              |

---

## Agent Roles

| Agent               | Model                    | Role                  |
| ------------------- | ------------------------ | --------------------- |
| Spec Author         | GLM 4.5 Air (OpenRouter) | Plain English → spec  |
| Scenario Author     | GLM 4.5 Air (OpenRouter) | Spec → Gherkin tests  |
| Coding Agent        | Claude Sonnet 4.6        | Spec → Flutter code   |
| Auditor             | GLM 4.5 Air (OpenRouter) | Approve/reject output |
| Feedback Controller | Python (no LLM)          | Loop orchestration    |

Claude = architectural guidance and decisions
Antigravity (Google) = execution on OCI

---

## Next Tasks

1. Run a new app through the factory on OCI to validate v2.2.2
   feedback_controller in production
1. Monitor token spend — adjust model routing as needed
1. Investigate known issue: coding agent may not scaffold test
   directory on first pass (wastes iteration 1)
1. Update `HANDOFF.md` on box after each session:
   `nano ~/mobile-factory/HANDOFF.md`

---

## Key Principles (Do Not Violate)

- Build safeguards when failure data justifies them, not preemptively
- Loop guard logic in the controller, not the prompt
- `llm_router.py` is the only LLM call point — never bypass it
- OpenRouter is the gateway for all non-Anthropic models
- setState permitted only for ephemeral UI — never domain state
