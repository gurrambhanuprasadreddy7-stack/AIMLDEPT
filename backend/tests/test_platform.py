"""End-to-end functional, RBAC, attendance, MCQ, coding execution, and export tests."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Isolate test database before importing app modules. The test suite runs
# against an in-process mongomock database so no MongoDB server is required.
_TMP_DIR = tempfile.TemporaryDirectory(prefix="vemu_test_")
os.environ["ENVIRONMENT"] = "test"
os.environ["USE_MONGOMOCK"] = "1"
os.environ["MONGODB_DB"] = f"vemu_test_{os.getpid()}"
os.environ["UPLOAD_DIR"] = str(Path(_TMP_DIR.name) / "uploads")
os.environ["BACKUP_DIR"] = str(Path(_TMP_DIR.name) / "backups")
os.environ["ADMIN_SETUP_TOKEN"] = "TEST-SETUP-TOKEN-999"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.database.init_db import initialize_database
from app.main import app

initialize_database(test_accounts=True, test_content=True)
client = TestClient(app)


def _login(email: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_public_website_routes_and_contact():
    for ep in [
        "/health",
        "/api/v1/public/overview",
        "/api/v1/public/academics",
        "/api/v1/public/faculty",
        "/api/v1/public/laboratories",
        "/api/v1/public/research",
        "/api/v1/public/projects",
        "/api/v1/public/placements",
        "/api/v1/public/events",
        "/api/v1/public/gallery",
        "/api/v1/public/search?q=Machine",
    ]:
        resp = client.get(ep)
        assert resp.status_code == 200, f"Failed {ep}: {resp.text}"

    # Verify 6 laboratories exist
    labs = client.get("/api/v1/public/laboratories").json()["laboratories"]
    assert len(labs) == 6

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["checks"] == {"database": "ok", "uploads": "ok"}
    assert health.headers.get("X-Request-ID")
    assert "default-src 'none'" in health.headers.get("Content-Security-Policy", "")

    # The interactive development docs need a docs-only policy that permits
    # Swagger UI's CDN bundle; every other response keeps the locked-down one.
    docs = client.get("/api/docs")
    assert docs.status_code == 200
    docs_csp = docs.headers.get("Content-Security-Policy", "")
    assert "https://cdn.jsdelivr.net" in docs_csp
    assert "'unsafe-inline'" in docs_csp
    assert "cdn.jsdelivr.net" in docs.text

    # Submit contact enquiry
    enq = client.post(
        "/api/v1/public/contact",
        json={
            "name": "Prospective Student",
            "email": "visitor@example.com",
            "phone": "9999999999",
            "subject": "B.Tech AI&ML Admissions",
            "message": "Requesting information about the AI&ML curriculum and labs.",
        },
    )
    assert enq.status_code == 201


def test_rbac_and_no_public_admin_signup():
    # Duplicate admin bootstrap must fail with 409
    r = client.post(
        "/api/v1/auth/setup-admin",
        json={
            "setup_token": "TEST-SETUP-TOKEN-999",
            "email": "rogue@example.com",
            "full_name": "Rogue Admin",
            "password": "StrongPassword!123",
        },
    )
    assert r.status_code == 409

    # Student must be blocked from Admin, HOD exports, and Faculty attendance marking
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")
    assert client.get("/api/v1/admin/dashboard", headers=stu_hdrs).status_code == 403
    assert client.get("/api/v1/attendance/reports/export?format=xlsx", headers=stu_hdrs).status_code == 403
    assert client.get("/api/v1/examinations/questions", headers=stu_hdrs).status_code == 403


def test_initial_setup_also_creates_hod_and_faculty_accounts():
    import uuid

    from starlette.requests import Request

    from app.api.auth_routes import (
        InitialAdminSetupRequest,
        SetupStaffAccount,
        setup_first_admin,
    )
    from app.core.config import settings
    from app.database.db import db_session, get_database
    from app.database.init_db import initialize_database

    temp_db = f"vemu_setup_test_{uuid.uuid4().hex}"
    initialize_database(temp_db)
    original_db = settings.MONGODB_DB
    settings.MONGODB_DB = temp_db
    try:
        payload = InitialAdminSetupRequest(
            setup_token="TEST-SETUP-TOKEN-999",
            email="setup-admin@example.com",
            full_name="Setup Admin",
            password="StrongAdminPass1!",
            hod=SetupStaffAccount(
                email="setup-hod@example.com",
                full_name="Setup HOD",
                password="StrongHodPass1!",
            ),
            faculty=SetupStaffAccount(
                email="setup-fac@example.com",
                full_name="Setup Faculty",
                password="StrongFacPass1!",
            ),
        )
        request = Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/auth/setup-admin",
                "headers": [],
                "client": ("127.0.0.1", 12345),
                "server": ("testserver", 80),
                "scheme": "http",
                "query_string": b"",
                "root_path": "",
            }
        )
        result = setup_first_admin(payload, request)
        assert set(result["accounts"]) == {"super_admin", "hod", "faculty"}

        with db_session() as db:
            users = {u["role"]: u for u in db.find("users", sort=[("id", 1)])}
            assert set(users) == {"SUPER_ADMIN", "HOD", "FACULTY"}
            hod_profile = db.find_one("faculty", {"user_id": users["HOD"]["id"]})
            faculty_profile = db.find_one("faculty", {"user_id": users["FACULTY"]["id"]})
            assert hod_profile and faculty_profile
            assert hod_profile["employee_code"] == "VEMU-AIML-HOD"
            assert faculty_profile["employee_code"] == "VEMU-AIML-FAC1"

        for email, password, role in [
            ("setup-admin@example.com", "StrongAdminPass1!", "SUPER_ADMIN"),
            ("setup-hod@example.com", "StrongHodPass1!", "HOD"),
            ("setup-fac@example.com", "StrongFacPass1!", "FACULTY"),
        ]:
            login = client.post(
                "/api/v1/auth/login", json={"email": email, "password": password}
            )
            assert login.status_code == 200, login.text
            assert login.json()["user"]["role"] == role
    finally:
        settings.MONGODB_DB = original_db
        get_database(temp_db).client.drop_database(temp_db)


def test_attendance_marking_duplicate_prevention_and_exports():
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")
    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")

    meta = client.get("/api/v1/attendance/meta", headers=fac_hdrs).json()
    ay_id = meta["academic_years"][0]["id"]
    sem_id = [s["id"] for s in meta["semesters"] if s["semester_number"] == 5][0]
    sec_id = meta["sections"][0]["id"]
    sub_id = meta["subjects"][0]["id"]

    students = client.get(f"/api/v1/attendance/section-students?section_id={sec_id}", headers=fac_hdrs).json()["students"]
    assert len(students) >= 1
    stu_id = students[0]["id"]

    # Mark 2 sessions: 1 PRESENT, 1 ABSENT -> 50% (CRITICAL < 65%)
    p1 = {
        "academic_year_id": ay_id,
        "semester_id": sem_id,
        "section_id": sec_id,
        "subject_id": sub_id,
        "session_date": "2026-12-01",
        "period_number": 1,
        "topic_covered": "Linear Regression",
        "records": [{"student_id": stu_id, "status": "PRESENT", "remarks": ""}],
    }
    assert client.post("/api/v1/attendance/sessions", json=p1, headers=fac_hdrs).status_code == 201
    # Duplicate session must be blocked (409)
    assert client.post("/api/v1/attendance/sessions", json=p1, headers=fac_hdrs).status_code == 409

    p2 = {**p1, "period_number": 2, "records": [{"student_id": stu_id, "status": "ABSENT", "remarks": ""}]}
    assert client.post("/api/v1/attendance/sessions", json=p2, headers=fac_hdrs).status_code == 201

    # Before release: Student MUST see 0 classes (only Faculty & HOD see unreleased attendance)
    unreleased_att = client.get("/api/v1/attendance/student/me", headers=stu_hdrs).json()
    assert unreleased_att["summary"]["classes_conducted"] == 0

    # Faculty/HOD releases attendance to student logins
    rel = client.post("/api/v1/attendance/release", json={"section_id": sec_id, "subject_id": sub_id, "is_released": True}, headers=fac_hdrs)
    assert rel.status_code == 200 and rel.json()["updated_sessions"] == 2

    # After release: Verify Student Attendance Calculation & Alert Status
    my_att = client.get("/api/v1/attendance/student/me", headers=stu_hdrs).json()
    assert my_att["summary"]["classes_conducted"] == 2
    assert my_att["summary"]["classes_attended"] == 1
    assert my_att["summary"]["attendance_percentage"] == 50.0
    assert my_att["summary"]["alert_status"] == "CRITICAL"

    # Verify HOD Excel & PDF Exports
    xlsx = client.get("/api/v1/attendance/reports/export?format=xlsx", headers=hod_hdrs)
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    pdf = client.get("/api/v1/attendance/reports/export?format=pdf", headers=hod_hdrs)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_mcq_validation_and_backend_evaluation():
    admin_hdrs = _login("superadmin@vemu.test", "TestAdmin!2026")
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")

    # Insufficient questions check: 100 requested when only 30 exist -> 400
    bad_exam = client.post(
        "/api/v1/examinations/exams",
        json={
            "title": "Too Large Exam",
            "exam_mode": "MCQ",
            "question_count": 100,
            "duration_minutes": 90,
            "total_marks": 100,
            "start_time": "2026-12-01T00:00:00Z",
            "end_time": "2026-12-31T23:59:59Z",
            "publish_immediately": True,
        },
        headers=admin_hdrs,
    )
    assert bad_exam.status_code == 400

    # Valid 25-question MCQ exam
    good_exam = client.post(
        "/api/v1/examinations/exams",
        json={
            "title": "VEMU AI&ML Placement MCQ Test",
            "exam_mode": "MCQ",
            "question_count": 25,
            "duration_minutes": 30,
            "total_marks": 25,
            "negative_marking_enabled": True,
            "passing_percentage": 40,
            "start_time": "2026-12-01T00:00:00Z",
            "end_time": "2026-12-31T23:59:59Z",
            "publish_immediately": True,
        },
        headers=admin_hdrs,
    )
    assert good_exam.status_code == 201
    exam_id = good_exam.json()["id"]

    # Student starts attempt: answer keys must NOT be present
    started = client.post(f"/api/v1/examinations/exams/{exam_id}/start", headers=stu_hdrs)
    assert started.status_code == 200
    attempt_data = started.json()
    assert len(attempt_data["questions"]) == 25
    assert "correct_option" not in attempt_data["questions"][0]

    # Save an answer and submit
    qid = attempt_data["questions"][0]["id"]
    save_r = client.post(
        f"/api/v1/examinations/attempts/{attempt_data['attempt_id']}/answer",
        json={"question_id": qid, "selected_option": "A", "is_marked_for_review": False},
        headers=stu_hdrs,
    )
    assert save_r.status_code == 200

    sub_r = client.post(f"/api/v1/examinations/attempts/{attempt_data['attempt_id']}/submit", headers=stu_hdrs)
    assert sub_r.status_code == 200
    assert "percentage" in sub_r.json()


def test_isolated_code_execution_python_java_security_and_hidden_cases():
    import shutil

    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")

    # Student must NOT see hidden test cases
    probs = client.get("/api/v1/coding/problems", headers=stu_hdrs).json()["problems"]
    sum_prob = [p for p in probs if p["slug"] == "sum-of-array-elements"][0]
    assert "test_cases" not in sum_prob
    assert len(sum_prob["sample_test_cases"]) == 2

    # 1. Python ACCEPTED (all 5 test cases, 20/20 marks)
    py_ok = client.post(
        "/api/v1/coding/submit",
        json={
            "problem_id": sum_prob["id"],
            "language": "python",
            "source_code": "import sys\nd = list(map(int, sys.stdin.read().split()))\nprint(sum(d[1:1+d[0]]))\n",
            "run_sample_only": False,
        },
        headers=stu_hdrs,
    ).json()
    assert py_ok["status"] == "ACCEPTED", py_ok
    assert py_ok["passed_cases"] == 5
    assert py_ok["marks_obtained"] == 20.0
    # Verify hidden test case outputs are masked
    hidden_res = [r for r in py_ok["test_results"] if not r["is_sample"]]
    assert all(r["expected_output"] is None and r["actual_output"] is None for r in hidden_res)

    # 2. Java ACCEPTED when a JDK is installed
    if shutil.which("javac") and shutil.which("java"):
        java_code = """
        import java.util.*;
        public class Main {
            public static void main(String[] args) {
                Scanner sc = new Scanner(System.in);
                int n = sc.nextInt();
                long sum = 0;
                for (int i = 0; i < n; i++) sum += sc.nextLong();
                System.out.println(sum);
            }
        }
        """
        java_ok = client.post(
            "/api/v1/coding/submit",
            json={"problem_id": sum_prob["id"], "language": "java", "source_code": java_code, "run_sample_only": False},
            headers=stu_hdrs,
        ).json()
        assert java_ok["status"] == "ACCEPTED", java_ok
        assert java_ok["passed_cases"] == 5

    # 3. C: full execution when GCC is installed, otherwise a clear error
    if shutil.which("gcc"):
        c_code = r"""
        #include <stdio.h>
        int main() {
            int n; if (scanf("%d", &n) != 1) return 0;
            long long s = 0, x;
            for (int i = 0; i < n; i++) { scanf("%lld", &x); s += x; }
            printf("%lld\n", s);
            return 0;
        }
        """
        c_ok = client.post(
            "/api/v1/coding/submit",
            json={"problem_id": sum_prob["id"], "language": "c", "source_code": c_code, "run_sample_only": False},
            headers=stu_hdrs,
        ).json()
        assert c_ok["status"] == "ACCEPTED", c_ok
        assert c_ok["passed_cases"] == 5

        c_ce = client.post(
            "/api/v1/coding/submit",
            json={"problem_id": sum_prob["id"], "language": "c", "source_code": "int main( { syntax error }", "run_sample_only": True},
            headers=stu_hdrs,
        ).json()
        assert c_ce["status"] == "COMPILATION_ERROR"
    else:
        c_missing = client.post(
            "/api/v1/coding/submit",
            json={"problem_id": sum_prob["id"], "language": "c", "source_code": "int main(void){return 0;}", "run_sample_only": True},
            headers=stu_hdrs,
        ).json()
        assert c_missing["status"] == "INTERNAL_EVALUATION_ERROR"
        assert "GCC" in c_missing["compiler_output"]

    # 4. Python Time Limit Exceeded (infinite loop safely terminated)
    py_tle = client.post(
        "/api/v1/coding/submit",
        json={"problem_id": sum_prob["id"], "language": "python", "source_code": "while True:\n    pass\n", "run_sample_only": True},
        headers=stu_hdrs,
    ).json()
    assert py_tle["status"] == "TIME_LIMIT_EXCEEDED"


def test_pdf_upload_and_download():
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")
    fake_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    up = client.post(
        "/api/v1/admin/documents/upload",
        data={"title": "AIML501 Syllabus", "category": "Syllabus", "semester_number": "5", "subject_code": "AIML501"},
        files={"file": ("aiml501_syllabus.pdf", fake_pdf, "application/pdf")},
        headers=fac_hdrs,
    )
    assert up.status_code == 201, up.text
    dl_url = up.json()["download_url"]
    dl = client.get(dl_url)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF")




def test_combined_exam_and_admin_cms_crud():
    admin_hdrs = _login("superadmin@vemu.test", "TestAdmin!2026")
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")

    # Admin updates department tagline setting
    upd = client.put(
        "/api/v1/admin/settings/tagline",
        json={"value": "Empowering Future Innovators Through Artificial Intelligence and Machine Learning."},
        headers=admin_hdrs,
    )
    assert upd.status_code == 200

    # Admin creates a Combined Exam (MCQ + Coding)
    probs = client.get("/api/v1/coding/problems", headers=admin_hdrs).json()["problems"]
    prob_id = probs[0]["id"]
    comb = client.post(
        "/api/v1/examinations/exams",
        json={
            "title": "VEMU AI&ML Combined Placement Test",
            "exam_mode": "COMBINED",
            "question_count": 5,
            "duration_minutes": 60,
            "total_marks": 25,
            "passing_percentage": 40,
            "start_time": "2026-12-01T00:00:00Z",
            "end_time": "2026-12-31T23:59:59Z",
            "coding_problem_ids": [prob_id],
            "publish_immediately": True,
        },
        headers=admin_hdrs,
    )
    assert comb.status_code == 201, comb.text
    exam_id = comb.json()["id"]

    # Student starts combined exam, answers 1 MCQ, submits coding solution linked to attempt_id, then submits exam
    started = client.post(f"/api/v1/examinations/exams/{exam_id}/start", headers=stu_hdrs).json()
    attempt_id = started["attempt_id"]
    assert len(started["questions"]) == 5
    assert len(started["coding_problems"]) == 1

    code_res = client.post(
        "/api/v1/coding/submit",
        json={
            "problem_id": prob_id,
            "attempt_id": attempt_id,
            "language": "python",
            "source_code": "import sys\nd = list(map(int, sys.stdin.read().split()))\nprint(sum(d[1:1+d[0]]))\n",
            "run_sample_only": False,
        },
        headers=stu_hdrs,
    ).json()
    assert code_res["status"] == "ACCEPTED"

    final_res = client.post(f"/api/v1/examinations/attempts/{attempt_id}/submit", headers=stu_hdrs).json()
    assert final_res["coding_score"] == 20.0
    assert final_res["total_score"] >= 20.0




def test_gallery_photos_and_videos_crud():
    from app.core.config import settings

    admin_hdrs = _login("superadmin@vemu.test", "TestAdmin!2026")

    # Only /uploads/images is public. Portal-only documents stored under
    # /uploads/documents must not be reachable by direct URL.
    image_path = settings.UPLOAD_DIR / "images" / "sample.jpg"
    image_path.write_bytes(b"fake-image-bytes")
    private_path = settings.UPLOAD_DIR / "documents" / "portal-only.pdf"
    private_path.write_bytes(b"%PDF-1.4 private")
    assert client.get("/uploads/images/sample.jpg").status_code == 200
    assert client.get("/uploads/documents/portal-only.pdf").status_code == 404

    img = client.post(
        "/api/v1/admin/gallery",
        json={"title": "AI Lab Showcase", "category": "Laboratories", "media_type": "IMAGE", "media_url": "/uploads/images/sample.jpg", "caption": "Lab setup"},
        headers=admin_hdrs,
    )
    assert img.status_code == 201
    vid = client.post(
        "/api/v1/admin/gallery",
        json={"title": "Hackathon Highlights", "category": "Hackathons", "media_type": "VIDEO", "media_url": "/uploads/images/sample.mp4", "caption": "Event clip"},
        headers=admin_hdrs,
    )
    assert vid.status_code == 201

    photos = client.get("/api/v1/public/gallery?media_type=IMAGE").json()["items"]
    videos = client.get("/api/v1/public/gallery?media_type=VIDEO").json()["items"]
    assert len(photos) >= 1 and all(x["media_type"] == "IMAGE" for x in photos)
    assert len(videos) >= 1 and all(x["media_type"] == "VIDEO" for x in videos)

    # Deleting the item also removes the uploaded file from disk.
    deleted = client.delete(
        f"/api/v1/admin/gallery/{img.json()['id']}", headers=admin_hdrs
    )
    assert deleted.status_code == 200
    assert not image_path.exists()




def test_student_domain_college_overview():
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")
    resp = client.get("/api/v1/student/overview", headers=stu_hdrs)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["student"]["roll_number"] == "24AIML001"
    assert data["student"]["academic_year_label"] == "2026-2027"
    assert data["student"]["semester_label"] == "Semester 5"
    assert data["student"]["section_name"] == "Section A"
    assert len(data["enrolled_subjects"]) == 3




def test_admin_student_login_hod_paper_and_faculty_schedule():
    admin_hdrs = _login("superadmin@vemu.test", "TestAdmin!2026")
    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")

    # 1. Admin issues a new student login
    created = client.post(
        "/api/v1/admin/students",
        json={
            "email": "24aiml002@vemu.org",
            "full_name": "Kiran Kumar",
            "password": "InitialPass!2026",
            "roll_number": "24AIML002",
            "batch_year": "2024-2028",
        },
        headers=admin_hdrs,
    )
    assert created.status_code == 201, created.text
    stu_id = created.json()["student_id"]

    # Admin resets student login password
    rst = client.post(
        f"/api/v1/admin/students/{stu_id}/reset-password",
        json={"new_password": "ResetPass!2026"},
        headers=admin_hdrs,
    )
    assert rst.status_code == 200

    # Student logs in with Admin-issued/reset credentials
    new_stu_hdrs = _login("24aiml002@vemu.org", "ResetPass!2026")

    # 2. Both Faculty and HOD can prepare Question Papers
    fac_qp = client.post(
        "/api/v1/examinations/question-papers",
        json={"title": "Faculty Prepared AIML501 Paper", "subject_code": "AIML501", "exam_mode": "MCQ", "question_count": 25, "total_marks": 25},
        headers=fac_hdrs,
    )
    assert fac_qp.status_code == 201

    qp = client.post(
        "/api/v1/examinations/question-papers",
        json={"title": "HOD Official AIML501 Paper", "subject_code": "AIML501", "exam_mode": "MCQ", "question_count": 25, "total_marks": 25},
        headers=hod_hdrs,
    )
    assert qp.status_code == 201, qp.text
    qp_id = qp.json()["id"]

    # 3. Faculty schedules exam from HOD Question Paper
    sched = client.post(
        "/api/v1/examinations/exams",
        json={
            "title": "AIML501 Scheduled Exam",
            "exam_mode": "MCQ",
            "question_count": 25,
            "duration_minutes": 30,
            "total_marks": 25,
            "question_paper_id": qp_id,
            "start_time": "2026-12-01T00:00:00Z",
            "end_time": "2026-12-31T23:59:59Z",
            "publish_immediately": True,
        },
        headers=fac_hdrs,
    )
    assert sched.status_code == 201, sched.text
    exam_id = sched.json()["id"]

    # 4. Student writes and submits the exam in the Student Domain
    started = client.post(f"/api/v1/examinations/exams/{exam_id}/start", headers=new_stu_hdrs)
    assert started.status_code == 200
    attempt_id = started.json()["attempt_id"]
    submitted = client.post(f"/api/v1/examinations/attempts/{attempt_id}/submit", headers=new_stu_hdrs)
    assert submitted.status_code == 200




def test_proctoring_bulk_import_od_copo_resume_and_leaderboard():
    admin_hdrs = _login("superadmin@vemu.test", "TestAdmin!2026")
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")
    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")

    # 1. Bulk Student CSV Import
    csv_stu = b"name,roll_number,email,department,section,batch_year\nBulk Student,24AIML010,bulk10@vemu.org,AI&ML,A,2024-2028\n"
    b1 = client.post("/api/v1/admin/students/bulk-import", files={"file": ("students.csv", csv_stu, "text/csv")}, headers=admin_hdrs)
    assert b1.status_code == 200 and b1.json()["created"] == 1

    # 2. Bulk MCQ CSV Import
    csv_q = b"category,statement,option_a,option_b,option_c,option_d,correct_option,explanation,difficulty\nMachine Learning,What is overfitting?,High variance,High bias,Zero loss,Underfitting,A,Fits noise,EASY\n"
    b2 = client.post("/api/v1/examinations/questions/bulk-import", files={"file": ("mcqs.csv", csv_q, "text/csv")}, headers=fac_hdrs)
    assert b2.status_code == 200 and b2.json()["imported"] == 1

    # 3. Leave / On-Duty Workflow (auto-updates ABSENT to ON_DUTY)
    od = client.post(
        "/api/v1/attendance/leave-od",
        json={"request_type": "ON_DUTY", "from_date": "2026-12-01", "to_date": "2026-12-01", "reason": "Smart India Hackathon"},
        headers=stu_hdrs,
    )
    assert od.status_code == 201
    od_id = od.json()["id"]
    rev = client.post(f"/api/v1/attendance/leave-od/{od_id}/review", json={"decision": "APPROVED"}, headers=hod_hdrs)
    assert rev.status_code == 200 and rev.json()["attendance_records_updated_to_od"] >= 1

    # 4. Low-Attendance Alert Dispatch
    al = client.post("/api/v1/attendance/alerts/dispatch", headers=hod_hdrs)
    assert al.status_code == 200

    # 5. Assignments & CO-PO Attainment + Export
    asgn = client.post(
        "/api/v1/academics-ext/assignments",
        json={"title": "Neural Networks Lab 1", "co_code": "CO2", "po_codes": "PO1,PO3", "max_marks": 10, "due_date": "2026-12-15"},
        headers=fac_hdrs,
    )
    assert asgn.status_code == 201
    sub = client.post(f"/api/v1/academics-ext/assignments/{asgn.json()['id']}/submit", json={"submission_text": "Submitted notebook link"}, headers=stu_hdrs)
    assert sub.status_code == 201
    grd = client.post(f"/api/v1/academics-ext/submissions/{sub.json()['submission_id']}/grade", json={"marks_obtained": 9, "feedback": "Well structured"}, headers=fac_hdrs)
    assert grd.status_code == 200
    copo_xlsx = client.get("/api/v1/academics-ext/co-po-attainment/export?format=xlsx", headers=hod_hdrs)
    assert copo_xlsx.status_code == 200 and copo_xlsx.content[:2] == b"PK"

    # 6. Certificate Verification & Placement Resume PDF
    cert = client.post("/api/v1/student/certificates", json={"title": "NPTEL Deep Learning", "issuer": "IIT Madras", "issue_date": "2026-10"}, headers=stu_hdrs)
    assert cert.status_code == 201
    ver = client.post(f"/api/v1/student/certificates/{cert.json()['id']}/verify", json={"status": "VERIFIED"}, headers=fac_hdrs)
    assert ver.status_code == 200
    res_pdf = client.get("/api/v1/student/resume/pdf", headers=stu_hdrs)
    assert res_pdf.status_code == 200 and res_pdf.content[:4] == b"%PDF"

    # 7. Leaderboard & Proctoring Event
    lb = client.get("/api/v1/placements-analytics/leaderboard", headers=stu_hdrs)
    assert lb.status_code == 200 and len(lb.json()["leaderboard"]) >= 1




def test_fees_timetable_results_alerts_custom_tc_and_doc_qp_analyzer():
    import io
    from docx import Document

    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")
    stu1_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")
    stu2_hdrs = _login("24aiml002@vemu.org", "ResetPass!2026")

    # 1. Fee & Scholarship Notice, Timetable, Semester Results, SMS/WhatsApp, Custom Test Cases
    fn = client.post(
        "/api/v1/college/fee-notices",
        json={"title": "JVD Scholarship Renewal", "notice_type": "SCHOLARSHIP", "due_date": "2026-12-20", "description": "Submit biometric renewal."},
        headers=hod_hdrs,
    )
    assert fn.status_code == 201

    meta = client.get("/api/v1/attendance/meta", headers=fac_hdrs).json()
    sec_id = meta["sections"][0]["id"]
    tt = client.post(
        "/api/v1/college/timetable",
        json={"section_id": sec_id, "day_of_week": "Monday", "period_number": 1, "subject_code": "AIML501", "subject_name": "Machine Learning", "faculty_name": "Prof. AI&ML", "room_no": "AI-301"},
        headers=fac_hdrs,
    )
    assert tt.status_code == 201

    csv_res = b"roll_number,semester_number,subject_code,subject_name,internal_marks,external_marks,grade,credits,sgpa\n24AIML001,4,AIML401,Operating Systems,28,58,A+,3,9.1\n"
    up = client.post("/api/v1/college/semester-results/upload", files={"file": ("results.csv", csv_res, "text/csv")}, headers=hod_hdrs)
    assert up.status_code == 200 and up.json()["saved_records"] == 1

    al = client.post(
        "/api/v1/college/alerts/send-sms-whatsapp",
        json={"channel": "WHATSAPP", "recipient": "+919999999999", "message": "Attendance reminder"},
        headers=hod_hdrs,
    )
    assert al.status_code == 200

    probs = client.get("/api/v1/coding/problems", headers=fac_hdrs).json()["problems"]
    tc_add = client.post(
        f"/api/v1/coding/problems/{probs[0]['id']}/test-cases",
        json=[{"input_data": "2\n7 8\n", "expected_output": "15", "is_sample": False, "marks": 5.0}],
        headers=fac_hdrs,
    )
    assert tc_add.status_code == 201

    # 2. Faculty uploads a DOCX question paper -> auto-analyzed, questions stored, and ready Question Paper created
    doc = Document()
    doc.add_paragraph("1. Which algorithm is used for supervised classification?")
    doc.add_paragraph("A) K-Means")
    doc.add_paragraph("B) Support Vector Machine")
    doc.add_paragraph("C) Apriori")
    doc.add_paragraph("D) PCA")
    doc.add_paragraph("Answer: B")
    doc.add_paragraph("2. What does CNN stand for in Deep Learning?")
    doc.add_paragraph("A) Convolutional Neural Network")
    doc.add_paragraph("B) Central Node Network")
    doc.add_paragraph("C) Clustered Neural Node")
    doc.add_paragraph("D) None of the above")
    doc.add_paragraph("Answer: A")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    analyzed = client.post(
        "/api/v1/examinations/question-papers/upload-document",
        data={"title": "Auto-Parsed ML Paper", "subject_code": "AIML501", "category_name": "Machine Learning", "marks_per_question": "2"},
        files={"file": ("ml_questions.docx", buf.read(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        headers=fac_hdrs,
    )
    assert analyzed.status_code == 201, analyzed.text
    assert analyzed.json()["parsed_questions_count"] == 2
    qp_id = analyzed.json()["question_paper_id"]

    # 3. Schedule timings ONLY for assigned student 24AIML001 (stu1), excluding 24AIML002 (stu2)
    students = client.get("/api/v1/admin/students", headers=fac_hdrs).json()["students"]
    stu1_id = [s["id"] for s in students if s["roll_number"] == "24AIML001"][0]

    sched = client.post(
        "/api/v1/examinations/exams",
        json={
            "title": "Assigned-Only ML Quiz",
            "exam_mode": "MCQ",
            "question_count": 2,
            "duration_minutes": 15,
            "total_marks": 4,
            "question_paper_id": qp_id,
            "assigned_student_ids": [stu1_id],
            "start_time": "2026-12-01T00:00:00Z",
            "end_time": "2026-12-31T23:59:59Z",
            "publish_immediately": True,
        },
        headers=fac_hdrs,
    )
    assert sched.status_code == 201, sched.text
    exam_id = sched.json()["id"]

    # Assigned student (24AIML001) CAN start the exam; unassigned student (24AIML002) is blocked (403)
    assert client.post(f"/api/v1/examinations/exams/{exam_id}/start", headers=stu1_hdrs).status_code == 200
    assert client.post(f"/api/v1/examinations/exams/{exam_id}/start", headers=stu2_hdrs).status_code == 403




def test_four_year_btech_timetable_syllabus_portal_only_crud():
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")
    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")
    fake_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF"

    # Faculty uploads Year 2 Timetable & HOD uploads Year 3 Syllabus
    u1 = client.post(
        "/api/v1/academics-ext/year-materials",
        data={"title": "2nd Year Sem 3 Timetable", "category": "Timetable", "year_of_study": "2"},
        files={"file": ("year2_tt.pdf", fake_pdf, "application/pdf")},
        headers=fac_hdrs,
    )
    assert u1.status_code == 201, u1.text
    doc_id = u1.json()["id"]

    u2 = client.post(
        "/api/v1/academics-ext/year-materials",
        data={"title": "3rd Year AI&ML Syllabus", "category": "Syllabus", "year_of_study": "3"},
        files={"file": ("year3_syl.pdf", fake_pdf, "application/pdf")},
        headers=hod_hdrs,
    )
    assert u2.status_code == 201

    # Public website MUST NOT see portal-only Timetables/Syllabi
    pub_docs = client.get("/api/v1/public/academics").json()["documents"]
    assert all(d["id"] != doc_id for d in pub_docs)
    assert client.get(f"/api/v1/public/documents/{doc_id}/download").status_code == 404

    # Authenticated Student & Faculty CAN list by year and download
    y2 = client.get("/api/v1/academics-ext/year-materials?year_of_study=2", headers=stu_hdrs).json()["materials"]
    assert len(y2) == 1 and y2[0]["title"] == "2nd Year Sem 3 Timetable"
    dl = client.get(f"/api/v1/academics-ext/year-materials/{doc_id}/download", headers=stu_hdrs)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF")

    # Faculty updates & then deletes at any time
    upd = client.put(
        f"/api/v1/academics-ext/year-materials/{doc_id}",
        data={"title": "2nd Year Updated Timetable", "category": "Timetable", "year_of_study": "2"},
        headers=fac_hdrs,
    )
    assert upd.status_code == 200
    assert client.delete(f"/api/v1/academics-ext/year-materials/{doc_id}", headers=fac_hdrs).status_code == 200




def test_faculty_hod_gallery_events_update_and_scheduled_ticker():
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")
    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")

    # Faculty creates & updates a Gallery photo/video
    g_res = client.post(
        "/api/v1/admin/gallery",
        json={"title": "Old Title", "category": "Campus", "media_type": "IMAGE", "media_url": "/uploads/images/c.jpg"},
        headers=fac_hdrs,
    )
    assert g_res.status_code == 201
    gid = g_res.json()["id"]
    g_upd = client.put(
        f"/api/v1/admin/gallery/{gid}",
        json={"title": "Updated Campus Title", "category": "Campus", "media_type": "IMAGE", "media_url": "/uploads/images/c2.jpg"},
        headers=fac_hdrs,
    )
    assert g_upd.status_code == 200

    # Faculty creates, updates, and deletes an Event
    ev = client.post(
        "/api/v1/admin/events",
        json={"title": "AI Workshop", "category": "Workshops", "description": "Hands-on ML", "event_date": "2026-12-20", "status": "UPCOMING"},
        headers=fac_hdrs,
    )
    assert ev.status_code == 201
    eid = ev.json()["id"]
    assert client.put(f"/api/v1/admin/events/{eid}", json={"title": "AI Workshop v2", "category": "Workshops", "description": "Updated", "event_date": "2026-12-21", "status": "UPCOMING"}, headers=hod_hdrs).status_code == 200

    # Scheduled Important Announcements: 1 future (active), 1 past (expired -> auto-stopped)
    a_active = client.post(
        "/api/v1/admin/announcements",
        json={"title": "Active Notice", "body": "Scrolling across all portals", "is_important": True, "expires_at": "2099-12-31T23:59:59Z"},
        headers=hod_hdrs,
    )
    assert a_active.status_code == 201

    a_expired = client.post(
        "/api/v1/admin/announcements",
        json={"title": "Expired Notice", "body": "Should not scroll", "is_important": True, "expires_at": "2020-01-01T00:00:00Z"},
        headers=hod_hdrs,
    )
    assert a_expired.status_code == 201

    ticker = client.get("/api/v1/public/important-announcements").json()["announcements"]
    titles = [t["title"] for t in ticker]
    assert "Active Notice" in titles
    assert "Expired Notice" not in titles


def test_admin_content_crud_rbac_and_guards():
    """Covers the Content & Question Bank admin APIs, their RBAC, and safety guards."""
    admin_hdrs = _login("superadmin@vemu.test", "TestAdmin!2026")
    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")
    fac_hdrs = _login("faculty@vemu-aiml.local", "Faculty@Vemu2026!")
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")

    # --- Research publications -------------------------------------------------
    pub = client.post(
        "/api/v1/admin/publications",
        json={
            "title": "Explainable AI for Smart Agriculture",
            "authors": "Faculty Member, Student Researcher",
            "domain": "Artificial Intelligence",
            "publication_type": "Conference",
            "venue": "Test Conference",
            "year": 2026,
            "doi_or_url": "https://example.org/paper",
            "is_student_research": True,
        },
        headers=fac_hdrs,
    )
    assert pub.status_code == 201, pub.text
    pub_id = pub.json()["id"]
    pub_list = client.get("/api/v1/admin/publications", headers=fac_hdrs)
    assert pub_list.status_code == 200
    assert any(p["id"] == pub_id for p in pub_list.json()["publications"])
    assert any(p["id"] == pub_id for p in client.get("/api/v1/public/research").json()["publications"])
    assert client.get("/api/v1/admin/publications", headers=stu_hdrs).status_code == 403
    # FACULTY may create but only SUPER_ADMIN/HOD may delete.
    assert client.delete(f"/api/v1/admin/publications/{pub_id}", headers=fac_hdrs).status_code == 403
    assert client.delete(f"/api/v1/admin/publications/{pub_id}", headers=hod_hdrs).status_code == 200

    # --- Announcements ---------------------------------------------------------
    ann = client.post(
        "/api/v1/admin/announcements",
        json={"title": "Admin CRUD Notice", "body": "Content panel test", "audience": "ALL"},
        headers=fac_hdrs,
    )
    assert ann.status_code == 201
    ann_id = ann.json()["id"]
    assert any(a["id"] == ann_id for a in client.get("/api/v1/admin/announcements", headers=fac_hdrs).json()["announcements"])
    assert client.get("/api/v1/admin/announcements", headers=stu_hdrs).status_code == 403
    assert client.delete(f"/api/v1/admin/announcements/{ann_id}", headers=fac_hdrs).status_code == 403
    assert client.delete(f"/api/v1/admin/announcements/{ann_id}", headers=hod_hdrs).status_code == 200

    # --- MCQ update/delete and exam-attachment guard --------------------------
    cats = client.get("/api/v1/examinations/categories").json()["categories"]
    cat_id = cats[0]["id"]
    q = client.post(
        "/api/v1/examinations/questions",
        json={
            "category_id": cat_id,
            "statement": "Which metric is used for classification accuracy?",
            "option_a": "Accuracy",
            "option_b": "Silhouette",
            "option_c": "Elbow",
            "option_d": "Variance",
            "correct_option": "A",
            "difficulty": "EASY",
            "marks": 1,
            "negative_marks": 0,
        },
        headers=fac_hdrs,
    )
    assert q.status_code == 201, q.text
    qid = q.json()["id"]
    assert client.put(
        f"/api/v1/examinations/questions/{qid}",
        json={
            "category_id": cat_id,
            "statement": "Which metric is commonly used for classification accuracy?",
            "option_a": "Accuracy",
            "option_b": "Silhouette",
            "option_c": "Elbow",
            "option_d": "Variance",
            "correct_option": "A",
            "difficulty": "EASY",
            "marks": 1,
            "negative_marks": 0,
        },
        headers=fac_hdrs,
    ).status_code == 200
    assert client.post(
        "/api/v1/examinations/questions",
        json={"category_id": cat_id, "statement": "Student blocked", "option_a": "A", "option_b": "B", "option_c": "C", "option_d": "D", "correct_option": "A"},
        headers=stu_hdrs,
    ).status_code == 403
    assert client.delete(f"/api/v1/examinations/questions/{qid}", headers=stu_hdrs).status_code == 403
    assert client.delete(f"/api/v1/examinations/questions/{qid}", headers=fac_hdrs).status_code == 200

    # A question used by an exam must not be deletable.
    from app.database.db import db_session
    with db_session() as db:
        attached = db.find_one("exam_questions", projection={"question_id": 1})
    if attached:
        blocked = client.delete(f"/api/v1/examinations/questions/{attached['question_id']}", headers=admin_hdrs)
        assert blocked.status_code == 409
        assert "attached" in blocked.json()["detail"].lower()

    # --- Coding problem & test-case CRUD --------------------------------------
    prob = client.post(
        "/api/v1/coding/problems",
        json={
            "title": "Admin Panel Sum Problem",
            "category": "Arrays",
            "difficulty": "EASY",
            "description": "Read two integers and print their sum.",
            "allowed_languages": ["python"],
            "total_marks": 10,
            "test_cases": [{"input_data": "1 2\n", "expected_output": "3", "is_sample": True, "marks": 5}],
        },
        headers=fac_hdrs,
    )
    assert prob.status_code == 201, prob.text
    pid = prob.json()["id"]
    created_prob = [p for p in client.get("/api/v1/coding/problems", headers=fac_hdrs).json()["problems"] if p["id"] == pid][0]
    tc_id = created_prob["test_cases"][0]["id"]
    assert client.post(
        f"/api/v1/coding/problems/{pid}/test-cases",
        json=[{"input_data": "5 7\n", "expected_output": "12", "is_sample": False, "marks": 5}],
        headers=fac_hdrs,
    ).status_code == 201
    assert client.delete(f"/api/v1/coding/problems/{pid}/test-cases/{tc_id}", headers=fac_hdrs).status_code == 200
    assert client.delete(f"/api/v1/coding/problems/{pid}", headers=fac_hdrs).status_code == 403
    assert client.delete(f"/api/v1/coding/problems/{pid}", headers=admin_hdrs).status_code == 200

    # Seed problems with exam/submission history are protected from deletion.
    seeded = [p for p in client.get("/api/v1/coding/problems", headers=admin_hdrs).json()["problems"] if p["slug"] == "sum-of-array-elements"][0]
    protected = client.delete(f"/api/v1/coding/problems/{seeded['id']}", headers=admin_hdrs)
    assert protected.status_code == 409

    # --- Projects and placement records ---------------------------------------
    project = client.post(
        "/api/v1/admin/projects",
        json={
            "title": "Admin CRUD Student Project",
            "description": "A verified project record created through the admin content panel.",
            "technologies": ["Python", "FastAPI"],
            "team_members": ["Student One"],
            "academic_year": "2026-2027",
        },
        headers=fac_hdrs,
    )
    assert project.status_code == 201
    project_id = project.json()["id"]
    assert any(p["id"] == project_id for p in client.get("/api/v1/public/projects").json()["projects"])
    assert client.delete(f"/api/v1/admin/projects/{project_id}", headers=fac_hdrs).status_code == 200

    assert client.post(
        "/api/v1/admin/placements",
        json={"academic_year": "2026-2027", "company_name": "Test Corp", "role_title": "ML Engineer", "students_placed": 1},
        headers=fac_hdrs,
    ).status_code == 403
    placement = client.post(
        "/api/v1/admin/placements",
        json={"academic_year": "2026-2027", "company_name": "Test Corp", "role_title": "ML Engineer", "students_placed": 1},
        headers=hod_hdrs,
    )
    assert placement.status_code == 201
    placement_id = placement.json()["id"]
    assert any(r["id"] == placement_id for r in client.get("/api/v1/public/placements").json()["records"])
    assert client.delete(f"/api/v1/admin/placements/{placement_id}", headers=hod_hdrs).status_code == 200

    # --- Contact enquiry workflow --------------------------------------------
    enquiries = client.get("/api/v1/admin/enquiries", headers=hod_hdrs)
    assert enquiries.status_code == 200 and len(enquiries.json()["enquiries"]) >= 1
    enquiry_id = enquiries.json()["enquiries"][0]["id"]
    assert client.patch(f"/api/v1/admin/enquiries/{enquiry_id}", json={"status": "IN_REVIEW"}, headers=stu_hdrs).status_code == 403
    assert client.patch(f"/api/v1/admin/enquiries/{enquiry_id}", json={"status": "NOT_A_STATUS"}, headers=hod_hdrs).status_code == 422
    assert client.patch(f"/api/v1/admin/enquiries/{enquiry_id}", json={"status": "RESOLVED"}, headers=hod_hdrs).status_code == 200

    # --- User roles, self-protection and settings access ----------------------
    users = client.get("/api/v1/admin/users", headers=admin_hdrs)
    assert users.status_code == 200 and "SUPER_ADMIN" in users.json()["valid_roles"]
    assert client.get("/api/v1/admin/users", headers=hod_hdrs).status_code == 403
    admin_row = [u for u in users.json()["users"] if u["email"] == "superadmin@vemu.test"][0]
    assert client.patch(f"/api/v1/admin/users/{admin_row['id']}", json={"is_active": False}, headers=admin_hdrs).status_code == 400
    assert client.patch(f"/api/v1/admin/users/{admin_row['id']}", json={"role": "HOD"}, headers=admin_hdrs).status_code == 400

    new_student = client.post(
        "/api/v1/admin/students",
        json={
            "email": "rbac-target@vemu.org",
            "full_name": "RBAC Target",
            "password": "RbacPass!2026",
            "roll_number": "24AIML099",
            "batch_year": "2024-2028",
        },
        headers=admin_hdrs,
    )
    assert new_student.status_code == 201
    target_user_id = new_student.json()["user_id"]
    assert client.patch(f"/api/v1/admin/users/{target_user_id}", json={"role": "FACULTY"}, headers=admin_hdrs).status_code == 200
    assert client.patch(f"/api/v1/admin/users/{target_user_id}", json={"is_active": False}, headers=admin_hdrs).status_code == 200
    assert client.patch(f"/api/v1/admin/users/{target_user_id}", json={"is_active": True}, headers=admin_hdrs).status_code == 200

    assert client.get("/api/v1/admin/settings", headers=admin_hdrs).status_code == 200
    assert client.get("/api/v1/admin/settings", headers=hod_hdrs).status_code == 403
    logs = client.get("/api/v1/admin/audit-logs", headers=admin_hdrs)
    assert logs.status_code == 200 and len(logs.json()["audit_logs"]) >= 1
    assert client.get("/api/v1/admin/audit-logs", headers=hod_hdrs).status_code == 403


def test_clean_install_contains_no_demo_records():
    """Default initialization must not seed demo users or sample exam records."""
    from app.database.db import db_session

    initialize_database(db_name="vemu_clean_install")
    with db_session("vemu_clean_install") as db:
        assert db.count("users") == 0
        assert db.count("faculty") == 0
        assert db.count("students") == 0
        assert db.count("questions") == 0
        assert db.count("coding_problems") == 0
        assert db.count("contact_enquiries") == 0
        assert db.count("roles") == 5
        assert db.count("department_settings") > 0
        assert db.count("academic_years") == 1


def test_bulk_student_login_generation_end_to_end():
    """Covers roster validation, one-time credentials, forced change and reset."""
    import csv
    import io

    from app.core.security import verify_password
    from app.database.db import db_session
    from openpyxl import Workbook

    admin_hdrs = _login("superadmin@vemu.test", "TestAdmin!2026")
    hod_hdrs = _login("hod@vemu-aiml.local", "Hod@Vemu2026!")
    stu_hdrs = _login("student@vemu-aiml.local", "Student@Vemu2026!")

    roster = (
        "name,roll_number,email,department,section\n"
        "Bulk Alpha,26AIML701,alpha@example.edu,Artificial Intelligence and Machine Learning,A\n"
        "Existing Row,24AIML001,student@vemu-aiml.local,Artificial Intelligence and Machine Learning,A\n"
        "Broken Email,26AIML702,not-an-email,Artificial Intelligence and Machine Learning,B\n"
        "Duplicate One,26AIML703,dup-one@example.edu,Artificial Intelligence and Machine Learning,B\n"
        "Duplicate Two,26AIML703,dup-two@example.edu,Artificial Intelligence and Machine Learning,B\n"
        "Duplicate Mail One,26AIML704,shared@example.edu,Artificial Intelligence and Machine Learning,C\n"
        "Duplicate Mail Two,26AIML705,shared@example.edu,Artificial Intelligence and Machine Learning,C\n"
    ).encode("utf-8")

    imported = client.post(
        "/api/v1/admin/students/imports",
        files={"file": ("roster.csv", roster, "text/csv")},
        headers=admin_hdrs,
    )
    assert imported.status_code == 200, imported.text
    assert imported.headers["Cache-Control"].startswith("no-store")
    payload = imported.json()
    assert payload["total_rows"] == 7
    assert payload["created"] == 1
    assert payload["skipped"] == 1
    assert payload["errors"] == 5
    statuses = {(row["roll_number"], row["status"]) for row in payload["report"]}
    assert ("26AIML701", "created") in statuses
    assert ("24AIML001", "skipped") in statuses
    assert ("26AIML702", "error") in statuses
    assert ("26AIML703", "error") in statuses
    assert ("26AIML704", "error") in statuses
    assert ("26AIML705", "error") in statuses
    assert payload["credentials_file"]["one_time"] is True

    # The hash is stored, never the plain-text temporary password.
    credentials_url = payload["credentials_file"]["url"]
    download = client.get(credentials_url, headers=admin_hdrs)
    assert download.status_code == 200
    assert download.headers["X-One-Time-Download"] == "true"
    assert download.headers["Cache-Control"].startswith("no-store")
    text = download.content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == 1
    assert rows[0]["username"] == "26aiml701"
    temporary_password = rows[0]["temporary_password"]
    assert 8 <= len(temporary_password) <= 10
    assert any(c.islower() for c in temporary_password)
    assert any(c.isupper() for c in temporary_password)
    assert any(c.isdigit() for c in temporary_password)

    with db_session() as db:
        stored = db.find_one(
            "users",
            {"username": "26aiml701"},
            projection={
                "_id": 0,
                "password_hash": 1,
                "must_change_password": 1,
            },
        )
    assert stored is not None
    assert stored["password_hash"] != temporary_password
    assert temporary_password not in stored["password_hash"]
    assert stored["must_change_password"] == 1
    assert verify_password(temporary_password, stored["password_hash"])

    # One-time link is gone after the first successful download.
    assert client.get(credentials_url, headers=admin_hdrs).status_code == 410

    # Retained audit report is available to the admin.
    report = client.get(
        f"/api/v1/admin/students/imports/{payload['batch_id']}",
        headers=admin_hdrs,
    )
    assert report.status_code == 200
    assert len(report.json()["report"]) == 7
    listing = client.get("/api/v1/admin/students/imports", headers=admin_hdrs)
    assert listing.status_code == 200
    assert any(item["id"] == payload["batch_id"] for item in listing.json()["imports"])

    # Student logs in with the lowercase roll number as username.
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "26AIML701", "password": temporary_password},
    )
    assert login.status_code == 200, login.text
    assert login.headers["Cache-Control"].startswith("no-store")
    assert login.headers.get("X-Password-Change-Required") == "true"
    assert login.json()["must_change_password"] is True
    student_token = login.json()["access_token"]
    student_hdrs = {"Authorization": f"Bearer {student_token}"}

    blocked = client.get("/api/v1/student/overview", headers=student_hdrs)
    assert blocked.status_code == 403
    assert blocked.headers.get("X-Password-Change-Required") == "true"
    assert client.get("/api/v1/auth/me", headers=student_hdrs).status_code == 200

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=student_hdrs,
        json={
            "current_password": temporary_password,
            "new_password": "AlphaSecure2026",
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.headers["Cache-Control"].startswith("no-store")
    assert changed.json()["must_change_password"] is False
    new_token = changed.json()["access_token"]
    assert client.get(
        "/api/v1/student/overview",
        headers={"Authorization": f"Bearer {new_token}"},
    ).status_code == 200
    assert client.post(
        "/api/v1/auth/login",
        json={"username": "26aiml701", "password": "AlphaSecure2026"},
    ).status_code == 200

    # Admin can generate a fresh temporary password without sending a body.
    students = client.get("/api/v1/admin/students", headers=admin_hdrs).json()["students"]
    student_id = [s["id"] for s in students if s["roll_number"] == "26AIML701"][0]
    # Simulate the admin UI: a body-less POST still carries a JSON content type.
    reset = client.post(
        f"/api/v1/admin/students/{student_id}/reset-password",
        headers={**admin_hdrs, "Content-Type": "application/json"},
        content=b"",
    )
    assert reset.status_code == 200, reset.text
    assert reset.headers["Cache-Control"].startswith("no-store")
    assert reset.json()["must_change_password"] is True
    reset_password = reset.json()["temporary_password"]
    assert reset_password and len(reset_password) == 10
    # The administrator reset revokes every previously issued token.
    assert client.get("/api/v1/student/overview", headers=student_hdrs).status_code == 401
    relogin = client.post(
        "/api/v1/auth/login",
        json={"identifier": "26aiml701", "password": reset_password},
    )
    assert relogin.status_code == 200 and relogin.json()["must_change_password"] is True
    reset_hdrs = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    assert client.get("/api/v1/student/overview", headers=reset_hdrs).status_code == 403

    # Only Super Admin may import or reset passwords.
    assert client.post(
        "/api/v1/admin/students/imports",
        files={"file": ("roster.csv", roster, "text/csv")},
        headers=hod_hdrs,
    ).status_code == 403
    assert client.post(
        f"/api/v1/admin/students/{student_id}/reset-password",
        headers=stu_hdrs,
    ).status_code == 403

    # File-level validation is explicit and row-level validation does not block
    # creation of the other valid rows.
    missing = client.post(
        "/api/v1/admin/students/imports",
        files={
            "file": (
                "missing.csv",
                b"name,roll_number,email\nTest,26AIML799,test@example.edu\n",
                "text/csv",
            )
        },
        headers=admin_hdrs,
    )
    assert missing.status_code == 422
    assert "department" in missing.json()["detail"]
    assert client.post(
        "/api/v1/admin/students/imports",
        files={"file": ("roster.txt", b"name", "text/plain")},
        headers=admin_hdrs,
    ).status_code == 400

    # Excel input is supported (first worksheet).
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["name", "roll_number", "email", "department", "section"])
    sheet.append(["Excel Student", "26AIML720", "excel.student@example.edu", "AI&ML", "D"])
    excel_buffer = io.BytesIO()
    workbook.save(excel_buffer)
    excel = client.post(
        "/api/v1/admin/students/imports",
        files={
            "file": (
                "roster.xlsx",
                excel_buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=admin_hdrs,
    )
    assert excel.status_code == 200, excel.text
    assert excel.json()["created"] == 1
    assert excel.json()["credentials_file"] is not None

    # Brute-force protection: five failures then 429 with Retry-After.
    for _ in range(5):
        failed = client.post(
            "/api/v1/auth/login",
            json={"username": "bulk-rate-limit-probe", "password": "wrong-password"},
        )
        assert failed.status_code == 401, failed.text
    limited = client.post(
        "/api/v1/auth/login",
        json={"username": "bulk-rate-limit-probe", "password": "wrong-password"},
    )
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After")


def test_production_configuration_guard_and_forwarded_ip():
    """Production must fail closed on placeholder secrets and spoofable IPs."""
    from starlette.requests import Request

    from app.core.config import production_config_errors, settings
    from app.core.security import get_client_ip

    errors = production_config_errors(
        "CHANGE_ME_USE_64_BYTE_RANDOM_SECRET_IN_PRODUCTION",
        "VEMU-INITIAL-SETUP-TOKEN-CHANGE-ME",
        "CHANGE_ME_EXECUTOR_INTERNAL_SECRET",
        ["*"],
    )
    assert len(errors) == 4

    # Values shipped in .env.example (including variant placeholders) must also
    # be rejected, otherwise copying the template would silently pass.
    template_errors = production_config_errors(
        "CHANGE_ME_USE_64_BYTE_RANDOM_SECRET_IN_PRODUCTION",
        "CHANGE_ME_ONE_TIME_SETUP_TOKEN",
        "CHANGE_ME_LONG_RANDOM_INTERNAL_SECRET",
        ["https://aiml.example.org"],
    )
    assert len(template_errors) == 3

    assert production_config_errors(
        "j" * 64,
        "a" * 32,
        "e" * 64,
        ["https://aiml.example.org"],
    ) == []

    # The unsandboxed process runner must never be a silent production default.
    assert production_config_errors(
        "j" * 64,
        "a" * 32,
        "e" * 64,
        ["https://aiml.example.org"],
        executor_sandbox="auto",
    )
    assert production_config_errors(
        "j" * 64,
        "a" * 32,
        "e" * 64,
        ["https://aiml.example.org"],
        executor_sandbox="process",
    )
    assert production_config_errors(
        "j" * 64,
        "a" * 32,
        "e" * 64,
        ["https://aiml.example.org"],
        executor_sandbox="docker",
    ) == []

    previous = settings.TRUST_PROXY_HEADERS
    settings.TRUST_PROXY_HEADERS = True
    try:
        request = Request(
            {
                "type": "http",
                "headers": [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.7")],
                "client": ("127.0.0.1", 12345),
            }
        )
        # The proxy appends the address it saw; a client-supplied first entry
        # must not be trusted.
        assert get_client_ip(request) == "203.0.113.7"
    finally:
        settings.TRUST_PROXY_HEADERS = previous


def test_logout_revokes_access_and_refresh_tokens():
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "superadmin@vemu.test", "password": "TestAdmin!2026"},
    )
    assert login.status_code == 200, login.text
    session = login.json()
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 200, logout.text
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": session["refresh_token"]},
    )
    assert refreshed.status_code == 401


if __name__ == "__main__":
    tests = [
        test_public_website_routes_and_contact,
        test_rbac_and_no_public_admin_signup,
        test_attendance_marking_duplicate_prevention_and_exports,
        test_mcq_validation_and_backend_evaluation,
        test_isolated_code_execution_python_java_security_and_hidden_cases,
        test_pdf_upload_and_download,
        test_combined_exam_and_admin_cms_crud,
        test_gallery_photos_and_videos_crud,
        test_student_domain_college_overview,
        test_admin_student_login_hod_paper_and_faculty_schedule,
        test_proctoring_bulk_import_od_copo_resume_and_leaderboard,
        test_fees_timetable_results_alerts_custom_tc_and_doc_qp_analyzer,
        test_four_year_btech_timetable_syllabus_portal_only_crud,
        test_faculty_hod_gallery_events_update_and_scheduled_ticker,
        test_admin_content_crud_rbac_and_guards,
        test_bulk_student_login_generation_end_to_end,
        test_clean_install_contains_no_demo_records,
        test_production_configuration_guard_and_forwarded_ip,
        test_logout_revokes_access_and_refresh_tokens,
    ]
    for fn in tests:
        fn()
        print(f"PASS: {fn.__name__}")
    print(f"ALL {len(tests)} END-TO-END TESTS PASSED!")
