"""Placement Preparation Analytics powered by real database exam & coding submission records."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Response

from app.core.auth import require_roles
from app.database.db import db_session, rows_to_dicts
from app.services.reports import generate_excel_report, generate_pdf_report

router = APIRouter(prefix="/placements-analytics", tags=["Placement Analytics"])


@router.get("/student/me")
def get_student_placement_dashboard(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as conn:
        available_exams = rows_to_dicts(
            conn.execute("SELECT id, title, exam_mode, question_count, duration_minutes, total_marks, start_time, end_time FROM exams WHERE is_published = 1 ORDER BY start_time ASC").fetchall()
        )
        attempts = rows_to_dicts(
            conn.execute(
                """
                SELECT ea.*, e.title AS exam_title, e.exam_mode
                FROM exam_attempts ea
                JOIN exams e ON e.id = ea.exam_id
                WHERE ea.student_id = ? AND ea.status = 'EVALUATED'
                ORDER BY ea.submitted_at DESC
                """,
                (stu["id"],),
            ).fetchall()
        )
        coding_subs = rows_to_dicts(
            conn.execute(
                """
                SELECT language, status, marks_obtained, max_marks
                FROM coding_submissions
                WHERE student_id = ? AND is_run_only = 0
                """,
                (stu["id"],),
            ).fetchall()
        )

    percentages = [float(a["percentage"]) for a in attempts]
    best_score = max(percentages) if percentages else 0.0
    avg_score = round(sum(percentages) / len(percentages), 2) if percentages else 0.0

    # Aggregate category performance across all evaluated attempts
    cat_totals: dict[str, dict] = {}
    for a in attempts:
        summary = json.loads(a.get("summary_json") or "{}")
        for cat_name, stats in summary.get("category_breakdown", {}).items():
            if cat_name not in cat_totals:
                cat_totals[cat_name] = {"correct": 0, "total": 0}
            cat_totals[cat_name]["correct"] += int(stats.get("correct", 0))
            cat_totals[cat_name]["total"] += int(stats.get("total", 0))

    category_performance = []
    weak_areas = []
    for cat_name, st in cat_totals.items():
        acc = round((st["correct"] / st["total"]) * 100.0, 2) if st["total"] else 0.0
        category_performance.append({"category": cat_name, "accuracy": acc, "attempted": st["total"]})
        if acc < 60.0:
            weak_areas.append(cat_name)

    lang_perf: dict[str, dict] = {"c": {"submissions": 0, "accepted": 0}, "python": {"submissions": 0, "accepted": 0}, "java": {"submissions": 0, "accepted": 0}}
    for cs in coding_subs:
        lp = lang_perf.setdefault(cs["language"], {"submissions": 0, "accepted": 0})
        lp["submissions"] += 1
        if cs["status"] == "ACCEPTED":
            lp["accepted"] += 1

    return {
        "available_tests": available_exams,
        "completed_tests_count": len(attempts),
        "best_score_percentage": best_score,
        "average_score_percentage": avg_score,
        "category_performance": category_performance,
        "coding_language_performance": lang_perf,
        "weak_areas": weak_areas,
        "recent_attempts": attempts[:10],
    }


@router.get("/department")
def get_department_placement_analytics(
    user: dict = Depends(require_roles("HOD", "PLACEMENT_COORDINATOR", "SUPER_ADMIN")),
):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT st.roll_number, u.full_name, e.title AS exam_title, e.exam_mode,
                       ea.mcq_score, ea.coding_score, ea.total_score, ea.max_score, ea.percentage, ea.passed, ea.submitted_at
                FROM exam_attempts ea
                JOIN students st ON st.id = ea.student_id
                JOIN users u ON u.id = st.user_id
                JOIN exams e ON e.id = ea.exam_id
                WHERE ea.status = 'EVALUATED'
                ORDER BY ea.submitted_at DESC
                """
            ).fetchall()
        )
    pass_count = sum(1 for r in rows if r["passed"])
    avg_pct = round(sum(float(r["percentage"]) for r in rows) / len(rows), 2) if rows else 0.0
    return {
        "total_attempts": len(rows),
        "passed_attempts": pass_count,
        "pass_rate_percentage": round((pass_count / len(rows)) * 100.0, 2) if rows else 0.0,
        "average_percentage": avg_pct,
        "attempts": rows,
    }


@router.get("/department/export")
def export_placement_analytics(
    format: str = "xlsx",
    user: dict = Depends(require_roles("HOD", "PLACEMENT_COORDINATOR", "SUPER_ADMIN")),
):
    data = get_department_placement_analytics(user)
    headers = ["Roll Number", "Student Name", "Examination", "Mode", "MCQ Score", "Coding Score", "Total", "Percentage (%)", "Result"]
    matrix = [
        [r["roll_number"], r["full_name"], r["exam_title"], r["exam_mode"], r["mcq_score"], r["coding_score"], f"{r['total_score']}/{r['max_score']}", r["percentage"], "PASS" if r["passed"] else "FAIL"]
        for r in data["attempts"]
    ]
    if format.lower() == "pdf":
        pdf_bytes = generate_pdf_report(
            "Placement Assessment Analytics Report",
            f"Total Attempts: {data['total_attempts']} | Pass Rate: {data['pass_rate_percentage']}% | Avg: {data['average_percentage']}%",
            headers,
            matrix or [["-", "No attempts recorded", "-", "-", 0, 0, "0/0", 0, "-"]],
        )
        return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="vemu_aiml_placement_report.pdf"'})
    xlsx_bytes = generate_excel_report("Placement Assessment Analytics Report", headers, matrix)
    return Response(content=xlsx_bytes, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="vemu_aiml_placement_report.xlsx"'})


@router.get("/leaderboard")
def get_department_leaderboard(
    user: dict = Depends(require_roles("STUDENT", "FACULTY", "PLACEMENT_COORDINATOR", "HOD", "SUPER_ADMIN")),
):
    with db_session() as conn:
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT st.roll_number, u.full_name, sec.name AS section_name,
                       COUNT(DISTINCT CASE WHEN ea.status = 'EVALUATED' THEN ea.id END) AS exams_taken,
                       COALESCE(ROUND(AVG(CASE WHEN ea.status = 'EVALUATED' THEN ea.percentage END), 2), 0) AS avg_percentage,
                       COUNT(DISTINCT CASE WHEN cs.status = 'ACCEPTED' AND cs.is_run_only = 0 THEN cs.problem_id END) AS coding_solved
                FROM students st
                JOIN users u ON u.id = st.user_id
                LEFT JOIN sections sec ON sec.id = st.section_id
                LEFT JOIN exam_attempts ea ON ea.student_id = st.id
                LEFT JOIN coding_submissions cs ON cs.student_id = st.id
                GROUP BY st.id
                ORDER BY avg_percentage DESC, coding_solved DESC, st.roll_number ASC
                LIMIT 50
                """
            ).fetchall()
        )
    return {"leaderboard": rows}
