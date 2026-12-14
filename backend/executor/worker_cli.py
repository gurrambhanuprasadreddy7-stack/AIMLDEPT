"""Standalone OS process wrapper for isolated code execution."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from executor.executor_service import ExecutionRequest, execute_submission_isolated


def main() -> None:
    raw = sys.stdin.read()
    data = json.loads(raw)
    req = ExecutionRequest(**data)
    result = execute_submission_isolated(req)
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
