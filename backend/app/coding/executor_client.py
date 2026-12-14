"""
Client for the isolated code execution service.
Never executes student code inside the FastAPI server process:
  1. Calls the standalone HTTP executor service (EXECUTOR_SERVICE_URL) when running.
  2. In local single-command test/dev mode when the HTTP service isn't started,
     spawns a dedicated isolated subprocess worker (`executor/worker_cli.py`) via stdin/stdout JSON.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings

WORKER_CLI = Path(__file__).resolve().parents[2] / "executor" / "worker_cli.py"


def submit_to_isolated_executor(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        resp = httpx.post(
            f"{settings.EXECUTOR_SERVICE_URL.rstrip('/')}/execute",
            json=payload,
            headers={"X-Executor-Secret": settings.EXECUTOR_SHARED_SECRET},
            timeout=30.0,
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass

    # Fallback: separate OS worker process (still completely outside the FastAPI server process)
    proc = subprocess.run(
        [sys.executable, str(WORKER_CLI)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=35,
    )
    if proc.returncode != 0:
        return {
            "status": "INTERNAL_EVALUATION_ERROR",
            "passed_cases": 0,
            "total_cases": len(payload.get("test_cases", [])),
            "marks_obtained": 0.0,
            "max_marks": sum(tc.get("marks", 0) for tc in payload.get("test_cases", [])),
            "execution_time_ms": 0.0,
            "memory_kb": 0,
            "compiler_output": (proc.stderr or "Worker execution failed")[:2000],
            "test_results": [],
        }
    return json.loads(proc.stdout)
