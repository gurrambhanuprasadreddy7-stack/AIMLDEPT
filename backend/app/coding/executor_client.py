"""
Client for the isolated code execution service.

Call path:
  1. Call the standalone HTTP executor service (EXECUTOR_SERVICE_URL) when running.
  2. In local development only, when the HTTP service is not reachable and the
     configured sandbox permits it, spawn a dedicated isolated subprocess worker
     (`executor/worker_cli.py`) via stdin/stdout JSON.

Production, Docker mode, and disabled mode never degrade to the unsandboxed
process worker. An outage is reported to the caller instead.

If the HTTP service answers with an error, that error is reported instead of
being hidden by a fallback. Falling back after a timeout would also risk running
the same submission twice, so timeouts are reported directly.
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
        # Expected in development when only the API is running. The checks
        # below decide whether a subprocess worker is permitted.
        logger.debug("Executor service is not reachable; checking fallback policy.")
    except httpx.TimeoutException:
        logger.warning("Executor service timed out after %.0f seconds.", timeout)
        return _error_result(payload, "Execution timed out in the isolated executor.")
    except httpx.HTTPError as exc:
        logger.warning(
            "Executor service request failed (%s); checking fallback policy.",
            exc,
        )
    except Exception:
        logger.exception("Unexpected executor client error.")
        return _error_result(payload, "Could not contact the isolated execution service.")

    # Fallback: separate OS worker process (still outside the FastAPI server process).
    # Production and Docker deployments must never degrade to the unsandboxed
    # process runner when the executor is down: report the outage instead.
    if settings.ENVIRONMENT == "production" or settings.EXECUTOR_SANDBOX == "docker":
        logger.error("The isolated execution service is unavailable; refusing to downgrade.")
        return _error_result(
            payload,
            "The isolated execution service is unavailable. Please try again shortly.",
        )
    if settings.EXECUTOR_SANDBOX == "disabled":
        return _error_result(payload, "Code execution is disabled on this deployment.")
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
