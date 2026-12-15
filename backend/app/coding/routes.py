"""Coding Examination APIs (C, Python, Java) backed by the isolated execution service."""
from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.coding.executor_client import submit_to_isolated_executor
from app.core.auth import require_roles
from app.core.config import settings
from app.database.db import db_session, log_audit, utc_now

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
    with db_session() as db:
        filters: dict = {}
        if category:
            filters["category"] = category
        rows = db.find(
            "coding_problems",
            filters,
            projection={
                "id": 1,
                "title": 1,
                "slug": 1,
                "category": 1,
                "difficulty": 1,
                "description": 1,
                "input_format": 1,
                "output_format": 1,
                "constraints": 1,
                "allowed_languages_json": 1,
                "time_limit_seconds": 1,
                "memory_limit_mb": 1,
                "total_marks": 1,
                "partial_marking": 1,
                "starter_code_json": 1,
            },
            sort=[("id", 1)],
        )
        for r in rows:
            r["allowed_languages"] = r.pop("allowed_languages_json", ["c", "python", "java"])
            r["starter_code"] = r.pop("starter_code_json", {})
            # Strictly hide non-sample test cases from students
            if user["role"] == "STUDENT":
                r["sample_test_cases"] = db.find(
                    "coding_test_cases",
                    {"problem_id": r["id"], "is_sample": 1},
                    projection={"id": 1, "input_data": 1, "expected_output": 1, "marks": 1},
                    sort=[("order_index", 1)],
                )
            else:
                r["test_cases"] = db.find(
                    "coding_test_cases",
                    {"problem_id": r["id"]},
                    sort=[("order_index", 1)],
                )
    return {"problems": rows}


@router.post("/problems", status_code=201)
def create_coding_problem(
    payload: CodingProblemCreate,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    slug = re.sub(r"[^a-z0-9]+", "-", payload.title.lower()).strip("-")
    with db_session() as db:
        pid = db.insert(
            "coding_problems",
            {
                "title": payload.title,
                "slug": slug,
                "category": payload.category,
                "difficulty": payload.difficulty,
                "description": payload.description,
                "input_format": payload.input_format,
                "output_format": payload.output_format,
                "constraints": payload.constraints,
                "allowed_languages_json": list(payload.allowed_languages),
                "time_limit_seconds": payload.time_limit_seconds,
                "memory_limit_mb": payload.memory_limit_mb,
                "total_marks": payload.total_marks,
                "partial_marking": int(payload.partial_marking),
                "starter_code_json": dict(payload.starter_code),
                "created_by": user["id"],
                "created_at": utc_now(),
            },
        )
        for idx, tc in enumerate(payload.test_cases):
            db.insert(
                "coding_test_cases",
                {
                    "problem_id": pid,
                    "input_data": tc.input_data,
                    "expected_output": tc.expected_output,
                    "is_sample": int(tc.is_sample),
                    "marks": tc.marks,
                    "order_index": idx,
                },
            )
        log_audit(db, user["id"], user["role"], "CREATE_CODING_PROBLEM", "coding_problem", str(pid))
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
    with db_session() as db:
        problem = db.find_one("coding_problems", {"id": payload.problem_id})
        if not problem:
            raise HTTPException(status_code=404, detail="Coding problem not found.")
        allowed = problem["allowed_languages_json"]
        if payload.language not in allowed:
            raise HTTPException(status_code=400, detail=f"Language '{payload.language}' is not enabled for this problem.")

        tc_filter: dict = {"problem_id": payload.problem_id}
        if payload.run_sample_only:
            tc_filter["is_sample"] = 1
        tcs = db.find(
            "coding_test_cases",
            tc_filter,
            projection={"id": 1, "input_data": 1, "expected_output": 1, "is_sample": 1, "marks": 1},
            sort=[("order_index", 1)],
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
        with db_session() as db:
            submission_id = db.insert(
                "coding_submissions",
                {
                    "attempt_id": payload.attempt_id,
                    "student_id": stu["id"],
                    "problem_id": payload.problem_id,
                    "language": payload.language,
                    "source_code": payload.source_code,
                    "is_run_only": int(payload.run_sample_only),
                    "status": eval_result["status"],
                    "passed_cases": eval_result["passed_cases"],
                    "total_cases": eval_result["total_cases"],
                    "marks_obtained": eval_result["marks_obtained"],
                    "max_marks": eval_result["max_marks"],
                    "execution_time_ms": eval_result["execution_time_ms"],
                    "memory_kb": eval_result["memory_kb"],
                    "compiler_output": eval_result["compiler_output"],
                    "results_json": eval_result["test_results"],
                    "submitted_at": utc_now(),
                },
            )

    return {"submission_id": submission_id, "run_sample_only": payload.run_sample_only, **eval_result}


@router.get("/submissions/me")
def my_coding_submissions(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as db:
        submissions = db.find(
            "coding_submissions",
            {"student_id": stu["id"]},
            projection={
                "id": 1,
                "problem_id": 1,
                "language": 1,
                "status": 1,
                "passed_cases": 1,
                "total_cases": 1,
                "marks_obtained": 1,
                "max_marks": 1,
                "execution_time_ms": 1,
                "submitted_at": 1,
                "is_run_only": 1,
            },
            sort=[("submitted_at", -1)],
            limit=50,
        )
        problem_ids = [s["problem_id"] for s in submissions]
        problems = (
            db.find(
                "coding_problems",
                {"id": {"$in": problem_ids}},
                projection={"id": 1, "title": 1},
            )
            if problem_ids
            else []
        )
        titles = {p["id"]: p["title"] for p in problems}
        rows = []
        for s in submissions:
            if s["problem_id"] not in titles:
                continue
            rows.append(
                {
                    "id": s["id"],
                    "problem_id": s["problem_id"],
                    "problem_title": titles[s["problem_id"]],
                    "language": s["language"],
                    "status": s["status"],
                    "passed_cases": s["passed_cases"],
                    "total_cases": s["total_cases"],
                    "marks_obtained": s["marks_obtained"],
                    "max_marks": s["max_marks"],
                    "execution_time_ms": s["execution_time_ms"],
                    "submitted_at": s["submitted_at"],
                    "is_run_only": s["is_run_only"],
                }
            )
    return {"submissions": rows}


@router.post("/problems/{problem_id}/test-cases", status_code=201)
def add_custom_test_cases(
    problem_id: int,
    test_cases: list[TestCaseCreate],
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        prob = db.find_one("coding_problems", {"id": problem_id}, projection={"id": 1})
        if not prob:
            raise HTTPException(status_code=404, detail="Coding problem not found.")
        last = db.find_one(
            "coding_test_cases",
            {"problem_id": problem_id},
            projection={"order_index": 1},
            sort=[("order_index", -1)],
        )
        max_idx = int(last["order_index"]) if last else -1
        for offset, tc in enumerate(test_cases, start=1):
            db.insert(
                "coding_test_cases",
                {
                    "problem_id": problem_id,
                    "input_data": tc.input_data,
                    "expected_output": tc.expected_output,
                    "is_sample": int(tc.is_sample),
                    "marks": tc.marks,
                    "order_index": max_idx + offset,
                },
            )
        log_audit(db, user["id"], user["role"], "ADD_CUSTOM_TEST_CASES", "coding_problem", str(problem_id), {"count": len(test_cases)})
    return {"problem_id": problem_id, "added": len(test_cases)}


@router.delete("/problems/{problem_id}/test-cases/{test_case_id}")
def delete_test_case(
    problem_id: int,
    test_case_id: int,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        deleted = db.delete_one(
            "coding_test_cases",
            {"id": test_case_id, "problem_id": problem_id},
        )
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Test case not found.")
        log_audit(db, user["id"], user["role"], "DELETE_TEST_CASE", "coding_problem", str(problem_id), {"test_case_id": test_case_id})
    return {"deleted": True}


@router.delete("/problems/{problem_id}")
def delete_coding_problem(
    problem_id: int,
    user: dict = Depends(require_roles("SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR")),
):
    with db_session() as db:
        used = db.count("exam_coding_problems", {"problem_id": problem_id})
        submissions = db.count("coding_submissions", {"problem_id": problem_id})
        if used or submissions:
            raise HTTPException(
                status_code=409,
                detail="This coding problem has examination or submission history and cannot be deleted.",
            )
        deleted = db.delete_one("coding_problems", {"id": problem_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Coding problem not found.")
        db.delete_many("coding_test_cases", {"problem_id": problem_id})
        db.delete_many("exam_coding_problems", {"problem_id": problem_id})
        db.delete_many("coding_submissions", {"problem_id": problem_id})
        log_audit(db, user["id"], user["role"], "DELETE_CODING_PROBLEM", "coding_problem", str(problem_id))
    return {"deleted": True}
