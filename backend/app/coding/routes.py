"""Coding Examination APIs (C, Python, Java) backed by the isolated execution service."""
from __future__ import annotations

import json
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.coding.executor_client import submit_to_isolated_executor
from app.core.auth import require_roles
from app.core.config import settings
from app.database.db import db_session, log_audit, row_to_dict, rows_to_dicts, utc_now

router = APIRouter(prefix="/coding", tags=["Coding Examinations"])


class TestCaseCreate(BaseModel):
    input_data: str = ""
    expected_output: str
    is_sample: bool = False
    marks: float = Field(default=2.0, gt=0)


class CodingProblemCreate(BaseModel):
    title: str = Field(..., min_length=3)
    category: str = "Arrays"
    difficulty: str = Field(default="MEDIUM")
    description: str
    input_format: str = ""
    output_format: str = ""
    constraints: str = ""
    allowed_languages: list[str] = ["c", "python", "java"]
    time_limit_seconds: float = Field(
        default=float(settings.EXECUTOR_TIMEOUT_SECONDS), ge=0.5, le=10.0
    )
    memory_limit_mb: int = Field(
        default=settings.EXECUTOR_MEMORY_LIMIT_MB, ge=64, le=512
    )
    total_marks: float = Field(default=20.0, gt=0)
    partial_marking: bool = True
    starter_code: dict[str, str] = {}
    test_cases: list[TestCaseCreate] = Field(..., max_length=100)


class CodeSubmissionRequest(BaseModel):
    problem_id: int
    language: str = Field(...)
    source_code: str = Field(..., min_length=1, max_length=65536)
    attempt_id: Optional[int] = None
    run_sample_only: bool = False


@router.get("/problems")
def list_coding_problems(
    category: Optional[str] = None,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        sql = "SELECT id, title, slug, category, difficulty, description, input_format, output_format, constraints, allowed_languages_json, time_limit_seconds, memory_limit_mb, total_marks, partial_marking, starter_code_json FROM coding_problems"
        params: list = []
        if category:
            sql += " WHERE category = ?"
            params.append(category)
        sql += " ORDER BY id ASC"
        rows = rows_to_dicts(conn.execute(sql, params).fetchall())
        for r in rows:
            r["allowed_languages"] = json.loads(r.pop("allowed_languages_json", '["c","python","java"]'))
            r["starter_code"] = json.loads(r.pop("starter_code_json", "{}"))
            # Strictly hide non-sample test cases from students
            if user["role"] == "STUDENT":
                r["sample_test_cases"] = rows_to_dicts(
                    conn.execute(
                        "SELECT id, input_data, expected_output, marks FROM coding_test_cases WHERE problem_id = ? AND is_sample = 1 ORDER BY order_index ASC",
                        (r["id"],),
                    ).fetchall()
                )
            else:
                r["test_cases"] = rows_to_dicts(
                    conn.execute(
                        "SELECT * FROM coding_test_cases WHERE problem_id = ? ORDER BY order_index ASC",
                        (r["id"],),
                    ).fetchall()
                )
    return {"problems": rows}


@router.post("/problems", status_code=201)
def create_coding_problem(
    payload: CodingProblemCreate,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    slug = re.sub(r"[^a-z0-9]+", "-", payload.title.lower()).strip("-")
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO coding_problems
              (title, slug, category, difficulty, description, input_format, output_format, constraints,
               allowed_languages_json, time_limit_seconds, memory_limit_mb, total_marks, partial_marking, starter_code_json, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.title,
                slug,
                payload.category,
                payload.difficulty,
                payload.description,
                payload.input_format,
                payload.output_format,
                payload.constraints,
                json.dumps(payload.allowed_languages),
                payload.time_limit_seconds,
                payload.memory_limit_mb,
                payload.total_marks,
                int(payload.partial_marking),
                json.dumps(payload.starter_code),
                user["id"],
            ),
        )
        pid = cur.lastrowid
        for idx, tc in enumerate(payload.test_cases):
            conn.execute(
                """
                INSERT INTO coding_test_cases (problem_id, input_data, expected_output, is_sample, marks, order_index)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (pid, tc.input_data, tc.expected_output, int(tc.is_sample), tc.marks, idx),
            )
        log_audit(conn, user["id"], user["role"], "CREATE_CODING_PROBLEM", "coding_problem", str(pid))
    return {"id": pid, "slug": slug, "test_cases_added": len(payload.test_cases)}


@router.post("/submit")
def submit_code(
    payload: CodeSubmissionRequest,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "PLACEMENT_COORDINATOR", "SUPER_ADMIN")),
):
    if not settings.CODING_EXECUTION_ENABLED:
        raise HTTPException(
            status_code=503,
            detail=(
                "Code execution is disabled on this deployment. Contact the "
                "administrator if coding examinations should be enabled."
            ),
        )
    with db_session() as conn:
        problem = row_to_dict(conn.execute("SELECT * FROM coding_problems WHERE id = ?", (payload.problem_id,)).fetchone())
        if not problem:
            raise HTTPException(status_code=404, detail="Coding problem not found.")
        allowed = json.loads(problem["allowed_languages_json"])
        if payload.language not in allowed:
            raise HTTPException(status_code=400, detail=f"Language '{payload.language}' is not enabled for this problem.")

        if payload.run_sample_only:
            tcs = rows_to_dicts(
                conn.execute(
                    "SELECT id, input_data, expected_output, is_sample, marks FROM coding_test_cases WHERE problem_id = ? AND is_sample = 1 ORDER BY order_index ASC",
                    (payload.problem_id,),
                ).fetchall()
            )
        else:
            tcs = rows_to_dicts(
                conn.execute(
                    "SELECT id, input_data, expected_output, is_sample, marks FROM coding_test_cases WHERE problem_id = ? ORDER BY order_index ASC",
                    (payload.problem_id,),
                ).fetchall()
            )

    exec_payload = {
        "language": payload.language,
        "source_code": payload.source_code,
        "test_cases": [
            {
                "id": tc["id"],
                "input_data": tc["input_data"],
                "expected_output": tc["expected_output"],
                "is_sample": bool(tc["is_sample"]),
                "marks": float(tc["marks"]),
            }
            for tc in tcs
        ],
        "time_limit_seconds": float(problem["time_limit_seconds"]),
        "memory_limit_mb": int(problem["memory_limit_mb"]),
        "partial_marking": bool(problem["partial_marking"]),
    }

    eval_result = submit_to_isolated_executor(exec_payload)

    submission_id = None
    stu = user.get("student_profile")
    if stu:
        with db_session() as conn:
            cur = conn.execute(
                """
                INSERT INTO coding_submissions
                  (attempt_id, student_id, problem_id, language, source_code, is_run_only, status,
                   passed_cases, total_cases, marks_obtained, max_marks, execution_time_ms, memory_kb, compiler_output, results_json, submitted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.attempt_id,
                    stu["id"],
                    payload.problem_id,
                    payload.language,
                    payload.source_code,
                    int(payload.run_sample_only),
                    eval_result["status"],
                    eval_result["passed_cases"],
                    eval_result["total_cases"],
                    eval_result["marks_obtained"],
                    eval_result["max_marks"],
                    eval_result["execution_time_ms"],
                    eval_result["memory_kb"],
                    eval_result["compiler_output"],
                    json.dumps(eval_result["test_results"]),
                    utc_now(),
                ),
            )
            submission_id = cur.lastrowid

    return {"submission_id": submission_id, "run_sample_only": payload.run_sample_only, **eval_result}


@router.get("/submissions/me")
def my_coding_submissions(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT cs.id, cs.problem_id, cp.title AS problem_title, cs.language, cs.status,
                       cs.passed_cases, cs.total_cases, cs.marks_obtained, cs.max_marks,
                       cs.execution_time_ms, cs.submitted_at, cs.is_run_only
                FROM coding_submissions cs
                JOIN coding_problems cp ON cp.id = cs.problem_id
                WHERE cs.student_id = ?
                ORDER BY cs.submitted_at DESC
                LIMIT 50
                """,
                (stu["id"],),
            ).fetchall()
        )
    return {"submissions": rows}


@router.post("/problems/{problem_id}/test-cases", status_code=201)
def add_custom_test_cases(
    problem_id: int,
    test_cases: list[TestCaseCreate],
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        prob = row_to_dict(conn.execute("SELECT id FROM coding_problems WHERE id = ?", (problem_id,)).fetchone())
        if not prob:
            raise HTTPException(status_code=404, detail="Coding problem not found.")
        max_idx = conn.execute("SELECT COALESCE(MAX(order_index), -1) FROM coding_test_cases WHERE problem_id = ?", (problem_id,)).fetchone()[0]
        for offset, tc in enumerate(test_cases, start=1):
            conn.execute(
                "INSERT INTO coding_test_cases (problem_id, input_data, expected_output, is_sample, marks, order_index) VALUES (?, ?, ?, ?, ?, ?)",
                (problem_id, tc.input_data, tc.expected_output, int(tc.is_sample), tc.marks, max_idx + offset),
            )
        log_audit(conn, user["id"], user["role"], "ADD_CUSTOM_TEST_CASES", "coding_problem", str(problem_id), {"count": len(test_cases)})
    return {"problem_id": problem_id, "added": len(test_cases)}


@router.delete("/problems/{problem_id}/test-cases/{test_case_id}")
def delete_test_case(
    problem_id: int,
    test_case_id: int,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        cur = conn.execute(
            "DELETE FROM coding_test_cases WHERE id = ? AND problem_id = ?",
            (test_case_id, problem_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Test case not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_TEST_CASE", "coding_problem", str(problem_id), {"test_case_id": test_case_id})
    return {"deleted": True}


@router.delete("/problems/{problem_id}")
def delete_coding_problem(
    problem_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR")),
):
    with db_session() as conn:
        used = conn.execute("SELECT COUNT(*) FROM exam_coding_problems WHERE problem_id = ?", (problem_id,)).fetchone()[0]
        submissions = conn.execute("SELECT COUNT(*) FROM coding_submissions WHERE problem_id = ?", (problem_id,)).fetchone()[0]
        if used or submissions:
            raise HTTPException(
                status_code=409,
                detail="This coding problem has examination or submission history and cannot be deleted.",
            )
        cur = conn.execute("DELETE FROM coding_problems WHERE id = ?", (problem_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Coding problem not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_CODING_PROBLEM", "coding_problem", str(problem_id))
    return {"deleted": True}
