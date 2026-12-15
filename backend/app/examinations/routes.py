"""MCQ and Combined Placement Examination APIs with configurable question counts & backend grading."""
from __future__ import annotations

import random
from collections import defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core.auth import require_roles
from app.core.uploads import read_upload_validated
from app.database.db import db_session, log_audit, utc_now

router = APIRouter(prefix="/examinations", tags=["MCQ & Combined Examinations"])

ALLOWED_STANDARD_MCQ_COUNTS = {25, 30, 40, 50, 60, 75, 100}


class QuestionCreate(BaseModel):
    category_id: int
    statement: str = Field(..., min_length=5)
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str = Field(..., min_length=1, max_length=1)
    explanation: str = ""
    difficulty: str = Field(default="MEDIUM")
    marks: float = Field(default=1.0, gt=0)
    negative_marks: float = Field(default=0.0, ge=0)


class ExamCreate(BaseModel):
    title: str = Field(..., min_length=3)
    description: str = ""
    exam_mode: str = Field(default="MCQ")
    question_count: int = Field(default=25, ge=0, le=200)
    duration_minutes: int = Field(default=30, ge=5, le=300)
    total_marks: float = Field(default=25.0, gt=0)
    negative_marking_enabled: bool = False
    passing_percentage: float = Field(default=40.0, ge=0, le=100)
    start_time: str
    end_time: str
    academic_year_id: Optional[int] = None
    semester_id: Optional[int] = None
    max_attempts: int = Field(default=1, ge=1, le=10)
    randomize_questions: bool = True
    randomize_options: bool = True
    show_solutions_after_submit: bool = False
    question_paper_id: Optional[int] = None
    assigned_student_ids: list[int] = []
    category_ids: list[int] = []
    coding_problem_ids: list[int] = []
    sections_config: list[dict] = []
    publish_immediately: bool = False


class SaveAnswerRequest(BaseModel):
    question_id: int
    selected_option: Optional[str] = None
    is_marked_for_review: bool = False


@router.get("/categories")
def list_question_categories():
    with db_session() as db:
        cats = db.find("question_categories", sort=[("id", 1)])
        question_rows = db.find("questions", projection={"category_id": 1})
    counts: dict[int, int] = defaultdict(int)
    for row in question_rows:
        counts[row["category_id"]] += 1
    rows = [
        {
            "id": cat["id"],
            "name": cat["name"],
            "group_name": cat["group_name"],
            "question_count": counts.get(cat["id"], 0),
        }
        for cat in cats
    ]
    return {"categories": rows}


@router.get("/questions")
def list_questions(
    category_id: Optional[int] = None,
    difficulty: Optional[str] = None,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        filters: dict = {}
        if category_id is not None:
            filters["category_id"] = category_id
        if difficulty:
            filters["difficulty"] = difficulty.upper()
        questions = db.find("questions", filters, sort=[("id", -1)])
        category_ids = list({q["category_id"] for q in questions})
        categories = (
            db.find(
                "question_categories",
                {"id": {"$in": category_ids}},
                projection={"id": 1, "name": 1},
            )
            if category_ids
            else []
        )
    category_names = {c["id"]: c["name"] for c in categories}
    rows = []
    for q in questions:
        if q["category_id"] not in category_names:
            continue
        row = dict(q)
        row["category_name"] = category_names[q["category_id"]]
        rows.append(row)
    return {"questions": rows}


@router.post("/questions", status_code=201)
def create_question(
    payload: QuestionCreate,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        qid = db.insert(
            "questions",
            {
                "category_id": payload.category_id,
                "statement": payload.statement,
                "option_a": payload.option_a,
                "option_b": payload.option_b,
                "option_c": payload.option_c,
                "option_d": payload.option_d,
                "correct_option": payload.correct_option,
                "explanation": payload.explanation,
                "difficulty": payload.difficulty,
                "marks": payload.marks,
                "negative_marks": payload.negative_marks,
                "created_by": user["id"],
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_QUESTION", "question", str(qid))
    return {"id": qid, "message": "MCQ question added to question bank."}


@router.put("/questions/{question_id}")
def update_question(
    question_id: int,
    payload: QuestionCreate,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        matched = db.update_one(
            "questions",
            {"id": question_id},
            {
                "$set": {
                    "category_id": payload.category_id,
                    "statement": payload.statement,
                    "option_a": payload.option_a,
                    "option_b": payload.option_b,
                    "option_c": payload.option_c,
                    "option_d": payload.option_d,
                    "correct_option": payload.correct_option,
                    "explanation": payload.explanation,
                    "difficulty": payload.difficulty,
                    "marks": payload.marks,
                    "negative_marks": payload.negative_marks,
                }
            },
        )
        if matched == 0:
            raise HTTPException(status_code=404, detail="Question not found.")
        log_audit(db, user["id"], user["role"], "UPDATE_QUESTION", "question", str(question_id))
    return {"id": question_id, "updated": True}


@router.delete("/questions/{question_id}")
def delete_question(
    question_id: int,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        used = db.count("exam_questions", {"question_id": question_id})
        if used:
            raise HTTPException(
                status_code=409,
                detail="This question is attached to an examination. Remove it from the exam before deleting.",
            )
        deleted = db.delete_one("questions", {"id": question_id})
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Question not found.")
        log_audit(db, user["id"], user["role"], "DELETE_QUESTION", "question", str(question_id))
    return {"deleted": True}


@router.post("/exams", status_code=201)
def create_exam(
    payload: ExamCreate,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    if payload.exam_mode == "MCQ" and payload.question_paper_id is None and payload.question_count not in ALLOWED_STANDARD_MCQ_COUNTS:
        raise HTTPException(
            status_code=422,
            detail=f"MCQ exam question count must be one of {sorted(ALLOWED_STANDARD_MCQ_COUNTS)}.",
        )

    with db_session() as db:
        selected_qids: list[int] = []
        coding_pids: list[int] = list(payload.coding_problem_ids)
        effective_q_count = payload.question_count

        if payload.question_paper_id is not None:
            qp = db.find_one("question_papers", {"id": payload.question_paper_id, "is_approved": 1})
            if not qp:
                raise HTTPException(status_code=404, detail="Approved HOD Question Paper not found.")
            selected_qids = list(qp.get("question_ids_json") or [])
            qp_coding = list(qp.get("coding_problem_ids_json") or [])
            if qp_coding:
                coding_pids = qp_coding
            effective_q_count = len(selected_qids)
        elif payload.exam_mode in ("MCQ", "COMBINED") and payload.question_count > 0:
            if payload.category_ids:
                pool = db.find(
                    "questions",
                    {"category_id": {"$in": payload.category_ids}},
                    projection={"id": 1},
                )
            else:
                pool = db.find("questions", projection={"id": 1})
            pool_ids = [r["id"] for r in pool]
            if len(pool_ids) < payload.question_count:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient questions in bank to publish exam: requested {payload.question_count}, available {len(pool_ids)}.",
                )
            selected_qids = random.sample(pool_ids, payload.question_count)

        if payload.exam_mode in ("CODING", "COMBINED") and not coding_pids:
            raise HTTPException(status_code=400, detail="At least one coding problem is required for CODING or COMBINED exams.")

        exam_id = db.insert(
            "exams",
            {
                "title": payload.title,
                "description": payload.description,
                "exam_mode": payload.exam_mode,
                "question_count": effective_q_count,
                "duration_minutes": payload.duration_minutes,
                "total_marks": payload.total_marks,
                "negative_marking_enabled": int(payload.negative_marking_enabled),
                "passing_percentage": payload.passing_percentage,
                "start_time": payload.start_time,
                "end_time": payload.end_time,
                "academic_year_id": payload.academic_year_id,
                "semester_id": payload.semester_id,
                "max_attempts": payload.max_attempts,
                "randomize_questions": int(payload.randomize_questions),
                "randomize_options": int(payload.randomize_options),
                "show_solutions_after_submit": int(payload.show_solutions_after_submit),
                "sections_config_json": list(payload.sections_config),
                "is_published": int(payload.publish_immediately),
                "created_by": user["id"],
                "created_at": utc_now(),
            },
        )

        for idx, qid in enumerate(selected_qids):
            db.insert(
                "exam_questions",
                {
                    "exam_id": exam_id,
                    "question_id": qid,
                    "section_name": "SECTION A – MCQ",
                    "order_index": idx,
                },
            )
        for idx, pid in enumerate(coding_pids):
            db.insert(
                "exam_coding_problems",
                {
                    "exam_id": exam_id,
                    "problem_id": pid,
                    "section_name": "SECTION C – CODING",
                    "order_index": idx,
                },
            )

        for sid in payload.assigned_student_ids:
            if not db.exists("exam_assignments", {"exam_id": exam_id, "student_id": sid}):
                db.insert("exam_assignments", {"exam_id": exam_id, "student_id": sid})

        log_audit(db, user["id"], user["role"], "CREATE_EXAM", "exam", str(exam_id), {"mode": payload.exam_mode, "questions": len(selected_qids), "assigned_students": len(payload.assigned_student_ids)})
    return {"id": exam_id, "assigned_questions": len(selected_qids), "assigned_coding_problems": len(coding_pids), "is_published": payload.publish_immediately}


@router.post("/exams/{exam_id}/publish")
def publish_exam(
    exam_id: int,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        exam = db.find_one("exams", {"id": exam_id})
        if not exam:
            raise HTTPException(status_code=404, detail="Exam not found.")
        q_assigned = db.count("exam_questions", {"exam_id": exam_id})
        if exam["exam_mode"] in ("MCQ", "COMBINED") and q_assigned < exam["question_count"]:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot publish exam: only {q_assigned} of {exam['question_count']} required questions are assigned.",
            )
        db.update_one("exams", {"id": exam_id}, {"$set": {"is_published": 1}})
        log_audit(db, user["id"], user["role"], "PUBLISH_EXAM", "exam", str(exam_id))
    return {"id": exam_id, "is_published": True}


@router.get("/exams")
def list_exams(user: dict = Depends(require_roles("STUDENT", "FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN"))):
    with db_session() as db:
        if user["role"] == "STUDENT":
            stu = user.get("student_profile")
            stu_id = stu["id"] if stu else -1
            published = db.find(
                "exams",
                {"is_published": 1},
                sort=[("created_at", -1), ("id", -1)],
            )
            exam_ids = [e["id"] for e in published]
            assignments = (
                db.find(
                    "exam_assignments",
                    {"exam_id": {"$in": exam_ids}},
                    projection={"exam_id": 1, "student_id": 1},
                )
                if exam_ids
                else []
            )
            assigned_by_exam: dict[int, set[int]] = defaultdict(set)
            for row in assignments:
                assigned_by_exam[row["exam_id"]].add(row["student_id"])
            exams = [
                e
                for e in published
                if not assigned_by_exam.get(e["id"]) or stu_id in assigned_by_exam[e["id"]]
            ]
        else:
            exams = db.find("exams", sort=[("created_at", -1), ("id", -1)])
    for e in exams:
        e["sections_config"] = e.pop("sections_config_json", [])
    return {"exams": exams}


@router.post("/exams/{exam_id}/start")
def start_exam_attempt(exam_id: int, user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    if not stu:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    with db_session() as db:
        exam = db.find_one("exams", {"id": exam_id, "is_published": 1})
        if not exam:
            raise HTTPException(status_code=404, detail="Published exam not found.")
        total_assigned = db.count("exam_assignments", {"exam_id": exam_id})
        if total_assigned > 0:
            is_assigned = db.exists(
                "exam_assignments",
                {"exam_id": exam_id, "student_id": stu["id"]},
            )
            if not is_assigned:
                raise HTTPException(status_code=403, detail="This examination is not assigned to your student login.")

        prior = db.count(
            "exam_attempts",
            {"exam_id": exam_id, "student_id": stu["id"]},
        )
        if prior >= exam["max_attempts"]:
            raise HTTPException(status_code=403, detail="Maximum attempts reached for this examination.")

        attempt_id = db.insert(
            "exam_attempts",
            {
                "exam_id": exam_id,
                "student_id": stu["id"],
                "attempt_number": prior + 1,
                "status": "IN_PROGRESS",
                "started_at": utc_now(),
                "submitted_at": None,
                "time_taken_seconds": 0,
                "mcq_score": 0.0,
                "coding_score": 0.0,
                "total_score": 0.0,
                "max_score": exam["total_marks"],
                "percentage": 0.0,
                "passed": 0,
                "summary_json": {},
            },
        )

        # Never expose correct_option or explanation while exam is in progress
        exam_questions = db.find(
            "exam_questions",
            {"exam_id": exam_id},
            sort=[("order_index", 1)],
        )
        qids = [row["question_id"] for row in exam_questions]
        questions = (
            db.find(
                "questions",
                {"id": {"$in": qids}},
                projection={
                    "id": 1,
                    "category_id": 1,
                    "statement": 1,
                    "option_a": 1,
                    "option_b": 1,
                    "option_c": 1,
                    "option_d": 1,
                    "difficulty": 1,
                    "marks": 1,
                },
            )
            if qids
            else []
        )
        question_map = {q["id"]: q for q in questions}
        category_ids = list({q["category_id"] for q in questions})
        categories = (
            db.find(
                "question_categories",
                {"id": {"$in": category_ids}},
                projection={"id": 1, "name": 1},
            )
            if category_ids
            else []
        )
        category_map = {c["id"]: c["name"] for c in categories}
        qs = []
        for link in exam_questions:
            q = question_map.get(link["question_id"])
            if not q or q["category_id"] not in category_map:
                continue
            qs.append(
                {
                    "id": q["id"],
                    "statement": q["statement"],
                    "option_a": q["option_a"],
                    "option_b": q["option_b"],
                    "option_c": q["option_c"],
                    "option_d": q["option_d"],
                    "difficulty": q["difficulty"],
                    "marks": q["marks"],
                    "section_name": link.get("section_name"),
                    "category_name": category_map[q["category_id"]],
                }
            )
        if exam["randomize_questions"]:
            random.shuffle(qs)

        exam_coding = db.find(
            "exam_coding_problems",
            {"exam_id": exam_id},
            sort=[("order_index", 1)],
        )
        problem_ids = [row["problem_id"] for row in exam_coding]
        problems = (
            db.find(
                "coding_problems",
                {"id": {"$in": problem_ids}},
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
                    "starter_code_json": 1,
                },
            )
            if problem_ids
            else []
        )
        problem_map = {p["id"]: p for p in problems}
        coding_probs = []
        for link in exam_coding:
            source = problem_map.get(link["problem_id"])
            if not source:
                continue
            cp = dict(source)
            cp["allowed_languages"] = cp.pop("allowed_languages_json", ["c", "python", "java"])
            cp["starter_code"] = cp.pop("starter_code_json", {})
            cp["sample_test_cases"] = db.find(
                "coding_test_cases",
                {"problem_id": cp["id"], "is_sample": 1},
                projection={"id": 1, "input_data": 1, "expected_output": 1, "marks": 1},
                sort=[("order_index", 1)],
            )
            coding_probs.append(cp)

    return {
        "attempt_id": attempt_id,
        "exam": {
            "id": exam["id"],
            "title": exam["title"],
            "exam_mode": exam["exam_mode"],
            "duration_minutes": exam["duration_minutes"],
            "total_marks": exam["total_marks"],
            "negative_marking_enabled": bool(exam["negative_marking_enabled"]),
        },
        "questions": qs,
        "coding_problems": coding_probs,
    }


@router.post("/attempts/{attempt_id}/answer")
def save_student_answer(attempt_id: int, payload: SaveAnswerRequest, user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as db:
        attempt = db.find_one("exam_attempts", {"id": attempt_id, "student_id": stu["id"]})
        if not attempt or attempt["status"] != "IN_PROGRESS":
            raise HTTPException(status_code=400, detail="Active exam attempt not found.")
        existing = db.find_one(
            "student_answers",
            {"attempt_id": attempt_id, "question_id": payload.question_id},
            projection={"id": 1},
        )
        if existing:
            db.update_one(
                "student_answers",
                {"id": existing["id"]},
                {
                    "$set": {
                        "selected_option": payload.selected_option,
                        "is_marked_for_review": int(payload.is_marked_for_review),
                        "saved_at": utc_now(),
                    }
                },
            )
        else:
            db.insert(
                "student_answers",
                {
                    "attempt_id": attempt_id,
                    "question_id": payload.question_id,
                    "selected_option": payload.selected_option,
                    "is_marked_for_review": int(payload.is_marked_for_review),
                    "is_correct": None,
                    "marks_awarded": 0.0,
                    "saved_at": utc_now(),
                },
            )
    return {"saved": True, "question_id": payload.question_id}


@router.post("/attempts/{attempt_id}/submit")
def submit_exam_attempt(attempt_id: int, user: dict = Depends(require_roles("STUDENT"))):
    """Backend-only automatic evaluation of MCQ answers + aggregation of coding scores."""
    stu = user.get("student_profile")
    with db_session() as db:
        attempt = db.find_one("exam_attempts", {"id": attempt_id, "student_id": stu["id"]})
        if not attempt:
            raise HTTPException(status_code=404, detail="Attempt not found.")
        if attempt["status"] == "EVALUATED":
            raise HTTPException(status_code=400, detail="Attempt already evaluated.")

        exam = db.find_one("exams", {"id": attempt["exam_id"]})
        exam_questions = db.find("exam_questions", {"exam_id": exam["id"]})
        qids = [row["question_id"] for row in exam_questions]
        questions = (
            db.find(
                "questions",
                {"id": {"$in": qids}},
                projection={
                    "id": 1,
                    "category_id": 1,
                    "correct_option": 1,
                    "marks": 1,
                    "negative_marks": 1,
                    "explanation": 1,
                },
            )
            if qids
            else []
        )
        question_map = {q["id"]: q for q in questions}
        category_ids = list({q["category_id"] for q in questions})
        categories = (
            db.find(
                "question_categories",
                {"id": {"$in": category_ids}},
                projection={"id": 1, "name": 1},
            )
            if category_ids
            else []
        )
        category_map = {c["id"]: c["name"] for c in categories}
        exam_qs = []
        for q in questions:
            if q["category_id"] not in category_map:
                continue
            item = dict(q)
            item["category_name"] = category_map[q["category_id"]]
            exam_qs.append(item)

        ans_rows = db.find(
            "student_answers",
            {"attempt_id": attempt_id},
            projection={"question_id": 1, "selected_option": 1},
        )
        ans_map = {r["question_id"]: r.get("selected_option") for r in ans_rows}

        correct = 0
        incorrect = 0
        unanswered = 0
        mcq_score = 0.0
        negative_deducted = 0.0
        mcq_max = 0.0
        category_breakdown: dict[str, dict] = {}

        for q in exam_qs:
            mcq_max += q["marks"]
            cat = q["category_name"]
            if cat not in category_breakdown:
                category_breakdown[cat] = {"total": 0, "correct": 0, "marks": 0.0, "max_marks": 0.0}
            category_breakdown[cat]["total"] += 1
            category_breakdown[cat]["max_marks"] += q["marks"]

            sel = ans_map.get(q["id"])
            if not sel:
                unanswered += 1
                continue
            if sel == q["correct_option"]:
                correct += 1
                mcq_score += q["marks"]
                category_breakdown[cat]["correct"] += 1
                category_breakdown[cat]["marks"] += q["marks"]
                db.update_one(
                    "student_answers",
                    {"attempt_id": attempt_id, "question_id": q["id"]},
                    {"$set": {"is_correct": 1, "marks_awarded": q["marks"]}},
                )
            else:
                incorrect += 1
                neg = q["negative_marks"] if exam["negative_marking_enabled"] else 0.0
                negative_deducted += neg
                mcq_score -= neg
                category_breakdown[cat]["marks"] -= neg
                db.update_one(
                    "student_answers",
                    {"attempt_id": attempt_id, "question_id": q["id"]},
                    {"$set": {"is_correct": 0, "marks_awarded": -neg}},
                )

        # Best coding submission per problem in this attempt
        coding_submissions = db.find(
            "coding_submissions",
            {"attempt_id": attempt_id, "is_run_only": 0},
            projection={"problem_id": 1, "marks_obtained": 1},
        )
        best_by_problem: dict[int, float] = {}
        for sub in coding_submissions:
            marks = float(sub.get("marks_obtained") or 0.0)
            pid = sub["problem_id"]
            if pid not in best_by_problem or marks > best_by_problem[pid]:
                best_by_problem[pid] = marks
        coding_rows = [
            {"problem_id": pid, "best_marks": marks}
            for pid, marks in best_by_problem.items()
        ]
        coding_score = sum(float(r["best_marks"] or 0.0) for r in coding_rows)

        exam_coding = db.find(
            "exam_coding_problems",
            {"exam_id": exam["id"]},
            projection={"problem_id": 1},
        )
        coding_problem_ids = [row["problem_id"] for row in exam_coding]
        coding_problems = (
            db.find(
                "coding_problems",
                {"id": {"$in": coding_problem_ids}},
                projection={"id": 1, "total_marks": 1},
            )
            if coding_problem_ids
            else []
        )
        max_score = round(mcq_max + sum(float(p.get("total_marks") or 0.0) for p in coding_problems), 2) or float(exam["total_marks"])
        total_score = round(max(0.0, mcq_score) + coding_score, 2)
        percentage = round((total_score / max_score) * 100.0, 2) if max_score > 0 else 0.0
        passed = int(percentage >= float(exam["passing_percentage"]))

        summary = {
            "correct": correct,
            "incorrect": incorrect,
            "unanswered": unanswered,
            "negative_marks_deducted": round(negative_deducted, 2),
            "category_breakdown": category_breakdown,
        }
        db.update_one(
            "exam_attempts",
            {"id": attempt_id},
            {
                "$set": {
                    "status": "EVALUATED",
                    "submitted_at": utc_now(),
                    "mcq_score": round(mcq_score, 2),
                    "coding_score": round(coding_score, 2),
                    "total_score": total_score,
                    "max_score": max_score,
                    "percentage": percentage,
                    "passed": passed,
                    "summary_json": summary,
                }
            },
        )

    return {
        "attempt_id": attempt_id,
        "mcq_score": round(mcq_score, 2),
        "coding_score": round(coding_score, 2),
        "total_score": total_score,
        "max_score": max_score,
        "percentage": percentage,
        "passed": bool(passed),
        "summary": summary,
    }


@router.get("/results/me")
def get_my_exam_results(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as db:
        attempts = db.find(
            "exam_attempts",
            {"student_id": stu["id"]},
            sort=[("started_at", -1), ("id", -1)],
        )
        exam_ids = list({a["exam_id"] for a in attempts})
        exams = (
            db.find(
                "exams",
                {"id": {"$in": exam_ids}},
                projection={
                    "id": 1,
                    "title": 1,
                    "exam_mode": 1,
                    "show_solutions_after_submit": 1,
                },
            )
            if exam_ids
            else []
        )
    exam_map = {e["id"]: e for e in exams}
    rows = []
    for attempt in attempts:
        exam = exam_map.get(attempt["exam_id"])
        if not exam:
            continue
        row = dict(attempt)
        row["exam_title"] = exam["title"]
        row["exam_mode"] = exam["exam_mode"]
        row["show_solutions_after_submit"] = exam["show_solutions_after_submit"]
        rows.append(row)
    for r in rows:
        r["summary"] = r.pop("summary_json", {})
    return {"results": rows}


class QuestionPaperCreate(BaseModel):
    title: str = Field(..., min_length=3)
    subject_code: str = ""
    exam_mode: str = "MCQ"
    question_count: int = Field(default=25, ge=0, le=200)
    total_marks: float = Field(default=25.0, gt=0)
    category_ids: list[int] = []
    coding_problem_ids: list[int] = []
    instructions: str = ""


@router.post("/question-papers", status_code=201)
def create_hod_question_paper(
    payload: QuestionPaperCreate,
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    """Faculty or HOD prepares and approves an official Question Paper for scheduling."""
    with db_session() as db:
        selected_qids: list[int] = []
        if payload.exam_mode in ("MCQ", "COMBINED") and payload.question_count > 0:
            if payload.category_ids:
                pool = db.find(
                    "questions",
                    {"category_id": {"$in": payload.category_ids}},
                    projection={"id": 1},
                )
            else:
                pool = db.find("questions", projection={"id": 1})
            pool_ids = [r["id"] for r in pool]
            if len(pool_ids) < payload.question_count:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient questions in bank: requested {payload.question_count}, available {len(pool_ids)}.",
                )
            selected_qids = random.sample(pool_ids, payload.question_count)

        qp_id = db.insert(
            "question_papers",
            {
                "title": payload.title.strip(),
                "subject_code": payload.subject_code.strip(),
                "exam_mode": payload.exam_mode,
                "total_questions": len(selected_qids),
                "total_marks": payload.total_marks,
                "question_ids_json": list(selected_qids),
                "coding_problem_ids_json": list(payload.coding_problem_ids),
                "instructions": payload.instructions.strip(),
                "created_by": user["id"],
                "is_approved": 1,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "CREATE_QUESTION_PAPER", "question_paper", str(qp_id))
    return {"id": qp_id, "title": payload.title, "total_questions": len(selected_qids), "coding_problems": len(payload.coding_problem_ids)}


@router.get("/question-papers")
def list_question_papers(
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        papers = db.find(
            "question_papers",
            projection={
                "id": 1,
                "title": 1,
                "subject_code": 1,
                "exam_mode": 1,
                "total_questions": 1,
                "total_marks": 1,
                "instructions": 1,
                "is_approved": 1,
                "created_at": 1,
                "created_by": 1,
            },
            sort=[("id", -1)],
        )
        creator_ids = list({p["created_by"] for p in papers if p.get("created_by") is not None})
        users = (
            db.find(
                "users",
                {"id": {"$in": creator_ids}},
                projection={"id": 1, "full_name": 1},
            )
            if creator_ids
            else []
        )
    names = {u["id"]: u["full_name"] for u in users}
    rows = []
    for paper in papers:
        rows.append(
            {
                "id": paper["id"],
                "title": paper["title"],
                "subject_code": paper.get("subject_code"),
                "exam_mode": paper["exam_mode"],
                "total_questions": paper["total_questions"],
                "total_marks": paper["total_marks"],
                "instructions": paper.get("instructions"),
                "is_approved": paper["is_approved"],
                "created_at": paper["created_at"],
                "prepared_by": names.get(paper.get("created_by")),
            }
        )
    return {"question_papers": rows}


class ProctorEventCreate(BaseModel):
    event_type: str
    details: str = ""


@router.post("/attempts/{attempt_id}/proctor-event")
def log_proctoring_event(
    attempt_id: int,
    payload: ProctorEventCreate,
    user: dict = Depends(require_roles("STUDENT")),
):
    stu = user.get("student_profile")
    with db_session() as db:
        att = db.find_one("exam_attempts", {"id": attempt_id, "student_id": stu["id"]})
        if not att:
            raise HTTPException(status_code=404, detail="Attempt not found.")
        db.insert(
            "proctoring_events",
            {
                "attempt_id": attempt_id,
                "event_type": payload.event_type,
                "details": payload.details,
                "created_at": utc_now(),
            },
        )
        count = db.count("proctoring_events", {"attempt_id": attempt_id})
    return {"attempt_id": attempt_id, "violation_count": count, "auto_submit_recommended": count >= 5}


@router.post("/questions/bulk-import")
async def bulk_import_questions(
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    """Bulk import MCQs from CSV (category,statement,option_a,option_b,option_c,option_d,correct_option,explanation,difficulty)."""
    import csv, io
    raw = (
        await read_upload_validated(
            file, allowed={"csv"}, label="Question import file"
        )
    ).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    imported = 0
    with db_session() as db:
        cats = {r["name"]: r["id"] for r in db.find("question_categories", projection={"id": 1, "name": 1}, sort=[("id", 1)])}
        default_cat_id = next(iter(cats.values()), None)
        for row in reader:
            stmt = (row.get("statement") or "").strip()
            corr = (row.get("correct_option") or "A").strip().upper()
            if not stmt or corr not in ("A", "B", "C", "D") or not default_cat_id:
                continue
            cat_id = cats.get((row.get("category") or "").strip(), default_cat_id)
            db.insert(
                "questions",
                {
                    "category_id": cat_id,
                    "statement": stmt,
                    "option_a": row.get("option_a", ""),
                    "option_b": row.get("option_b", ""),
                    "option_c": row.get("option_c", ""),
                    "option_d": row.get("option_d", ""),
                    "correct_option": corr,
                    "explanation": row.get("explanation", ""),
                    "difficulty": (row.get("difficulty") or "MEDIUM").upper(),
                    "marks": 1.0,
                    "negative_marks": 0.25,
                    "created_by": user["id"],
                    "created_at": utc_now(),
                },
            )
            imported += 1
        log_audit(db, user["id"], user["role"], "BULK_IMPORT_QUESTIONS", "questions", str(imported))
    return {"imported": imported}


@router.get("/exams/{exam_id}/live-leaderboard")
def get_live_exam_leaderboard(
    exam_id: int,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as db:
        attempts = db.find(
            "exam_attempts",
            {"exam_id": exam_id},
            sort=[("total_score", -1), ("submitted_at", 1), ("id", 1)],
        )
        student_ids = list({a["student_id"] for a in attempts})
        students = (
            db.find(
                "students",
                {"id": {"$in": student_ids}},
                projection={"id": 1, "roll_number": 1, "user_id": 1},
            )
            if student_ids
            else []
        )
        user_ids = list({s["user_id"] for s in students})
        users = (
            db.find(
                "users",
                {"id": {"$in": user_ids}},
                projection={"id": 1, "full_name": 1},
            )
            if user_ids
            else []
        )
    student_map = {s["id"]: s for s in students}
    user_map = {u["id"]: u for u in users}
    rows = []
    for attempt in attempts:
        student = student_map.get(attempt["student_id"])
        if not student:
            continue
        user = user_map.get(student["user_id"])
        if not user:
            continue
        rows.append(
            {
                "roll_number": student["roll_number"],
                "full_name": user["full_name"],
                "mcq_score": attempt["mcq_score"],
                "coding_score": attempt["coding_score"],
                "total_score": attempt["total_score"],
                "max_score": attempt["max_score"],
                "percentage": attempt["percentage"],
                "status": attempt["status"],
                "submitted_at": attempt.get("submitted_at"),
            }
        )
        if len(rows) >= 50:
            break
    return {"exam_id": exam_id, "leaderboard": rows}


from app.examinations.doc_parser import extract_text_from_document, parse_mcq_questions


@router.post("/question-papers/upload-document", status_code=201)
async def upload_and_analyze_question_paper(
    title: str = Form(...),
    subject_code: str = Form(default=""),
    category_name: str = Form(default="Artificial Intelligence"),
    marks_per_question: float = Form(default=1.0),
    file: UploadFile = File(...),
    user: dict = Depends(require_roles("FACULTY", "HOD", "SUPER_ADMIN")),
):
    """Analyze an uploaded PDF, DOCX, or TXT question paper, extract MCQs, store them, and prepare a ready Question Paper."""
    content = await read_upload_validated(
        file, allowed={"pdf", "docx", "text"}, label="Question paper"
    )
    try:
        raw_text = extract_text_from_document(file.filename or "paper.txt", content)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    parsed = parse_mcq_questions(raw_text)
    if not parsed:
        raise HTTPException(
            status_code=400,
            detail="Could not detect structured MCQs in the uploaded document. Ensure numbered questions with A)-D) options and Answer: X are present.",
        )

    with db_session() as db:
        cat = db.find_one("question_categories", {"name": category_name}, projection={"id": 1})
        if not cat:
            cat = db.find_one("question_categories", projection={"id": 1}, sort=[("id", 1)])
        cat_id = cat["id"]

        qids: list[int] = []
        for item in parsed:
            qid = db.insert(
                "questions",
                {
                    "category_id": cat_id,
                    "statement": item["statement"],
                    "option_a": item["option_a"],
                    "option_b": item["option_b"],
                    "option_c": item["option_c"],
                    "option_d": item["option_d"],
                    "correct_option": item["correct_option"],
                    "explanation": item["explanation"],
                    "difficulty": "MEDIUM",
                    "marks": marks_per_question,
                    "negative_marks": 0.0,
                    "created_by": user["id"],
                    "created_at": utc_now(),
                },
            )
            qids.append(qid)

        total_marks = round(len(qids) * marks_per_question, 2)
        qp_id = db.insert(
            "question_papers",
            {
                "title": title.strip(),
                "subject_code": subject_code.strip(),
                "exam_mode": "MCQ",
                "total_questions": len(qids),
                "total_marks": total_marks,
                "question_ids_json": list(qids),
                "coding_problem_ids_json": [],
                "instructions": f"Auto-analyzed from uploaded file: {file.filename}",
                "created_by": user["id"],
                "is_approved": 1,
                "created_at": utc_now(),
            },
        )
        log_audit(db, user["id"], user["role"], "UPLOAD_ANALYZE_QUESTION_PAPER", "question_paper", str(qp_id), {"parsed_questions": len(qids)})

    return {
        "question_paper_id": qp_id,
        "title": title.strip(),
        "parsed_questions_count": len(qids),
        "total_marks": total_marks,
        "status": "READY_TO_SCHEDULE",
    }
