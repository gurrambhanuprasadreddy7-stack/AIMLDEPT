"""Placement Preparation Analytics powered by real database exam & coding submission records."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.core.auth import require_roles
from app.database.db import db_session
from app.services.reports import generate_excel_report, generate_pdf_report

router = APIRouter(prefix="/placements-analytics", tags=["Placement Analytics"])


@router.get("/student/me")
def get_student_placement_dashboard(user: dict = Depends(require_roles("STUDENT"))):
    stu = user.get("student_profile")
    with db_session() as db:
        available_exams = db.find(
            "exams",
            {"is_published": 1},
            projection={
                "id": 1,
                "title": 1,
                "exam_mode": 1,
                "question_count": 1,
                "duration_minutes": 1,
                "total_marks": 1,
                "start_time": 1,
                "end_time": 1,
            },
            sort=[("start_time", 1)],
        )
        attempt_docs = db.find(
            "exam_attempts",
            {"student_id": stu["id"], "status": "EVALUATED"},
            sort=[("submitted_at", -1)],
        )
        exam_ids = [a["exam_id"] for a in attempt_docs]
        exams = (
            db.find(
                "exams",
                {"id": {"$in": exam_ids}},
                projection={"id": 1, "title": 1, "exam_mode": 1},
            )
            if exam_ids
            else []
        )
        exam_map = {e["id"]: e for e in exams}
        attempts = []
        for a in attempt_docs:
            exam = exam_map.get(a["exam_id"])
            if not exam:
                continue
            row = dict(a)
            row["exam_title"] = exam["title"]
            row["exam_mode"] = exam["exam_mode"]
            attempts.append(row)
        coding_subs = db.find(
            "coding_submissions",
            {"student_id": stu["id"], "is_run_only": 0},
            projection={"language": 1, "status": 1, "marks_obtained": 1, "max_marks": 1},
        )

    percentages = [float(a["percentage"]) for a in attempts]
    best_score = max(percentages) if percentages else 0.0
    avg_score = round(sum(percentages) / len(percentages), 2) if percentages else 0.0

    # Aggregate category performance across all evaluated attempts
    cat_totals: dict[str, dict] = {}
    for a in attempts:
        summary = a.get("summary_json") or {}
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
    with db_session() as db:
        attempt_docs = db.find(
            "exam_attempts",
            {"status": "EVALUATED"},
            sort=[("submitted_at", -1)],
        )
        student_ids = list({a["student_id"] for a in attempt_docs})
        exam_ids = list({a["exam_id"] for a in attempt_docs})
        students = (
            db.find(
                "students",
                {"id": {"$in": student_ids}},
                projection={"id": 1, "user_id": 1, "roll_number": 1},
            )
            if student_ids
            else []
        )
        student_map = {st["id"]: st for st in students}
        user_ids = [st["user_id"] for st in students]
        users = (
            db.find(
                "users",
                {"id": {"$in": user_ids}},
                projection={"id": 1, "full_name": 1},
            )
            if user_ids
            else []
        )
        user_map = {u["id"]: u for u in users}
        exams = (
            db.find(
                "exams",
                {"id": {"$in": exam_ids}},
                projection={"id": 1, "title": 1, "exam_mode": 1},
            )
            if exam_ids
            else []
        )
        exam_map = {e["id"]: e for e in exams}

        rows = []
        for a in attempt_docs:
            student = student_map.get(a["student_id"])
            if not student:
                continue
            user_row = user_map.get(student["user_id"])
            if not user_row:
                continue
            exam = exam_map.get(a["exam_id"])
            if not exam:
                continue
            rows.append(
                {
                    "roll_number": student["roll_number"],
                    "full_name": user_row["full_name"],
                    "exam_title": exam["title"],
                    "exam_mode": exam["exam_mode"],
                    "mcq_score": a["mcq_score"],
                    "coding_score": a["coding_score"],
                    "total_score": a["total_score"],
                    "max_score": a["max_score"],
                    "percentage": a["percentage"],
                    "passed": a["passed"],
                    "submitted_at": a["submitted_at"],
                }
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
    with db_session() as db:
        students = db.find(
            "students",
            projection={"id": 1, "user_id": 1, "roll_number": 1, "section_id": 1},
        )
        user_ids = [st["user_id"] for st in students]
        users = (
            db.find(
                "users",
                {"id": {"$in": user_ids}},
                projection={"id": 1, "full_name": 1},
            )
            if user_ids
            else []
        )
        user_map = {u["id"]: u for u in users}
        section_ids = [st["section_id"] for st in students if st.get("section_id") is not None]
        sections = (
            db.find(
                "sections",
                {"id": {"$in": section_ids}},
                projection={"id": 1, "name": 1},
            )
            if section_ids
            else []
        )
        section_map = {s["id"]: s["name"] for s in sections}
        student_ids = [st["id"] for st in students]
        attempts = (
            db.find(
                "exam_attempts",
                {"student_id": {"$in": student_ids}},
                projection={"id": 1, "student_id": 1, "status": 1, "percentage": 1},
            )
            if student_ids
            else []
        )
        submissions = (
            db.find(
                "coding_submissions",
                {"student_id": {"$in": student_ids}, "status": "ACCEPTED", "is_run_only": 0},
                projection={"student_id": 1, "problem_id": 1},
            )
            if student_ids
            else []
        )

    attempts_by_student: dict[int, list] = {}
    for a in attempts:
        attempts_by_student.setdefault(a["student_id"], []).append(a)
    solved_by_student: dict[int, set] = {}
    for cs in submissions:
        solved_by_student.setdefault(cs["student_id"], set()).add(cs["problem_id"])

    rows = []
    for student in students:
        user_row = user_map.get(student["user_id"])
        if not user_row:
            continue
        student_attempts = attempts_by_student.get(student["id"], [])
        evaluated = [a for a in student_attempts if a["status"] == "EVALUATED"]
        percentages = [float(a["percentage"]) for a in evaluated]
        rows.append(
            {
                "roll_number": student["roll_number"],
                "full_name": user_row["full_name"],
                "section_name": section_map.get(student.get("section_id")),
                "exams_taken": len(evaluated),
                "avg_percentage": round(sum(percentages) / len(percentages), 2) if percentages else 0,
                "coding_solved": len(solved_by_student.get(student["id"], set())),
            }
        )
    rows.sort(key=lambda r: (-float(r["avg_percentage"]), -int(r["coding_solved"]), r["roll_number"]))
    return {"leaderboard": rows[:50]}
