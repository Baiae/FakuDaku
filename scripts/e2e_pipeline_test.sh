#!/usr/bin/env bash
# scripts/e2e_pipeline_test.sh
# Canonical "factory health" command — Milestone 7 acceptance test.
#
# Runs the full pipeline: clean → generate → validate → audit
# Captures all artifacts into runs/<timestamp>/
# Returns non-zero if any stage fails.
#
# Usage:
#     chmod +x scripts/e2e_pipeline_test.sh
#     ./scripts/e2e_pipeline_test.sh [spec-name]   # default: taskflow

set -euo pipefail

# ── Config ────────────────────────────────────────────────────────────────────

APP="${1:-taskflow}"
SPEC="specs/${APP}.md"
FACTORY_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
RUN_DIR="${FACTORY_ROOT}/runs/${TIMESTAMP}"

WIDTH=60

# ── Display (iPad SSH friendly) ──────────────────────────────────────────────

banner() { echo; printf '=%.0s' $(seq 1 "$WIDTH"); echo; echo "  $1"; printf '=%.0s' $(seq 1 "$WIDTH"); echo; }
ok()     { echo "  ✓  $1"; }
fail()   { echo "  ✗  $1"; }
info()   { echo "     $1"; }
warn()   { echo "  ⚠  $1"; }
checkpoint() {
    local ts
    ts="$(date +%H:%M:%S)"
    echo "[${ts}] $1"
    echo "[${ts}] $1" >> "${RUN_DIR}/checkpoints.log"
}

# ── Setup ─────────────────────────────────────────────────────────────────────

cd "$FACTORY_ROOT"

banner "E2E PIPELINE TEST — ${APP}"
info "Spec:      ${SPEC}"
info "Run dir:   ${RUN_DIR}"
info "Timestamp: ${TIMESTAMP}"
echo

mkdir -p "${RUN_DIR}"

# ── Phase 1: Pre-Flight ──────────────────────────────────────────────────────

banner "Phase 1: Pre-Flight Checks"

# 1a. Spec exists
if [ ! -f "$SPEC" ]; then
    fail "Spec not found: ${SPEC}"
    exit 1
fi
ok "Spec exists: ${SPEC}"
cp "$SPEC" "${RUN_DIR}/spec.md"

# 1b. Python imports resolve
checkpoint "PREFLIGHT_IMPORTS    checking agent imports"
python3 -c "from agents.coding_agent import generate_from_spec; print('OK')" 2>&1 || {
    fail "coding_agent import failed"; exit 1
}
ok "coding_agent imports"

python3 -c "from agents.validation_harness import run_validation; print('OK')" 2>&1 || {
    fail "validation_harness import failed"; exit 1
}
ok "validation_harness imports"

python3 -c "from agents.feedback_controller import run_feedback_loop; print('OK')" 2>&1 || {
    fail "feedback_controller import failed"; exit 1
}
ok "feedback_controller imports"

python3 -c "from agents.auditor_agent import audit_app; print('OK')" 2>&1 || {
    fail "auditor_agent import failed"; exit 1
}
ok "auditor_agent imports"

# 1c. API key is set
if [ -z "${ANTHROPIC_API_KEY:-}" ]; then
    # Try loading from .env
    if [ -f .env ]; then
        export "$(grep ANTHROPIC_API_KEY .env | xargs)"
    fi
fi

if [ -z "${ANTHROPIC_API_KEY:-}" ]; then
    fail "ANTHROPIC_API_KEY not set"
    exit 1
fi
ok "ANTHROPIC_API_KEY is set"

# 1d. Fixture mock can start
checkpoint "PREFLIGHT_TWIN       checking fixture_mock.py"
python3 -c "from twins.fixture_mock import app; print('OK')" 2>&1 || {
    fail "fixture_mock import failed"; exit 1
}
ok "fixture_mock imports"

checkpoint "PREFLIGHT_COMPLETE   all checks passed"

# ── Phase 2: Clean Workspace ─────────────────────────────────────────────────

banner "Phase 2: Clean Workspace"

if [ -d "workspace/${APP}" ]; then
    info "Removing previous workspace/${APP}"
    rm -rf "workspace/${APP}"
fi
ok "Workspace clean"

if [ -d "results/${APP}" ]; then
    info "Archiving previous results/${APP}"
    cp -r "results/${APP}" "${RUN_DIR}/previous_results" 2>/dev/null || true
    rm -rf "results/${APP}"
fi
ok "Results clean"

checkpoint "WORKSPACE_CLEANED    workspace/${APP} and results/${APP}"

# ── Phase 3: Generate ────────────────────────────────────────────────────────

banner "Phase 3: Code Generation"
checkpoint "CODEGEN_START        sending ${SPEC} to claude-sonnet-4-6"

START_TIME=$(date +%s)

python3 cli/run.py start "${APP}" --spec "${SPEC}" 2>&1 | tee "${RUN_DIR}/codegen.log"
CODEGEN_EXIT=$?

END_TIME=$(date +%s)
CODEGEN_DURATION=$((END_TIME - START_TIME))

if [ $CODEGEN_EXIT -ne 0 ]; then
    fail "Code generation failed (exit ${CODEGEN_EXIT})"
    checkpoint "CODEGEN_FAILED       exit_code=${CODEGEN_EXIT} duration=${CODEGEN_DURATION}s"
    exit 1
fi

# Count generated files
FILE_COUNT=$(find "workspace/${APP}" -type f 2>/dev/null | wc -l | tr -d ' ')
checkpoint "CODEGEN_COMPLETE     files=${FILE_COUNT} duration=${CODEGEN_DURATION}s"
ok "Generated ${FILE_COUNT} files in ${CODEGEN_DURATION}s"

# Snapshot generated code
cp -r "workspace/${APP}" "${RUN_DIR}/generated_app" 2>/dev/null || true
cp "results/${APP}/coding_agent_result.json" "${RUN_DIR}/" 2>/dev/null || true

# ── Phase 4: Validate (Reflect-Refine Loop) ──────────────────────────────────

banner "Phase 4: Validation (Reflect-Refine)"
checkpoint "VALIDATION_START     running feedback loop"

START_TIME=$(date +%s)

python3 cli/run.py validate "${APP}" 2>&1 | tee "${RUN_DIR}/validation.log"
VALIDATE_EXIT=$?

END_TIME=$(date +%s)
VALIDATE_DURATION=$((END_TIME - START_TIME))

checkpoint "VALIDATION_COMPLETE  exit_code=${VALIDATE_EXIT} duration=${VALIDATE_DURATION}s"

# Snapshot validation results
cp "results/${APP}/diagnostic_report.json" "${RUN_DIR}/" 2>/dev/null || true

# ── Phase 5: Audit ───────────────────────────────────────────────────────────

banner "Phase 5: Audit"
checkpoint "AUDIT_START          running auditor_agent"

python3 cli/run.py audit "${APP}" 2>&1 | tee "${RUN_DIR}/audit.log"
AUDIT_EXIT=$?

checkpoint "AUDIT_COMPLETE       exit_code=${AUDIT_EXIT}"

# Snapshot audit decision
cp "results/${APP}/auditor_decision.json" "${RUN_DIR}/" 2>/dev/null || true

# ── Phase 6: Environment Snapshot ────────────────────────────────────────────

{
    echo "=== Environment Snapshot ==="
    echo "Date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "Python: $(python3 --version 2>&1)"
    echo "Pip packages:"
    pip3 freeze 2>/dev/null || pip freeze 2>/dev/null || echo "  (pip freeze unavailable)"
    echo ""
    echo "Flutter: $(flutter --version 2>/dev/null | head -1 || echo 'not available')"
    echo "Dart: $(dart --version 2>/dev/null || echo 'not available')"
} > "${RUN_DIR}/env_snapshot.txt" 2>&1

# ── Summary ──────────────────────────────────────────────────────────────────

banner "E2E Run Summary"

# Parse results if available
VERDICT="UNKNOWN"
if [ -f "results/${APP}/auditor_decision.json" ]; then
    VERDICT=$(python3 -c "
import json
d = json.load(open('results/${APP}/auditor_decision.json'))
print(d.get('decision', 'unknown').upper())
" 2>/dev/null || echo "PARSE_ERROR")
fi

ITERATIONS="?"
PASS_RATE="?"
if [ -f "results/${APP}/diagnostic_report.json" ]; then
    ITERATIONS=$(python3 -c "
import json
d = json.load(open('results/${APP}/diagnostic_report.json'))
print(d.get('iterations_run', '?'))
" 2>/dev/null || echo "?")
    PASS_RATE=$(python3 -c "
import json
d = json.load(open('results/${APP}/diagnostic_report.json'))
p = d.get('scenarios_passed', 0)
t = d.get('scenarios_total', 0)
print(f'{p}/{t}')
" 2>/dev/null || echo "?/?")
fi

TOTAL_DURATION=$(($(date +%s) - START_TIME))

info "Run ID:       ${TIMESTAMP}"
info "Spec:         ${APP}"
info "Files gen:    ${FILE_COUNT}"
info "Iterations:   ${ITERATIONS}"
info "Pass rate:    ${PASS_RATE}"
info "Verdict:      ${VERDICT}"
info "Duration:     ${TOTAL_DURATION}s"
info "Artifacts:    ${RUN_DIR}/"
echo

# Write machine-readable summary
python3 -c "
import json
summary = {
    'run_id': '${TIMESTAMP}',
    'app': '${APP}',
    'verdict': '${VERDICT}',
    'files_generated': ${FILE_COUNT},
    'iterations': '${ITERATIONS}',
    'pass_rate': '${PASS_RATE}',
    'codegen_duration_s': ${CODEGEN_DURATION},
    'validate_duration_s': ${VALIDATE_DURATION},
}
print(json.dumps(summary, indent=2))
" > "${RUN_DIR}/run_summary.json" 2>/dev/null || true

if [ "$VERDICT" = "APPROVE" ]; then
    ok "PIPELINE PASSED"
    exit 0
else
    fail "PIPELINE RESULT: ${VERDICT}"
    exit 1
fi
