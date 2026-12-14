"""
Client for the isolated code execution service.

Never executes student code inside the FastAPI server process:
  1. Calls the standalone HTTP executor service (EXECUTOR_SERVICE_URL) when running.
  2. In local single-command test/dev mode when the HTTP service isn't started,
     spawns a dedicated isolated subprocess worker (`executor/worker_cli.py`) via stdin/stdout JSON.

If the HTTP service answers with an error, that error is reported instead of
being hidden by the fallback. Falling back after a timeout would also risk
running the same submission twice, so timeouts are reported directly.
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

WORKER_CLI = Path(__file__).resolve().parents[2] / "executor" / "worker_cli.py"


def _execution_timeout(payload: dict[str, Any]) -> float:
    """Allow for the queue wait, compilation, and every test case."""
    cases = payload.get("test_cases") or []
    per_case = float(payload.get("time_limit_seconds") or 2.0)
    return min(300.0, 45.0 + len(cases) * per_case)


def _error_result(payload: dict[str, Any], message: str) -> dict[str, Any]:
    test_cases = payload.get("test_cases") or []
    total_marks = 0.0
    for tc in test_cases:
        try:
            total_marks += float(tc.get("marks") or 0)
        except (TypeError, ValueError):
            pass
    return {
        "status": "INTERNAL_EVALUATION_ERROR",
        "passed_cases": 0,
        "total_cases": len(test_cases),
        "marks_obtained": 0.0,
        "max_marks": total_marks,
        "execution_time_ms": 0.0,
        "memory_kb": 0,
        "compiler_output": message[:2000],
        "test_results": [],
    }


def submit_to_isolated_executor(payload: dict[str, Any]) -> dict[str, Any]:
    timeout = _execution_timeout(payload)
    try:
        resp = httpx.post(
            f"{settings.EXECUTOR_SERVICE_URL.rstrip('/')}/execute",
            json=payload,
            headers={"X-Executor-Secret": settings.EXECUTOR_SHARED_SECRET},
            timeout=timeout,
            # A loopback executor must never be reached through an HTTP proxy
            # configured in the host environment.
            trust_env=False,
        )
        if resp.status_code == 200:
            try:
                return resp.json()
            except ValueError:
                logger.exception("Executor service returned invalid JSON.")
                return _error_result(payload, "Executor service returned invalid JSON.")
        logger.error(
            "Executor service returned HTTP %s: %s",
            resp.status_code,
            resp.text[:500],
        )
        return _error_result(
            payload,
            f"The isolated execution service returned HTTP {resp.status_code}.",
        )
    except (httpx.ConnectError, httpx.ConnectTimeout):
        # Expected when only the API is running (no separate executor process).
        logger.debug("Executor service is not reachable; using the subprocess worker.")
    except httpx.TimeoutException:
        logger.warning("Executor service timed out after %.0f seconds.", timeout)
        return _error_result(payload, "Execution timed out in the isolated executor.")
    except httpx.HTTPError as exc:
        logger.warning(
            "Executor service request failed (%s); using the subprocess worker.",
            exc,
        )
    except Exception:
        logger.exception("Unexpected executor client error.")
        return _error_result(payload, "Could not contact the isolated execution service.")

    # Fallback: separate OS worker process (still outside the FastAPI server process).
    try:
        proc = subprocess.run(
            [sys.executable, str(WORKER_CLI)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=timeout + 10,
        )
    except subprocess.TimeoutExpired:
        logger.warning("Subprocess worker timed out after %.0f seconds.", timeout + 10)
        return _error_result(payload, "Execution timed out.")
    except OSError as exc:
        logger.exception("Could not start the subprocess worker.")
        return _error_result(payload, f"Could not start the execution worker: {exc}")

    if proc.returncode != 0:
        logger.error(
            "Subprocess worker exited with code %s: %s",
            proc.returncode,
            (proc.stderr or "")[:1000],
        )
        return _error_result(
            payload,
            (proc.stderr or "Worker execution failed")[:2000],
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        logger.exception("Subprocess worker returned invalid JSON.")
        return _error_result(
            payload,
            (proc.stderr or "Worker returned invalid JSON")[:2000],
        )
