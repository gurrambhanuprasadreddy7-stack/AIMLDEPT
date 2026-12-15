"""
MongoDB initialization and baseline bootstrap script.

The default initialization is a clean install: only indexes, roles, department
settings, academic scaffolding, and editable public-site placeholders are
created. No demo users, faculty, students, sample questions, or coding problems
are inserted. Test fixtures are created only when the automated test suite passes
explicit test-only arguments.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.security import hash_password
from app.database.db import Database, db_session, init_schema, utc_now

MCQ_CATEGORIES = [
    ("Quantitative Aptitude", "Aptitude"),
    ("Logical Reasoning", "Aptitude"),
    ("Verbal Ability", "Aptitude"),
    ("C Programming", "Technical"),
    ("Python Programming", "Technical"),
    ("Java Programming", "Technical"),
    ("Data Structures", "Technical"),
    ("Algorithms", "Technical"),
    ("DBMS", "Technical"),
    ("Operating Systems", "Technical"),
    ("Computer Networks", "Technical"),
    ("Artificial Intelligence", "AI&ML"),
    ("Machine Learning", "AI&ML"),
]

DEFAULT_DEPARTMENT_SETTINGS = {
    "institution_name": "VEMU INSTITUTE OF TECHNOLOGY",
    "department_name": "Department of Artificial Intelligence and Machine Learning",
    "short_code": "AI&ML",
    "hero_image_url": "",
    "hero_image_is_placeholder": True,
    "hero_image_note": "Upload the official VEMU Institute of Technology campus photograph via Super Admin -> Website Content Management.",
    "logo_url": "",
    "tagline": "Empowering Future Innovators Through Artificial Intelligence and Machine Learning.",
    "hero_description": (
        "Discover a world of intelligent technologies, innovative research, practical learning, "
        "and limitless opportunities. Our department focuses on developing future-ready professionals "
        "through academic excellence, practical experience, and technological innovation."
    ),
    "about": {
        "introduction": "[Editable Placeholder] Official department introduction to be updated by the HOD or Super Admin.",
        "history": "[Editable Placeholder] Department establishment year and milestones to be updated by authorized administrators.",
        "vision": "[Editable Placeholder] Official Department Vision statement (update via Admin CMS).",
        "mission": [
            "[Editable Placeholder] Mission statement 1 — update with official approved department mission.",
            "[Editable Placeholder] Mission statement 2 — update with official approved department mission.",
            "[Editable Placeholder] Mission statement 3 — update with official approved department mission.",
        ],
        "objectives": [
            "Build strong foundations in computer science, mathematics, artificial intelligence, and machine learning.",
            "Promote hands-on laboratory experimentation, research inquiry, and ethical AI engineering.",
            "Prepare graduates for industry placements, higher studies, and entrepreneurship.",
        ],
        "core_values": ["Academic Integrity", "Innovation", "Practical Excellence", "Collaboration", "Social Responsibility"],
        "academic_strengths": "[Editable Placeholder] Highlight verified academic strengths and accreditation milestones.",
        "industry_relevance": "[Editable Placeholder] Add verified industry training programs, MoUs, and project-based curricula.",
        "learning_environment": "[Editable Placeholder] Describe departmental labs, mentorship, and student learning spaces.",
        "is_placeholder": True,
    },
    "academics_program": {
        "program_name": "B.Tech in Artificial Intelligence and Machine Learning (AI&ML)",
        "overview": "[Editable Placeholder] Add official B.Tech AI&ML program overview, affiliation, and intake details.",
        "peos": [
            "[Editable Placeholder] PEO 1 — Update with officially approved Program Educational Objective.",
            "[Editable Placeholder] PEO 2 — Update with officially approved Program Educational Objective.",
            "[Editable Placeholder] PEO 3 — Update with officially approved Program Educational Objective.",
        ],
        "pos": [
            "PO1: Engineering Knowledge",
            "PO2: Problem Analysis",
            "PO3: Design and Development of Solutions",
            "PO4: Conduct Investigations of Complex Problems",
            "PO5: Modern Tool Usage",
            "PO6: The Engineer and Society",
        ],
        "psos": [
            "[Editable Placeholder] PSO 1 — Update with official AI&ML Program Specific Outcome.",
            "[Editable Placeholder] PSO 2 — Update with official AI&ML Program Specific Outcome.",
        ],
    },
    "statistics": {
        "total_students": {"value": 0, "label": "Total Students", "is_placeholder": True},
        "faculty_members": {"value": 0, "label": "Faculty Members", "is_placeholder": True},
        "research_publications": {"value": 0, "label": "Research Publications", "is_placeholder": True},
        "student_projects": {"value": 0, "label": "Student Projects", "is_placeholder": True},
        "technical_events": {"value": 0, "label": "Technical Events", "is_placeholder": True},
        "industry_collaborations": {"value": 0, "label": "Industry Collaborations", "is_placeholder": True},
    },
    "attendance_thresholds": {
        "warning_threshold": 75.0,
        "critical_threshold": 65.0,
        "edit_window_hours": 48,
    },
    "contact": {
        "address": "[Editable Placeholder] VEMU Institute of Technology, Department of AI&ML — Update official campus address.",
        "email": "aiml-dept@example.edu",
        "phone": "[Editable Placeholder] +91-XXXXXXXXXX",
        "office_hours": "Monday – Saturday, 9:00 AM – 4:30 PM",
    },
    "hod_permissions": {
        "can_export_reports": True,
        "can_manage_announcements": True,
        "can_approve_attendance_corrections": True,
        "can_publish_exam_results": True,
    },
}

DEFAULT_LABS = [
    ("ai-lab", "Artificial Intelligence Lab"),
    ("ml-lab", "Machine Learning Lab"),
    ("dl-lab", "Deep Learning Lab"),
    ("cv-lab", "Computer Vision Lab"),
    ("programming-lab", "Programming Lab"),
    ("ds-lab", "Data Science Lab"),
]


def _seed_sample_mcqs(db: Database, cat_map: dict[str, int]) -> None:
    if db.count("questions") > 0:
        return
    # 30 verified foundational computer science & aptitude questions for placement practice
    sample_questions = [
        ("Quantitative Aptitude", "A train 150 m long passes a pole in 15 seconds. What is its speed in km/h?", "30 km/h", "36 km/h", "40 km/h", "45 km/h", "B", "Speed = 150/15 = 10 m/s = 10 * 18/5 = 36 km/h.", "EASY"),
        ("Quantitative Aptitude", "If the ratio of two numbers is 3:5 and their sum is 64, what is the larger number?", "24", "32", "40", "48", "C", "5/(3+5) * 64 = 40.", "EASY"),
        ("Quantitative Aptitude", "Simple interest on Rs. 2000 at 5% per annum for 3 years is:", "Rs. 250", "Rs. 300", "Rs. 350", "Rs. 400", "B", "SI = (2000 * 5 * 3) / 100 = 300.", "EASY"),
        ("Logical Reasoning", "Find the next number in the series: 2, 6, 12, 20, 30, ?", "40", "42", "44", "48", "B", "Differences are +4, +6, +8, +10, +12 -> 30 + 12 = 42.", "EASY"),
        ("Logical Reasoning", "If ALL roses are flowers and SOME flowers fade quickly, which conclusion definitely follows?", "All roses fade quickly", "Some roses fade quickly", "Some flowers are roses", "No rose fades quickly", "C", "Since all roses are flowers, at least some flowers are roses.", "MEDIUM"),
        ("Logical Reasoning", "Pointing to a photograph, Ravi said, 'He is the son of my grandfather's only son.' Who is in the photograph?", "Ravi or Ravi's brother", "Ravi's uncle", "Ravi's cousin", "Ravi's father", "A", "Grandfather's only son is Ravi's father; his son is Ravi or Ravi's brother.", "MEDIUM"),
        ("Verbal Ability", "Choose the word most similar in meaning to 'MITIGATE':", "Aggravate", "Alleviate", "Neglect", "Amplify", "B", "Mitigate means to make less severe; alleviate is the closest synonym.", "EASY"),
        ("Verbal Ability", "Identify the grammatically correct sentence:", "Each of the students have submitted the form.", "Each of the students has submitted the form.", "Each of the student has submitted the form.", "Each students have submitted the form.", "B", "'Each' is singular and takes the singular verb 'has'.", "EASY"),
        ("C Programming", "What is the size of an `int` pointer on a standard 64-bit Linux (LP64) system?", "2 bytes", "4 bytes", "8 bytes", "16 bytes", "C", "Pointers on 64-bit LP64 systems occupy 8 bytes.", "EASY"),
        ("C Programming", "Which header file is required for `malloc()` and `free()` in C?", "stdio.h", "stdlib.h", "string.h", "math.h", "B", "Dynamic memory functions are declared in <stdlib.h>.", "EASY"),
        ("C Programming", "What is the output of `printf(\"%d\", 5 / 2);` in C?", "2.5", "2", "3", "Compilation error", "B", "Integer division truncates the fractional part, yielding 2.", "EASY"),
        ("Python Programming", "Which of the following data types in Python is immutable?", "list", "dict", "set", "tuple", "D", "Tuples are immutable sequences in Python.", "EASY"),
        ("Python Programming", "What is the output of `len({1, 2, 2, 3})` in Python?", "4", "3", "2", "TypeError", "B", "Sets store only unique elements: {1, 2, 3} has length 3.", "EASY"),
        ("Python Programming", "What does `list(range(1, 6, 2))` evaluate to?", "[1, 3, 5]", "[1, 2, 3, 4, 5]", "[1, 3, 5, 7]", "[2, 4, 6]", "A", "Start=1, stop=6 (exclusive), step=2 produces [1, 3, 5].", "EASY"),
        ("Java Programming", "Which keyword is used to prevent a Java class from being subclassed?", "static", "final", "const", "abstract", "B", "A `final` class cannot be extended in Java.", "EASY"),
        ("Java Programming", "Which interface does `ArrayList` directly implement in Java?", "Map", "Set", "List", "Queue", "C", "ArrayList implements the java.util.List interface.", "EASY"),
        ("Data Structures", "What is the average time complexity of searching for a key in a hash table?", "O(1)", "O(log n)", "O(n)", "O(n log n)", "A", "With a good hash function and load factor, lookup is O(1) on average.", "EASY"),
        ("Data Structures", "Which traversal of a Binary Search Tree yields keys in sorted ascending order?", "Preorder", "Inorder", "Postorder", "Level-order", "B", "Inorder traversal (Left, Root, Right) visits BST nodes in ascending order.", "EASY"),
        ("Data Structures", "Which data structure follows the LIFO (Last In, First Out) principle?", "Queue", "Stack", "Linked List", "Heap", "B", "Stacks operate on LIFO order.", "EASY"),
        ("Algorithms", "What is the worst-case time complexity of Merge Sort?", "O(n)", "O(n log n)", "O(n^2)", "O(log n)", "B", "Merge Sort always divides in half and merges in linear time: O(n log n).", "MEDIUM"),
        ("Algorithms", "Which algorithm finds shortest paths from a single source in a graph with non-negative edge weights?", "Kruskal's", "Prim's", "Dijkstra's", "Floyd-Warshall", "C", "Dijkstra's algorithm solves single-source shortest paths for non-negative weights.", "MEDIUM"),
        ("DBMS", "Which SQL clause is used to filter aggregated groups?", "WHERE", "GROUP BY", "HAVING", "ORDER BY", "C", "HAVING filters groups created by GROUP BY.", "EASY"),
        ("DBMS", "In ACID properties of database transactions, what does 'I' stand for?", "Integrity", "Isolation", "Indexing", "Immutability", "B", "ACID stands for Atomicity, Consistency, Isolation, Durability.", "EASY"),
        ("Operating Systems", "Which scheduling algorithm can cause the convoy effect?", "Round Robin", "First-Come, First-Served (FCFS)", "Shortest Remaining Time First", "Multilevel Feedback Queue", "B", "In FCFS, short processes wait behind a long CPU-bound process (convoy effect).", "MEDIUM"),
        ("Operating Systems", "What is thrashing in virtual memory systems?", "Excessive paging activity reducing CPU utilization", "Disk defragmentation", "Deadlock between two threads", "CPU cache hit optimization", "A", "Thrashing happens when a system spends more time swapping pages than executing instructions.", "MEDIUM"),
        ("Computer Networks", "Which layer of the OSI model is responsible for routing packets across networks?", "Data Link Layer", "Network Layer", "Transport Layer", "Session Layer", "B", "The Network Layer (Layer 3) handles logical addressing and routing.", "EASY"),
        ("Computer Networks", "Which protocol provides reliable, connection-oriented byte-stream delivery?", "UDP", "ICMP", "TCP", "ARP", "C", "TCP provides reliable, ordered, connection-oriented delivery.", "EASY"),
        ("Artificial Intelligence", "Which informed search algorithm uses f(n) = g(n) + h(n)?", "Depth-First Search", "Breadth-First Search", "A* Search", "Iterative Deepening", "C", "A* evaluates nodes using path cost g(n) plus heuristic estimate h(n).", "MEDIUM"),
        ("Machine Learning", "Which technique helps prevent overfitting in linear regression by adding an L2 penalty on weights?", "Ridge Regression", "K-Means Clustering", "PCA", "Apriori", "A", "Ridge regression adds an L2 regularization term to shrink weights.", "MEDIUM"),
        ("Machine Learning", "What metric is the harmonic mean of Precision and Recall?", "Accuracy", "AUC-ROC", "F1-Score", "MSE", "C", "F1-Score = 2 * (Precision * Recall) / (Precision + Recall).", "EASY"),
    ]
    db.insert_many(
        "questions",
        [
            {
                "category_id": cat_map[cat_name],
                "statement": stmt,
                "option_a": a,
                "option_b": b,
                "option_c": c,
                "option_d": d,
                "correct_option": corr,
                "explanation": expl,
                "difficulty": diff,
                "marks": 1.0,
                "negative_marks": 0.25,
                "created_by": None,
                "created_at": utc_now(),
            }
            for cat_name, stmt, a, b, c, d, corr, expl, diff in sample_questions
        ],
    )


def _seed_sample_coding_problems(db: Database) -> None:
    if db.count("coding_problems") > 0:
        return
    problems = [
        {
            "title": "Sum of Array Elements",
            "slug": "sum-of-array-elements",
            "category": "Arrays",
            "difficulty": "EASY",
            "description": "Given an integer N followed by N space-separated integers, compute and print the sum of all N integers.",
            "input_format": "First line contains integer N (1 <= N <= 10^5). Second line contains N space-separated integers.",
            "output_format": "Print a single integer representing the sum of the array.",
            "constraints": "1 <= N <= 100000, -10^9 <= A[i] <= 10^9",
            "total_marks": 20.0,
            "starter_code": {
                "c": "#include <stdio.h>\n\nint main() {\n    int n;\n    if (scanf(\"%d\", &n) != 1) return 0;\n    long long sum = 0, x;\n    for (int i = 0; i < n; i++) {\n        scanf(\"%lld\", &x);\n        sum += x;\n    }\n    printf(\"%lld\\n\", sum);\n    return 0;\n}\n",
                "python": "import sys\n\ndef solve():\n    data = list(map(int, sys.stdin.read().split()))\n    if not data:\n        return\n    n = data[0]\n    print(sum(data[1:1+n]))\n\nif __name__ == '__main__':\n    solve()\n",
                "java": "import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner sc = new Scanner(System.in);\n        if (!sc.hasNextInt()) return;\n        int n = sc.nextInt();\n        long sum = 0;\n        for (int i = 0; i < n; i++) sum += sc.nextLong();\n        System.out.println(sum);\n    }\n}\n",
            },
            "test_cases": [
                ("5\n1 2 3 4 5\n", "15", 1, 4.0),
                ("3\n-10 20 30\n", "40", 1, 4.0),
                ("1\n0\n", "0", 0, 4.0),
                ("4\n1000000000 1000000000 1000000000 1000000000\n", "4000000000", 0, 4.0),
                ("5\n-5 -5 -5 -5 -5\n", "-25", 0, 4.0),
            ],
        },
        {
            "title": "Palindrome String Check",
            "slug": "palindrome-string-check",
            "category": "Strings",
            "difficulty": "EASY",
            "description": "Read a single string S (without spaces) and print YES if it reads the same forwards and backwards (case-insensitive), otherwise print NO.",
            "input_format": "A single string S of length 1 <= |S| <= 10^5.",
            "output_format": "Print YES or NO.",
            "constraints": "S contains only alphanumeric ASCII characters.",
            "total_marks": 20.0,
            "starter_code": {
                "c": "#include <stdio.h>\n#include <string.h>\n#include <ctype.h>\n\nint main() {\n    char s[100005];\n    if (scanf(\"%100000s\", s) != 1) return 0;\n    int l = 0, r = (int)strlen(s) - 1, ok = 1;\n    while (l < r) {\n        if (tolower((unsigned char)s[l]) != tolower((unsigned char)s[r])) { ok = 0; break; }\n        l++; r--;\n    }\n    printf(\"%s\\n\", ok ? \"YES\" : \"NO\");\n    return 0;\n}\n",
                "python": "s = input().strip().lower()\nprint('YES' if s == s[::-1] else 'NO')\n",
                "java": "import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner sc = new Scanner(System.in);\n        if (!sc.hasNext()) return;\n        String s = sc.next().toLowerCase();\n        String rev = new StringBuilder(s).reverse().toString();\n        System.out.println(s.equals(rev) ? \"YES\" : \"NO\");\n    }\n}\n",
            },
            "test_cases": [
                ("Madam\n", "YES", 1, 5.0),
                ("VemuAIML\n", "NO", 1, 5.0),
                ("racecar\n", "YES", 0, 5.0),
                ("12321\n", "YES", 0, 5.0),
            ],
        },
    ]

    for problem in problems:
        pid = db.insert(
            "coding_problems",
            {
                "title": problem["title"],
                "slug": problem["slug"],
                "category": problem["category"],
                "difficulty": problem["difficulty"],
                "description": problem["description"],
                "input_format": problem["input_format"],
                "output_format": problem["output_format"],
                "constraints": problem["constraints"],
                "allowed_languages_json": ["c", "python", "java"],
                "time_limit_seconds": 2.0,
                "memory_limit_mb": 256,
                "total_marks": problem["total_marks"],
                "partial_marking": 1,
                "starter_code_json": problem["starter_code"],
                "created_by": None,
                "created_at": utc_now(),
            },
        )
        for idx, (inp, out, is_sample, marks) in enumerate(problem["test_cases"]):
            db.insert(
                "coding_test_cases",
                {
                    "problem_id": pid,
                    "input_data": inp,
                    "expected_output": out,
                    "is_sample": is_sample,
                    "marks": marks,
                    "order_index": idx,
                },
            )


def _ensure_user(db: Database, email: str, name: str, password: str, role: str) -> int:
    existing = db.find_one("users", {"email": email}, projection={"id": 1})
    if existing:
        return int(existing["id"])
    return db.insert(
        "users",
        {
            "email": email,
            "username": None,
            "full_name": name,
            "password_hash": hash_password(password),
            "role": role,
            "is_active": 1,
            "must_change_password": 0,
            "password_changed_at": None,
            "token_version": 0,
            "phone": "",
            "avatar_url": "",
            "last_login_at": None,
            "created_at": utc_now(),
            "updated_at": utc_now(),
        },
    )


def _ensure_faculty(db: Database, user_id: int | None, code: str, email: str, name: str, **overrides) -> int:
    existing = db.find_one("faculty", {"employee_code": code}, projection={"id": 1})
    if existing:
        return int(existing["id"])
    doc = {
        "user_id": user_id,
        "employee_code": code,
        "name": name,
        "designation": overrides.get("designation", "Assistant Professor"),
        "qualifications": overrides.get("qualifications", "[Update Qualification]"),
        "specialization": overrides.get("specialization", ""),
        "experience_years": overrides.get("experience_years", 0),
        "email": email,
        "photo_url": "",
        "research_interests": "",
        "publications_json": [],
        "certifications_json": [],
        "achievements_json": [],
        "bio": "",
        "is_placeholder": 1,
        "is_portal_only": 0,
        "is_published": overrides.get("is_published", 1),
        "created_at": utc_now(),
        "updated_at": utc_now(),
    }
    return db.insert("faculty", doc)


def initialize_database(
    db_name: str | None = None,
    *,
    test_accounts: bool = False,
    test_content: bool = False,
) -> None:
    """Create indexes and the baseline records required to run the platform.

    The default is a clean installation. Test accounts, demo faculty/students and
    sample MCQ/coding banks are opt-in fixtures for the automated test suite and
    are never created by the application startup path.
    """
    init_schema(db_name)
    with db_session(db_name) as db:
        # Roles
        roles = [
            ("SUPER_ADMIN", "Complete system, website CMS, and RBAC administration", ["*"]),
            ("HOD", "Department oversight, attendance analytics, placement reports", ["attendance:read", "reports:export", "announcements:write", "analytics:read"]),
            ("FACULTY", "Assigned subjects, attendance marking, question banks, exams", ["attendance:write", "questions:write", "exams:write", "documents:write"]),
            ("STUDENT", "Personal profile, attendance view, resources, exams & results", ["self:read", "exams:attempt", "coding:submit"]),
            ("PLACEMENT_COORDINATOR", "Placement assessments, coding exams, mock tests, analytics", ["exams:write", "coding:write", "placements:write", "analytics:read"]),
        ]
        for name, desc, perms in roles:
            db.upsert(
                "roles",
                {"name": name},
                {"name": name, "description": desc, "permissions_json": perms, "created_at": utc_now()},
            )

        # Department settings (only insert if missing)
        for key, val in DEFAULT_DEPARTMENT_SETTINGS.items():
            db.upsert(
                "department_settings",
                {"key": key},
                {"key": key, "value_json": val, "updated_at": utc_now()},
            )

        # Academic structure
        ay_id = db.upsert(
            "academic_years",
            {"label": "2026-2027"},
            {"label": "2026-2027", "is_current": 1, "start_date": "2026-07-01", "end_date": "2027-05-31", "created_at": utc_now()},
        )
        for sem_num in range(1, 9):
            db.upsert(
                "semesters",
                {"academic_year_id": ay_id, "semester_number": sem_num},
                {"academic_year_id": ay_id, "semester_number": sem_num, "label": f"Semester {sem_num}", "is_active": 1},
            )
        sem5 = db.find_one("semesters", {"academic_year_id": ay_id, "semester_number": 5}, projection={"id": 1})
        sem5_id = int(sem5["id"])
        for sec in ("Section A", "Section B"):
            db.upsert(
                "sections",
                {"semester_id": sem5_id, "name": sec},
                {"semester_id": sem5_id, "name": sec, "capacity": 60},
            )

        # Laboratories (editable placeholders — no fabricated equipment claims)
        for slug, name in DEFAULT_LABS:
            db.upsert(
                "laboratories",
                {"slug": slug},
                {
                    "slug": slug,
                    "name": name,
                    "introduction": f"[Editable Placeholder] Official overview for the {name} at VEMU Institute of Technology (update via Admin CMS).",
                    "equipment_json": ["[Editable Placeholder] Add verified workstation/hardware specifications."],
                    "software_json": ["Python 3", "GCC / Java JDK", "[Editable Placeholder] Add verified installed toolchains."],
                    "experiments_json": ["[Editable Placeholder] Add syllabus-aligned laboratory experiments."],
                    "outcomes_json": ["Hands-on proficiency aligned with B.Tech AI&ML curriculum outcomes."],
                    "photo_url": "",
                    "is_placeholder": 1,
                    "created_at": utc_now(),
                },
            )

        # Question categories & sample placement bank
        cat_map: dict[str, int] = {}
        for cat_name, grp in MCQ_CATEGORIES:
            cat_map[cat_name] = db.upsert(
                "question_categories",
                {"name": cat_name},
                {"name": cat_name, "group_name": grp},
            )

        if test_content:
            _seed_sample_mcqs(db, cat_map)
            _seed_sample_coding_problems(db)

        # Explicit test fixtures. Never enabled by the application startup path;
        # only the automated test suite calls this.
        if test_accounts:
            admin_email = "superadmin@vemu.test"
            admin_password = "TestAdmin!2026"
            admin_name = "Super Admin"

            sec_a = db.find_one(
                "sections",
                {"semester_id": sem5_id, "name": "Section A"},
                projection={"id": 1},
            )
            sec_a_id = int(sec_a["id"])

            _ensure_user(db, admin_email, admin_name, admin_password, "SUPER_ADMIN")
            hod_uid = _ensure_user(db, "hod@vemu-aiml.local", "HOD — AI&ML (Placeholder)", "Hod@Vemu2026!", "HOD")
            fac_uid = _ensure_user(db, "faculty@vemu-aiml.local", "Faculty Member (Placeholder)", "Faculty@Vemu2026!", "FACULTY")
            pc_uid = _ensure_user(db, "placement@vemu-aiml.local", "Placement Coordinator (Placeholder)", "Place@Vemu2026!", "PLACEMENT_COORDINATOR")
            stu_uid = _ensure_user(db, "student@vemu-aiml.local", "Demo Student (AI&ML)", "Student@Vemu2026!", "STUDENT")

            _ensure_faculty(
                db, hod_uid, "VEMU-AIML-HOD", "hod@vemu-aiml.local",
                "Head of Department (Editable Placeholder)",
                designation="Professor & Head of Department",
                specialization="Artificial Intelligence & Machine Learning",
            )
            fac_id = _ensure_faculty(
                db, fac_uid, "VEMU-AIML-FAC1", "faculty@vemu-aiml.local",
                "Faculty Profile (Editable Placeholder)",
                designation="Assistant Professor",
                specialization="Machine Learning & Data Science",
            )
            _ensure_faculty(
                db, pc_uid, "VEMU-AIML-PC1", "placement@vemu-aiml.local",
                "Placement Coordinator (Editable Placeholder)",
                designation="Placement Coordinator",
                specialization="Placement Training & Algorithms",
                is_published=0,
            )

            existing_student = db.find_one("students", {"user_id": stu_uid}, projection={"id": 1})
            if existing_student:
                stu_id = int(existing_student["id"])
            else:
                stu_id = db.insert(
                    "students",
                    {
                        "user_id": stu_uid,
                        "roll_number": "24AIML001",
                        "department": "Artificial Intelligence and Machine Learning",
                        "section": "Section A",
                        "academic_year_id": ay_id,
                        "semester_id": sem5_id,
                        "section_id": sec_a_id,
                        "batch_year": "2024-2028",
                        "cgpa": 0.0,
                        "mentor_faculty_id": fac_id,
                        "created_at": utc_now(),
                        "updated_at": utc_now(),
                    },
                )
            db.update_one(
                "users",
                {"id": stu_uid, "$or": [{"username": None}, {"username": ""}]},
                {"$set": {"username": "24aiml001"}},
            )

            for code, sname in [
                ("AIML501", "Machine Learning"),
                ("AIML502", "Deep Learning & Neural Networks"),
                ("AIML503", "Design and Analysis of Algorithms"),
            ]:
                sub_id = db.upsert(
                    "subjects",
                    {"code": code},
                    {"code": code, "name": sname, "semester_id": sem5_id, "faculty_id": fac_id, "credits": 3, "subject_type": "Theory"},
                )
                db.upsert(
                    "enrollments",
                    {"student_id": stu_id, "subject_id": sub_id},
                    {"student_id": stu_id, "subject_id": sub_id, "section_id": sec_a_id, "enrolled_at": utc_now()},
                )


if __name__ == "__main__":
    initialize_database()
    print("MongoDB initialized successfully (clean baseline; no demo or sample records).")
