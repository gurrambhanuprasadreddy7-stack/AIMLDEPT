"""MCQ and Combined Placement Examination APIs with configurable question counts & backend grading."""
from __future__ import annotations

import json
import random
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.auth import require_roles
from app.core.uploads import read_upload_validated
from app.database.db import db_session, log_audit, row_to_dict, rows_to_dicts, utc_now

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
    with db_session() as conn:
        cats = rows_to_dicts(
            conn.execute(
                """
                SELECT qc.id, qc.name, qc.group_name, COUNT(q.id) AS question_count
                FROM question_categories qc
                LEFT JOIN questions q ON q.category_id = qc.id
                GROUP BY qc.id
                ORDER BY qc.id ASC
                """
            ).fetchall()
        )
    return {"categories": cats}


@router.get("/questions")
def list_questions(
    category_id: Optional[int] = None,
    difficulty: Optional[str] = None,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        sql = """
            SELECT q.*, qc.name AS category_name
            FROM questions q
            JOIN question_categories qc ON qc.id = q.category_id
            WHERE 1=1
        """
        params: list = []
        if category_id is not None:
            sql += " AND q.category_id = ?"
            params.append(category_id)
        if difficulty:
            sql += " AND q.difficulty = ?"
            params.append(difficulty.upper())
        sql += " ORDER BY q.id DESC"
        rows = rows_to_dicts(conn.execute(sql, params).fetchall())
    return {"questions": rows}


@router.post("/questions", status_code=201)
def create_question(
    payload: QuestionCreate,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO questions
              (category_id, statement, option_a, option_b, option_c, option_d, correct_option, explanation, difficulty, marks, negative_marks, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.category_id,
                payload.statement,
                payload.option_a,
                payload.option_b,
                payload.option_c,
                payload.option_d,
                payload.correct_option,
                payload.explanation,
                payload.difficulty,
                payload.marks,
                payload.negative_marks,
                user["id"],
            ),
        )
        qid = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_QUESTION", "question", str(qid))
    return {"id": qid, "message": "MCQ question added to question bank."}


@router.put("/questions/{question_id}")
def update_question(
    question_id: int,
    payload: QuestionCreate,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        cur = conn.execute(
            """
            UPDATE questions
            SET category_id = ?, statement = ?, option_a = ?, option_b = ?, option_c = ?, option_d = ?,
                correct_option = ?, explanation = ?, difficulty = ?, marks = ?, negative_marks = ?
            WHERE id = ?
            """,
            (
                payload.category_id,
                payload.statement,
                payload.option_a,
                payload.option_b,
                payload.option_c,
                payload.option_d,
                payload.correct_option,
                payload.explanation,
                payload.difficulty,
                payload.marks,
                payload.negative_marks,
                question_id,
            ),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Question not found.")
        log_audit(conn, user["id"], user["role"], "UPDATE_QUESTION", "question", str(question_id))
    return {"id": question_id, "updated": True}


@router.delete("/questions/{question_id}")
def delete_question(
    question_id: int,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        used = conn.execute("SELECT COUNT(*) FROM exam_questions WHERE question_id = ?", (question_id,)).fetchone()[0]
        if used:
            raise HTTPException(
                status_code=409,
                detail="This question is attached to an examination. Remove it from the exam before deleting.",
            )
        cur = conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Question not found.")
        log_audit(conn, user["id"], user["role"], "DELETE_QUESTION", "question", str(question_id))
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

    with db_session() as conn:
        selected_qids: list[int] = []
        coding_pids: list[int] = list(payload.coding_problem_ids)
        effective_q_count = payload.question_count

        if payload.question_paper_id is not None:
            qp = row_to_dict(conn.execute("SELECT * FROM question_papers WHERE id = ? AND is_approved = 1", (payload.question_paper_id,)).fetchone())
            if not qp:
                raise HTTPException(status_code=404, detail="Approved HOD Question Paper not found.")
            selected_qids = json.loads(qp["question_ids_json"])
            qp_coding = json.loads(qp["coding_problem_ids_json"])
            if qp_coding:
                coding_pids = qp_coding
            effective_q_count = len(selected_qids)
        elif payload.exam_mode in ("MCQ", "COMBINED") and payload.question_count > 0:
            if payload.category_ids:
                placeholders = ",".join("?" for _ in payload.category_ids)
                pool = conn.execute(
                    f"SELECT id FROM questions WHERE category_id IN ({placeholders})",
                    payload.category_ids,
                ).fetchall()
            else:
                pool = conn.execute("SELECT id FROM questions").fetchall()
            pool_ids = [r["id"] for r in pool]
            if len(pool_ids) < payload.question_count:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient questions in bank to publish exam: requested {payload.question_count}, available {len(pool_ids)}.",
                )
            selected_qids = random.sample(pool_ids, payload.question_count)

        if payload.exam_mode in ("CODING", "COMBINED") and not coding_pids:
            raise HTTPException(status_code=400, detail="At least one coding problem is required for CODING or COMBINED exams.")

        cur = conn.execute(
            """
            INSERT INTO exams
              (title, description, exam_mode, question_count, duration_minutes, total_marks, negative_marking_enabled,
               passing_percentage, start_time, end_time, academic_year_id, semester_id, max_attempts,
               randomize_questions, randomize_options, show_solutions_after_submit, sections_config_json, is_published, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.title,
                payload.description,
                payload.exam_mode,
                effective_q_count,
                payload.duration_minutes,
                payload.total_marks,
                int(payload.negative_marking_enabled),
                payload.passing_percentage,
                payload.start_time,
                payload.end_time,
                payload.academic_year_id,
                payload.semester_id,
                payload.max_attempts,
                int(payload.randomize_questions),
                int(payload.randomize_options),
                int(payload.show_solutions_after_submit),
                json.dumps(payload.sections_config),
                int(payload.publish_immediately),
                user["id"],
            ),
        )
        exam_id = cur.lastrowid

        for idx, qid in enumerate(selected_qids):
            conn.execute(
                "INSERT INTO exam_questions (exam_id, question_id, section_name, order_index) VALUES (?, ?, ?, ?)",
                (exam_id, qid, "SECTION A – MCQ", idx),
            )
        for idx, pid in enumerate(coding_pids):
            conn.execute(
                "INSERT INTO exam_coding_problems (exam_id, problem_id, section_name, order_index) VALUES (?, ?, ?, ?)",
                (exam_id, pid, "SECTION C – CODING", idx),
            )

        for sid in payload.assigned_student_ids:
            conn.execute(
                "INSERT OR IGNORE INTO exam_assignments (exam_id, student_id) VALUES (?, ?)",
                (exam_id, sid),
            )

        log_audit(conn, user["id"], user["role"], "CREATE_EXAM", "exam", str(exam_id), {"mode": payload.exam_mode, "questions": len(selected_qids), "assigned_students": len(payload.assigned_student_ids)})
    return {"id": exam_id, "assigned_questions": len(selected_qids), "assigned_coding_problems": len(coding_pids), "is_published": payload.publish_immediately}


@router.post("/exams/{exam_id}/publish")
def publish_exam(
    exam_id: int,
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        exam = row_to_dict(conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone())
        if not exam:
            raise HTTPException(status_code=404, detail="Exam not found.")
        q_assigned = conn.execute("SELECT COUNT(*) FROM exam_questions WHERE exam_id = ?", (exam_id,)).fetchone()[0]
        if exam["exam_mode"] in ("MCQ", "COMBINED") and q_assigned < exam["question_count"]:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot publish exam: only {q_assigned} of {exam['question_count']} required questions are assigned.",
            )
        conn.execute("UPDATE exams SET is_published = 1 WHERE id = ?", (exam_id,))
        log_audit(conn, user["id"], user["role"], "PUBLISH_EXAM", "exam", str(exam_id))
    return {"id": exam_id, "is_published": True}


@router.get("/exams")
def list_exams(user: dict = Depends(require_roles("STUDENT", "FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN"))):
    with db_session() as conn:
        if user["role"] == "STUDENT":
            stu = user.get("student_profile")
            stu_id = stu["id"] if stu else -1
            exams = rows_to_dicts(
                conn.execute(
                    """
                    SELECT e.* FROM exams e
                    WHERE e.is_published = 1
                      AND (
                        NOT EXISTS (SELECT 1 FROM exam_assignments ea WHERE ea.exam_id = e.id)
                        OR EXISTS (SELECT 1 FROM exam_assignments ea WHERE ea.exam_id = e.id AND ea.student_id = ?)
                      )
                    ORDER BY e.created_at DESC
                    """,
                    (stu_id,),
                ).fetchall()
            )
        else:
            exams = rows_to_dicts(conn.execute("SELECT * FROM exams ORDER BY created_at DESC").fetchall())
    for e in exams:
        e["sections_config"] = json.loads(e.pop("sections_config_json", "[]"))
    return {"exams": exams}


@router.post("/exams/{exam_id}/start")
def start_exam_attempt(exam_id: int, user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    if not stu:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    with db_session() as conn:
        exam = row_to_dict(conn.execute("SELECT * FROM exams WHERE id = ? AND is_published = 1", (exam_id,)).fetchone())
        if not exam:
            raise HTTPException(status_code=404, detail="Published exam not found.")
        total_assigned = conn.execute("SELECT COUNT(*) FROM exam_assignments WHERE exam_id = ?", (exam_id,)).fetchone()[0]
        if total_assigned > 0:
            is_assigned = conn.execute(
                "SELECT 1 FROM exam_assignments WHERE exam_id = ? AND student_id = ?",
                (exam_id, stu["id"]),
            ).fetchone()
            if not is_assigned:
                raise HTTPException(status_code=403, detail="This examination is not assigned to your student login.")

        prior = conn.execute(
            "SELECT COUNT(*) FROM exam_attempts WHERE exam_id = ? AND student_id = ?",
            (exam_id, stu["id"]),
        ).fetchone()[0]
        if prior >= exam["max_attempts"]:
            raise HTTPException(status_code=403, detail="Maximum attempts reached for this examination.")

        cur = conn.execute(
            """
            INSERT INTO exam_attempts (exam_id, student_id, attempt_number, status, started_at, max_score)
            VALUES (?, ?, ?, 'IN_PROGRESS', ?, ?)
            """,
            (exam_id, stu["id"], prior + 1, utc_now(), exam["total_marks"]),
        )
        attempt_id = cur.lastrowid

        # Never expose correct_option or explanation while exam is in progress
        qs = rows_to_dicts(
            conn.execute(
                """
                SELECT q.id, q.statement, q.option_a, q.option_b, q.option_c, q.option_d,
                       q.difficulty, q.marks, eq.section_name, qc.name AS category_name
                FROM exam_questions eq
                JOIN questions q ON q.id = eq.question_id
                JOIN question_categories qc ON qc.id = q.category_id
                WHERE eq.exam_id = ?
                ORDER BY eq.order_index ASC
                """,
                (exam_id,),
            ).fetchall()
        )
        if exam["randomize_questions"]:
            random.shuffle(qs)

        coding_probs = rows_to_dicts(
            conn.execute(
                """
                SELECT cp.id, cp.title, cp.slug, cp.category, cp.difficulty, cp.description,
                       cp.input_format, cp.output_format, cp.constraints, cp.allowed_languages_json,
                       cp.time_limit_seconds, cp.memory_limit_mb, cp.total_marks, cp.starter_code_json
                FROM exam_coding_problems ecp
                JOIN coding_problems cp ON cp.id = ecp.problem_id
                WHERE ecp.exam_id = ?
                ORDER BY ecp.order_index ASC
                """,
                (exam_id,),
            ).fetchall()
        )
        for cp in coding_probs:
            cp["allowed_languages"] = json.loads(cp.pop("allowed_languages_json", '["c","python","java"]'))
            cp["starter_code"] = json.loads(cp.pop("starter_code_json", "{}"))
            cp["sample_test_cases"] = rows_to_dicts(
                conn.execute(
                    "SELECT id, input_data, expected_output, marks FROM coding_test_cases WHERE problem_id = ? AND is_sample = 1 ORDER BY order_index ASC",
                    (cp["id"],),
                ).fetchall()
            )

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
    with db_session() as conn:
        attempt = row_to_dict(
            conn.execute("SELECT * FROM exam_attempts WHERE id = ? AND student_id = ?", (attempt_id, stu["id"])).fetchone()
        )
        if not attempt or attempt["status"] != "IN_PROGRESS":
            raise HTTPException(status_code=400, detail="Active exam attempt not found.")
        conn.execute(
            """
            INSERT INTO student_answers (attempt_id, question_id, selected_option, is_marked_for_review, saved_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(attempt_id, question_id) DO UPDATE SET
              selected_option = excluded.selected_option,
              is_marked_for_review = excluded.is_marked_for_review,
              saved_at = excluded.saved_at
            """,
            (attempt_id, payload.question_id, payload.selected_option, int(payload.is_marked_for_review), utc_now()),
        )
    return {"saved": True, "question_id": payload.question_id}


@router.post("/attempts/{attempt_id}/submit")
def submit_exam_attempt(attempt_id: int, user: dict = Depends(require_roles("STUDENT"))):
    """Backend-only automatic evaluation of MCQ answers + aggregation of coding scores."""
    stu = user.get("student_profile")
    with db_session() as conn:
        attempt = row_to_dict(
            conn.execute("SELECT * FROM exam_attempts WHERE id = ? AND student_id = ?", (attempt_id, stu["id"])).fetchone()
        )
        if not attempt:
            raise HTTPException(status_code=404, detail="Attempt not found.")
        if attempt["status"] == "EVALUATED":
            raise HTTPException(status_code=400, detail="Attempt already evaluated.")

        exam = row_to_dict(conn.execute("SELECT * FROM exams WHERE id = ?", (attempt["exam_id"],)).fetchone())
        exam_qs = rows_to_dicts(
            conn.execute(
                """
                SELECT q.id, q.correct_option, q.marks, q.negative_marks, q.explanation, qc.name AS category_name
                FROM exam_questions eq
                JOIN questions q ON q.id = eq.question_id
                JOIN question_categories qc ON qc.id = q.category_id
                WHERE eq.exam_id = ?
                """,
                (exam["id"],),
            ).fetchall()
        )
        ans_rows = conn.execute(
            "SELECT question_id, selected_option FROM student_answers WHERE attempt_id = ?", (attempt_id,)
        ).fetchall()
        ans_map = {r["question_id"]: r["selected_option"] for r in ans_rows}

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
                conn.execute(
                    "UPDATE student_answers SET is_correct = 1, marks_awarded = ? WHERE attempt_id = ? AND question_id = ?",
                    (q["marks"], attempt_id, q["id"]),
                )
            else:
                incorrect += 1
                neg = q["negative_marks"] if exam["negative_marking_enabled"] else 0.0
                negative_deducted += neg
                mcq_score -= neg
                category_breakdown[cat]["marks"] -= neg
                conn.execute(
                    "UPDATE student_answers SET is_correct = 0, marks_awarded = ? WHERE attempt_id = ? AND question_id = ?",
                    (-neg, attempt_id, q["id"]),
                )

        # Best coding submission per problem in this attempt
        coding_rows = conn.execute(
            """
            SELECT problem_id, MAX(marks_obtained) AS best_marks
            FROM coding_submissions
            WHERE attempt_id = ? AND is_run_only = 0
            GROUP BY problem_id
            """,
            (attempt_id,),
        ).fetchall()
        coding_score = sum(float(r["best_marks"] or 0.0) for r in coding_rows)
        coding_max_row = conn.execute(
            """
            SELECT COALESCE(SUM(cp.total_marks), 0)
            FROM exam_coding_problems ecp
            JOIN coding_problems cp ON cp.id = ecp.problem_id
            WHERE ecp.exam_id = ?
            """,
            (exam["id"],),
        ).fetchone()[0]
        max_score = round(mcq_max + float(coding_max_row or 0.0), 2) or float(exam["total_marks"])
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
        conn.execute(
            """
            UPDATE exam_attempts
            SET status = 'EVALUATED', submitted_at = ?, mcq_score = ?, coding_score = ?,
                total_score = ?, max_score = ?, percentage = ?, passed = ?, summary_json = ?
            WHERE id = ?
            """,
            (utc_now(), round(mcq_score, 2), round(coding_score, 2), total_score, max_score, percentage, passed, json.dumps(summary), attempt_id),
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
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT ea.*, e.title AS exam_title, e.exam_mode, e.show_solutions_after_submit
                FROM exam_attempts ea
                JOIN exams e ON e.id = ea.exam_id
                WHERE ea.student_id = ?
                ORDER BY ea.started_at DESC
                """,
                (stu["id"],),
            ).fetchall()
        )
    for r in rows:
        r["summary"] = json.loads(r.pop("summary_json", "{}"))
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
    with db_session() as conn:
        selected_qids: list[int] = []
        if payload.exam_mode in ("MCQ", "COMBINED") and payload.question_count > 0:
            if payload.category_ids:
                placeholders = ",".join("?" for _ in payload.category_ids)
                pool = conn.execute(
                    f"SELECT id FROM questions WHERE category_id IN ({placeholders})",
                    payload.category_ids,
                ).fetchall()
            else:
                pool = conn.execute("SELECT id FROM questions").fetchall()
            pool_ids = [r["id"] for r in pool]
            if len(pool_ids) < payload.question_count:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient questions in bank: requested {payload.question_count}, available {len(pool_ids)}.",
                )
            selected_qids = random.sample(pool_ids, payload.question_count)

        cur = conn.execute(
            """
            INSERT INTO question_papers
              (title, subject_code, exam_mode, total_questions, total_marks, question_ids_json, coding_problem_ids_json, instructions, created_by, is_approved)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                payload.title.strip(),
                payload.subject_code.strip(),
                payload.exam_mode,
                len(selected_qids),
                payload.total_marks,
                json.dumps(selected_qids),
                json.dumps(payload.coding_problem_ids),
                payload.instructions.strip(),
                user["id"],
            ),
        )
        qp_id = cur.lastrowid
        log_audit(conn, user["id"], user["role"], "CREATE_QUESTION_PAPER", "question_paper", str(qp_id))
    return {"id": qp_id, "title": payload.title, "total_questions": len(selected_qids), "coding_problems": len(payload.coding_problem_ids)}


@router.get("/question-papers")
def list_question_papers(
    user: dict = Depends(require_roles("FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT qp.id, qp.title, qp.subject_code, qp.exam_mode, qp.total_questions, qp.total_marks,
                       qp.instructions, qp.is_approved, qp.created_at, u.full_name AS prepared_by
                FROM question_papers qp
                LEFT JOIN users u ON u.id = qp.created_by
                ORDER BY qp.id DESC
                """
            ).fetchall()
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
    with db_session() as conn:
        att = row_to_dict(
            conn.execute("SELECT * FROM exam_attempts WHERE id = ? AND student_id = ?", (attempt_id, stu["id"])).fetchone()
        )
        if not att:
            raise HTTPException(status_code=404, detail="Attempt not found.")
        conn.execute(
            "INSERT INTO proctoring_events (attempt_id, event_type, details) VALUES (?, ?, ?)",
            (attempt_id, payload.event_type, payload.details),
        )
        count = conn.execute("SELECT COUNT(*) FROM proctoring_events WHERE attempt_id = ?", (attempt_id,)).fetchone()[0]
    return {"attempt_id": attempt_id, "violation_count": count, "auto_submit_recommended": count >= 5}


from fastapi import File, UploadFile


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
    with db_session() as conn:
        cats = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM question_categories").fetchall()}
        default_cat_id = next(iter(cats.values()), None)
        for row in reader:
            stmt = (row.get("statement") or "").strip()
            corr = (row.get("correct_option") or "A").strip().upper()
            if not stmt or corr not in ("A", "B", "C", "D") or not default_cat_id:
                continue
            cat_id = cats.get((row.get("category") or "").strip(), default_cat_id)
            conn.execute(
                """
                INSERT INTO questions (category_id, statement, option_a, option_b, option_c, option_d, correct_option, explanation, difficulty, marks, negative_marks, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, 0.25, ?)
                """,
                (
                    cat_id,
                    stmt,
                    row.get("option_a", ""),
                    row.get("option_b", ""),
                    row.get("option_c", ""),
                    row.get("option_d", ""),
                    corr,
                    row.get("explanation", ""),
                    (row.get("difficulty") or "MEDIUM").upper(),
                    user["id"],
                ),
            )
            imported += 1
        log_audit(conn, user["id"], user["role"], "BULK_IMPORT_QUESTIONS", "questions", str(imported))
    return {"imported": imported}


@router.get("/exams/{exam_id}/live-leaderboard")
def get_live_exam_leaderboard(
    exam_id: int,
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT st.roll_number, u.full_name, ea.mcq_score, ea.coding_score,
                       ea.total_score, ea.max_score, ea.percentage, ea.status, ea.submitted_at
                FROM exam_attempts ea
                JOIN students st ON st.id = ea.student_id
                JOIN users u ON u.id = st.user_id
                WHERE ea.exam_id = ?
                ORDER BY ea.total_score DESC, ea.submitted_at ASC
                LIMIT 50
                """,
                (exam_id,),
            ).fetchall()
        )
    return {"exam_id": exam_id, "leaderboard": rows}


from fastapi import Form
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

    with db_session() as conn:
        cat = conn.execute("SELECT id FROM question_categories WHERE name = ?", (category_name,)).fetchone()
        if not cat:
            cat = conn.execute("SELECT id FROM question_categories ORDER BY id ASC LIMIT 1").fetchone()
        cat_id = cat["id"]

        qids: list[int] = []
        for item in parsed:
            cur = conn.execute(
                """
                INSERT INTO questions
                  (category_id, statement, option_a, option_b, option_c, option_d, correct_option, explanation, difficulty, marks, negative_marks, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'MEDIUM', ?, 0.0, ?)
                """,
                (
                    cat_id,
                    item["statement"],
                    item["option_a"],
                    item["option_b"],
                    item["option_c"],
                    item["option_d"],
                    item["correct_option"],
                    item["explanation"],
                    marks_per_question,
                    user["id"],
                ),
            )
            qids.append(cur.lastrowid)

        total_marks = round(len(qids) * marks_per_question, 2)
        qp_cur = conn.execute(
            """
            INSERT INTO question_papers
              (title, subject_code, exam_mode, total_questions, total_marks, question_ids_json, coding_problem_ids_json, instructions, created_by, is_approved)
            VALUES (?, ?, 'MCQ', ?, ?, ?, '[]', ?, ?, 1)
            """,
            (
                title.strip(),
                subject_code.strip(),
                len(qids),
                total_marks,
                json.dumps(qids),
                f"Auto-analyzed from uploaded file: {file.filename}",
                user["id"],
            ),
        )
        qp_id = qp_cur.lastrowid
        log_audit(conn, user["id"], user["role"], "UPLOAD_ANALYZE_QUESTION_PAPER", "question_paper", str(qp_id), {"parsed_questions": len(qids)})

    return {
        "question_paper_id": qp_id,
        "title": title.strip(),
        "parsed_questions_count": len(qids),
        "total_marks": total_marks,
        "status": "READY_TO_SCHEDULE",
    }
