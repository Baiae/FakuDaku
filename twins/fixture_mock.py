"""
twins/fixture_mock.py
Fixture-aware Digital Twin mock server for the Mobile Software Factory.

A single FastAPI server that routes all API requests through a fixture system.
The BDD test suite controls which responses are returned via admin endpoints.

Architecture:
    - Each endpoint key is "METHOD /path" (e.g., "POST /api/auth/login")
    - Fixture sets are named collections of endpoint→response mappings
    - Background steps load a fixture set; individual scenarios override as needed
    - Unconfigured endpoints return 501 {"error": "No fixture configured"}
      to fail loudly and reveal missing test coverage

Admin endpoints (called by Dart step definitions via HTTP):
    POST /admin/load-fixture-set    → load a named fixture set
    POST /admin/set-fixture         → override one endpoint for this scenario
    POST /admin/reset               → clear all state to empty
    GET  /admin/state               → inspect current fixture config (debugging)

Usage:
    python twins/fixture_mock.py               # direct start on port 8001
    from twins.twin_manager import TwinManager  # managed lifecycle
"""

import json
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn

# ── Port ──────────────────────────────────────────────────────────────────────

PORT = 8001

# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(title="Mobile Factory — Fixture Mock", docs_url=None, redoc_url=None)

# ── Fixture Store ─────────────────────────────────────────────────────────────
# _fixtures maps endpoint keys to response configs:
#   "GET /api/tasks" → {"status": 200, "body": [...]}
# _fixture_sets maps set names to full fixture dictionaries:
#   "taskflow_happy" → {"POST /api/auth/login": {...}, "GET /api/tasks": {...}}

_fixtures: dict[str, dict[str, Any]] = {}

# Built-in fixture sets. Apps can register their own via /admin/load-fixture-set.
_BUILTIN_FIXTURE_SETS: dict[str, dict[str, dict[str, Any]]] = {
    "taskflow_happy": {
        "POST /api/auth/login": {
            "status": 200,
            "body": {
                "id": "user-001",
                "email": "user@example.com",
                "token": "test-token-abc123",
            },
        },
        "GET /api/tasks": {
            "status": 200,
            "body": [],
        },
        "POST /api/tasks": {
            "status": 201,
            "body": {
                "id": "task-new",
                "title": "New Task",
                "description": "",
                "isCompleted": False,
                "createdAt": "2026-01-01T00:00:00Z",
            },
        },
        "PUT /api/tasks/{id}/complete": {
            "status": 200,
            "body": {"id": "task-001", "isCompleted": True},
        },
        "DELETE /api/tasks/{id}": {
            "status": 204,
            "body": None,
        },
    },
    "taskflow_with_tasks": {
        "POST /api/auth/login": {
            "status": 200,
            "body": {
                "id": "user-001",
                "email": "user@example.com",
                "token": "test-token-abc123",
            },
        },
        "GET /api/tasks": {
            "status": 200,
            "body": [
                {
                    "id": "task-001",
                    "title": "Task One",
                    "description": "First task",
                    "isCompleted": False,
                    "createdAt": "2026-01-01T00:00:00Z",
                },
                {
                    "id": "task-002",
                    "title": "Task Two",
                    "description": "Second task",
                    "isCompleted": False,
                    "createdAt": "2026-01-02T00:00:00Z",
                },
            ],
        },
        "POST /api/tasks": {
            "status": 201,
            "body": {
                "id": "task-new",
                "title": "New Task",
                "description": "",
                "isCompleted": False,
                "createdAt": "2026-01-03T00:00:00Z",
            },
        },
        "PUT /api/tasks/{id}/complete": {
            "status": 200,
            "body": {"id": "task-001", "isCompleted": True},
        },
        "DELETE /api/tasks/{id}": {
            "status": 204,
            "body": None,
        },
    },
}


def _reset_state() -> None:
    """Clear all fixtures. After reset, every endpoint returns 501."""
    _fixtures.clear()


_reset_state()


# ── Endpoint key matching ─────────────────────────────────────────────────────

def _match_endpoint_key(method: str, path: str) -> Optional[str]:
    """
    Match a request method+path to a configured fixture key.
    Supports path parameters: "DELETE /api/tasks/{id}" matches
    "DELETE /api/tasks/abc-123".
    """
    exact_key = f"{method} {path}"
    if exact_key in _fixtures:
        return exact_key

    # Try pattern matching for path parameters
    for key in _fixtures:
        key_method, key_path = key.split(" ", 1)
        if key_method != method:
            continue

        # Convert fixture path template to segments for comparison
        key_parts = key_path.strip("/").split("/")
        path_parts = path.strip("/").split("/")

        if len(key_parts) != len(path_parts):
            continue

        match = True
        for kp, pp in zip(key_parts, path_parts):
            if kp.startswith("{") and kp.endswith("}"):
                continue  # wildcard segment
            if kp != pp:
                match = False
                break

        if match:
            return key

    return None


# ── Catch-all API route ──────────────────────────────────────────────────────

@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def catch_all_api(request: Request, path: str):
    """
    Route all /api/* requests through the fixture system.
    Returns the configured fixture response, or 501 if no fixture is set.
    """
    method = request.method
    full_path = f"/api/{path}"
    endpoint_key = _match_endpoint_key(method, full_path)

    if endpoint_key is None:
        return JSONResponse(
            status_code=501,
            content={"error": f"No fixture configured for: {method} {full_path}"},
        )

    fixture = _fixtures[endpoint_key]
    status = fixture.get("status", 200)
    body = fixture.get("body")

    # For dynamic POST responses that should echo request data
    if method == "POST" and body and isinstance(body, dict):
        try:
            request_body = await request.json()
            # Merge request fields into the fixture response,
            # but don't let the client overwrite server-generated fields
            _PROTECTED_FIELDS = {"id", "isCompleted", "createdAt"}
            merged = dict(body)
            for k, v in request_body.items():
                if k not in _PROTECTED_FIELDS:
                    merged[k] = v
            body = merged
        except Exception:
            pass  # request may not have a JSON body

    if status == 204 or body is None:
        return JSONResponse(status_code=status, content=None)

    return JSONResponse(status_code=status, content=body)


# ── Admin endpoints ──────────────────────────────────────────────────────────

@app.post("/admin/reset")
async def admin_reset():
    """Clear all fixtures. Every API call will return 501 until configured."""
    _reset_state()
    return {"status": "reset", "fixture_count": 0}


@app.post("/admin/load-fixture-set")
async def admin_load_fixture_set(request: Request):
    """
    Load a named fixture set. Merges on top of existing fixtures.
    Body: {"name": "taskflow_happy"}
    """
    body = await request.json()
    set_name = body.get("name", "")

    if set_name not in _BUILTIN_FIXTURE_SETS:
        return JSONResponse(
            status_code=404,
            content={"error": f"Unknown fixture set: {set_name}",
                      "available": list(_BUILTIN_FIXTURE_SETS.keys())},
        )

    fixture_set = _BUILTIN_FIXTURE_SETS[set_name]
    _fixtures.update(fixture_set)

    return {
        "status": "loaded",
        "set_name": set_name,
        "endpoints_configured": list(_fixtures.keys()),
    }


@app.post("/admin/set-fixture")
async def admin_set_fixture(request: Request):
    """
    Override a single endpoint's fixture for the current scenario.
    Body: {"endpoint": "GET /api/tasks", "status": 500, "body": {"error": "Mock error"}}
    """
    body = await request.json()
    endpoint = body.get("endpoint", "")
    status = body.get("status", 200)
    response_body = body.get("body")

    # Default error body for non-2xx status codes
    if status >= 400 and response_body is None:
        response_body = {"error": "Mock error"}

    _fixtures[endpoint] = {"status": status, "body": response_body}

    return {
        "status": "configured",
        "endpoint": endpoint,
        "response_status": status,
    }


@app.get("/admin/state")
async def admin_state():
    """Inspect current fixture configuration — useful for debugging."""
    return {
        "fixture_count": len(_fixtures),
        "configured_endpoints": {
            key: {"status": val.get("status"), "has_body": val.get("body") is not None}
            for key, val in _fixtures.items()
        },
        "available_fixture_sets": list(_BUILTIN_FIXTURE_SETS.keys()),
    }


# ── Entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")
