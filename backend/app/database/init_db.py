"""
Database initialization and baseline bootstrap script.

The default initialization is a clean install: only schema, roles, department
settings, academic scaffolding, and editable public-site placeholders are
created. No demo users, faculty, students, sample questions, or coding problems
are inserted. Test fixtures are created only when the automated test suite passes
explicit test-only arguments.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.security import hash_password
from app.database.db import db_session, init_schema, utc_now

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


def _seed_sample_mcqs(conn, cat_map: dict[str, int]) -> None:
    existing = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
    if existing > 0:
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
    for cat_name, stmt, a, b, c, d, corr, expl, diff in sample_questions:
        conn.execute(
            """
            INSERT INTO questions (category_id, statement, option_a, option_b, option_c, option_d, correct_option, explanation, difficulty, marks, negative_marks)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, 0.25)
            """,
            (cat_map[cat_name], stmt, a, b, c, d, corr, expl, diff),
        )


def _seed_sample_coding_problems(conn) -> None:
    existing = conn.execute("SELECT COUNT(*) FROM coding_problems").fetchone()[0]
    if existing > 0:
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

    for p in problems:
        cur = conn.execute(
            """
            INSERT INTO coding_problems (title, slug, category, difficulty, description, input_format, output_format, constraints, total_marks, partial_marking, starter_code_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                p["title"],
                p["slug"],
                p["category"],
                p["difficulty"],
                p["description"],
                p["input_format"],
                p["output_format"],
                p["constraints"],
                p["total_marks"],
                json.dumps(p["starter_code"]),
            ),
        )
        pid = cur.lastrowid
        for idx, (inp, out, is_sample, marks) in enumerate(p["test_cases"]):
            conn.execute(
                """
                INSERT INTO coding_test_cases (problem_id, input_data, expected_output, is_sample, marks, order_index)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (pid, inp, out, is_sample, marks, idx),
            )


def initialize_database(
    db_path: str | None = None,
    *,
    test_accounts: bool = False,
    test_content: bool = False,
) -> None:
    """Create the schema and the baseline records required to run the platform.

    The default is a clean installation. Test accounts, demo faculty/students and
    sample MCQ/coding banks are opt-in fixtures for the automated test suite and
    are never created by the application startup path.
    """
    init_schema(db_path)
    with db_session(db_path) as conn:
        # Roles
        roles = [
            ("SUPER_ADMIN", "Complete system, website CMS, and RBAC administration", ["*"]),
            ("HOD", "Department oversight, attendance analytics, placement reports", ["attendance:read", "reports:export", "announcements:write", "analytics:read"]),
            ("FACULTY", "Assigned subjects, attendance marking, question banks, exams", ["attendance:write", "questions:write", "exams:write", "documents:write"]),
            ("STUDENT", "Personal profile, attendance view, resources, exams & results", ["self:read", "exams:attempt", "coding:submit"]),
            ("PLACEMENT_COORDINATOR", "Placement assessments, coding exams, mock tests, analytics", ["exams:write", "coding:write", "placements:write", "analytics:read"]),
        ]
        for name, desc, perms in roles:
            conn.execute(
                "INSERT OR IGNORE INTO roles (name, description, permissions_json) VALUES (?, ?, ?)",
                (name, desc, json.dumps(perms)),
            )

        # Department settings (only insert if missing)
        for key, val in DEFAULT_DEPARTMENT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO department_settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(val), utc_now()),
            )

        # Academic structure
        conn.execute(
            "INSERT OR IGNORE INTO academic_years (label, is_current, start_date, end_date) VALUES ('2026-2027', 1, '2026-07-01', '2027-05-31')"
        )
        ay_id = conn.execute("SELECT id FROM academic_years WHERE label = '2026-2027'").fetchone()["id"]

        for sem_num in range(1, 9):
            conn.execute(
                "INSERT OR IGNORE INTO semesters (academic_year_id, semester_number, label, is_active) VALUES (?, ?, ?, 1)",
                (ay_id, sem_num, f"Semester {sem_num}"),
            )
        sem5_id = conn.execute(
            "SELECT id FROM semesters WHERE academic_year_id = ? AND semester_number = 5",
            (ay_id,),
        ).fetchone()["id"]
        for sec in ("Section A", "Section B"):
            conn.execute(
                "INSERT OR IGNORE INTO sections (semester_id, name, capacity) VALUES (?, ?, 60)",
                (sem5_id, sec),
            )

        # Laboratories (editable placeholders — no fabricated equipment claims)
        for slug, name in DEFAULT_LABS:
            conn.execute(
                """
                INSERT OR IGNORE INTO laboratories (slug, name, introduction, equipment_json, software_json, experiments_json, outcomes_json, photo_url, is_placeholder)
                VALUES (?, ?, ?, ?, ?, ?, ?, '', 1)
                """,
                (
                    slug,
                    name,
                    f"[Editable Placeholder] Official overview for the {name} at VEMU Institute of Technology (update via Admin CMS).",
                    json.dumps(["[Editable Placeholder] Add verified workstation/hardware specifications."]),
                    json.dumps(["Python 3", "GCC / Java JDK", "[Editable Placeholder] Add verified installed toolchains."]),
                    json.dumps(["[Editable Placeholder] Add syllabus-aligned laboratory experiments."]),
                    json.dumps(["Hands-on proficiency aligned with B.Tech AI&ML curriculum outcomes."]),
                ),
            )

        # Question categories & sample placement bank
        cat_map: dict[str, int] = {}
        for cat_name, grp in MCQ_CATEGORIES:
            conn.execute(
                "INSERT OR IGNORE INTO question_categories (name, group_name) VALUES (?, ?)",
                (cat_name, grp),
            )
            cat_map[cat_name] = conn.execute(
                "SELECT id FROM question_categories WHERE name = ?", (cat_name,)
            ).fetchone()["id"]

        if test_content:
            _seed_sample_mcqs(conn, cat_map)
            _seed_sample_coding_problems(conn)

        # Explicit test fixtures. Never enabled by the application startup path;
        # only the automated test suite calls this.
        if test_accounts:
            admin_email = "superadmin@vemu.test"
            admin_password = "TestAdmin!2026"
            admin_name = "Super Admin"

            sec_a_id = conn.execute(
                "SELECT id FROM sections WHERE semester_id = ? AND name = 'Section A'", (sem5_id,)
            ).fetchone()["id"]

            def _ensure_user(email: str, name: str, pw: str, role: str) -> int:
                row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
                if row:
                    return row["id"]
                cur = conn.execute(
                    "INSERT INTO users (email, full_name, password_hash, role, is_active) VALUES (?, ?, ?, ?, 1)",
                    (email, name, hash_password(pw), role),
                )
                return cur.lastrowid

            _ensure_user(admin_email, admin_name, admin_password, "SUPER_ADMIN")
            hod_uid = _ensure_user("hod@vemu-aiml.local", "HOD — AI&ML (Placeholder)", "Hod@Vemu2026!", "HOD")
            fac_uid = _ensure_user("faculty@vemu-aiml.local", "Faculty Member (Placeholder)", "Faculty@Vemu2026!", "FACULTY")
            pc_uid = _ensure_user("placement@vemu-aiml.local", "Placement Coordinator (Placeholder)", "Place@Vemu2026!", "PLACEMENT_COORDINATOR")
            stu_uid = _ensure_user("student@vemu-aiml.local", "Demo Student (AI&ML)", "Student@Vemu2026!", "STUDENT")

            conn.execute(
                """
                INSERT OR IGNORE INTO faculty (user_id, employee_code, name, designation, qualifications, specialization, experience_years, email, is_placeholder, is_published)
                VALUES (?, 'VEMU-AIML-HOD', 'Head of Department (Editable Placeholder)', 'Professor & Head of Department', '[Update Qualification]', 'Artificial Intelligence & Machine Learning', 0, 'hod@vemu-aiml.local', 1, 1)
                """,
                (hod_uid,),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO faculty (user_id, employee_code, name, designation, qualifications, specialization, experience_years, email, is_placeholder, is_published)
                VALUES (?, 'VEMU-AIML-FAC1', 'Faculty Profile (Editable Placeholder)', 'Assistant Professor', '[Update Qualification]', 'Machine Learning & Data Science', 0, 'faculty@vemu-aiml.local', 1, 1)
                """,
                (fac_uid,),
            )
            fac_id = conn.execute("SELECT id FROM faculty WHERE user_id = ?", (fac_uid,)).fetchone()["id"]
            conn.execute(
                """
                INSERT OR IGNORE INTO faculty (user_id, employee_code, name, designation, qualifications, specialization, experience_years, email, is_placeholder, is_published)
                VALUES (?, 'VEMU-AIML-PC1', 'Placement Coordinator (Editable Placeholder)', 'Placement Coordinator', '[Update Qualification]', 'Placement Training & Algorithms', 0, 'placement@vemu-aiml.local', 1, 0)
                """,
                (pc_uid,),
            )

            conn.execute(
                """
                INSERT OR IGNORE INTO students (user_id, roll_number, department, section, academic_year_id, semester_id, section_id, batch_year, mentor_faculty_id)
                VALUES (?, '24AIML001', 'Artificial Intelligence and Machine Learning', 'Section A', ?, ?, ?, '2024-2028', ?)
                """,
                (stu_uid, ay_id, sem5_id, sec_a_id, fac_id),
            )
            conn.execute(
                "UPDATE users SET username = '24aiml001' WHERE id = ? AND (username IS NULL OR username = '')",
                (stu_uid,),
            )
            stu_id = conn.execute("SELECT id FROM students WHERE user_id = ?", (stu_uid,)).fetchone()["id"]

            for code, sname in [
                ("AIML501", "Machine Learning"),
                ("AIML502", "Deep Learning & Neural Networks"),
                ("AIML503", "Design and Analysis of Algorithms"),
            ]:
                conn.execute(
                    "INSERT OR IGNORE INTO subjects (code, name, semester_id, faculty_id, credits, subject_type) VALUES (?, ?, ?, ?, 3, 'Theory')",
                    (code, sname, sem5_id, fac_id),
                )
                sub_id = conn.execute("SELECT id FROM subjects WHERE code = ?", (code,)).fetchone()["id"]
                conn.execute(
                    "INSERT OR IGNORE INTO enrollments (student_id, subject_id, section_id) VALUES (?, ?, ?)",
                    (stu_id, sub_id, sec_a_id),
                )


if __name__ == "__main__":
    initialize_database()
    print("Database initialized successfully (clean baseline; no demo or sample records).")
