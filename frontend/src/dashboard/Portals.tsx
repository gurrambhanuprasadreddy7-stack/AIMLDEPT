import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { useAuth } from "../hooks/useAuth";
import { apiRequest, downloadProtectedFile } from "../services/api";
import { FadeInSection, StaggerGrid, StaggerItem } from "../components/MotionWrappers";
import { BarChart3, BookOpenCheck, CalendarCheck, ClipboardList, Download, GraduationCap, Trophy, Users } from "lucide-react";

const STAT_TONES = {
  navy: { chip: "bg-slate-100 text-navy", value: "text-navy" },
  blue: { chip: "bg-lightblue text-royal", value: "text-royal" },
  green: { chip: "bg-emerald-50 text-emerald-700", value: "text-emerald-700" },
  amber: { chip: "bg-amber-50 text-amber-700", value: "text-amber-700" },
  violet: { chip: "bg-violet-50 text-violet-700", value: "text-violet-700" }
};

const DashStat: React.FC<{
  label: string;
  value: React.ReactNode;
  icon: React.ReactNode;
  tone?: keyof typeof STAT_TONES;
}> = ({ label, value, icon, tone = "blue" }) => (
  <motion.div
    whileHover={{ y: -4 }}
    transition={{ type: "spring", stiffness: 320, damping: 24 }}
    className="group h-full rounded-2xl border border-line/80 bg-white p-5 shadow-sm transition-shadow duration-300 hover:shadow-university"
  >
    <div className="flex items-start justify-between gap-3">
      <div className="text-[11px] font-bold uppercase tracking-[0.12em] text-mutedtext">{label}</div>
      <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-transform duration-300 group-hover:rotate-6 group-hover:scale-110 ${STAT_TONES[tone].chip}`}>
        {icon}
      </span>
    </div>
    <div className={`mt-2 font-heading text-3xl font-bold ${STAT_TONES[tone].value}`}>{value}</div>
  </motion.div>
);

export const StudentDashboardHome: React.FC = () => {
  const { user } = useAuth();
  const [att, setAtt] = useState<any>(null);
  const [place, setPlace] = useState<any>(null);
  const [stuOverview, setStuOverview] = useState<any>(null);

  useEffect(() => {
    apiRequest("/attendance/student/me").then(setAtt).catch(() => {});
    apiRequest("/placements-analytics/student/me").then(setPlace).catch(() => {});
    apiRequest("/student/overview").then(setStuOverview).catch(() => {});
  }, []);

  const sp = stuOverview?.student || user?.student_profile || {};
  const subjects = stuOverview?.enrolled_subjects || [];
  return (
    <div className="space-y-6">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
        className="relative flex flex-wrap items-center justify-between gap-4 overflow-hidden rounded-2xl border border-white/10 bg-navy p-6 text-white shadow-university"
      >
        <div
          className="pointer-events-none absolute inset-0"
          aria-hidden="true"
          style={{ backgroundImage: "radial-gradient(circle at 92% 15%, rgba(22,119,255,0.38) 0%, rgba(22,119,255,0) 45%)" }}
        />
        <div className="aurora-blob -left-10 top-0 h-40 w-40 bg-royal/40" aria-hidden="true" />
        <div className="aurora-blob right-10 bottom-0 h-32 w-32 bg-sky-400/30" aria-hidden="true" style={{ animationDelay: "-6s" }} />
        <div className="relative">
          <div className="text-xs font-semibold uppercase text-blue-300">{sp.department || "AI&ML"}</div>
          <h2 className="font-heading text-2xl font-bold">{user?.full_name}</h2>
          <div className="mt-1 text-xs text-slate-300">Roll No: {sp.roll_number} • {sp.academic_year_label || "2026-2027"} • {sp.semester_label || "Semester"} ({sp.section_name || "Section"}) • Batch: {sp.batch_year || "—"}</div>
        </div>
        <div className="relative flex gap-2">
          <Link to="/student/mcq-exams" className="btn-primary">Take MCQ Test</Link>
          <Link to="/student/coding-exams" className="inline-flex items-center rounded-lg border border-white/30 px-4 py-2 text-xs font-semibold text-white transition hover:bg-white hover:text-navy">Coding IDE</Link>
        </div>
      </motion.div>

      <StaggerGrid className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StaggerItem><DashStat label="Attendance" value={`${att?.summary?.attendance_percentage ?? 0}%`} icon={<CalendarCheck className="h-4 w-4" />} tone="blue" /></StaggerItem>
        <StaggerItem><DashStat label="Available Tests" value={place?.available_tests?.length ?? 0} icon={<ClipboardList className="h-4 w-4" />} tone="navy" /></StaggerItem>
        <StaggerItem><DashStat label="Best Placement Score" value={`${place?.best_score_percentage ?? 0}%`} icon={<Trophy className="h-4 w-4" />} tone="green" /></StaggerItem>
        <StaggerItem><DashStat label="Average Score" value={`${place?.average_score_percentage ?? 0}%`} icon={<BarChart3 className="h-4 w-4" />} tone="amber" /></StaggerItem>
      </StaggerGrid>


      <FadeInSection className="card-university">
        <div className="flex items-center justify-between">
          <h3 className="font-heading text-base font-bold text-navy">My College Subjects &amp; Mentor</h3>
          <Link to="/student/profile" className="text-xs font-semibold text-royal hover:underline">Full College Profile →</Link>
        </div>
        <div className="mt-2 text-xs text-mutedtext">Mentor: <strong className="text-navy">{sp.mentor_name || "Assigned by Department"}</strong></div>
        <div className="mt-3 grid gap-2 sm:grid-cols-3">
          {subjects.map((sub: any) => (
            <div key={sub.id} className="rounded-lg bg-bggray p-3 text-xs transition-all duration-300 hover:-translate-y-0.5 hover:bg-lightblue/60 hover:shadow-sm">
              <div className="font-mono font-bold text-royal">{sub.code}</div>
              <div className="font-semibold text-navy">{sub.name}</div>
              <div className="text-mutedtext">{sub.faculty_name || "Faculty TBA"}</div>
            </div>
          ))}
        </div>
      </FadeInSection>

      <StaggerGrid className="grid gap-6 lg:grid-cols-2">
        <StaggerItem>
          <div className="card-university h-full">
            <h3 className="font-heading text-base font-bold text-navy">Skill &amp; Category Performance</h3>
            <div className="mt-4 space-y-3">
              {(place?.category_performance || []).length === 0 ? (
                <p className="text-sm text-mutedtext">Complete placement tests to see live skill analytics and weak-area recommendations.</p>
              ) : (
                place.category_performance.map((c: any, index: number) => (
                  <div key={c.category}>
                    <div className="flex justify-between text-xs font-semibold"><span>{c.category}</span><span>{c.accuracy}%</span></div>
                    <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
                      <motion.div
                        initial={{ width: 0 }}
                        whileInView={{ width: `${c.accuracy}%` }}
                        viewport={{ once: true }}
                        transition={{ duration: 0.9, delay: index * 0.08, ease: [0.22, 1, 0.36, 1] }}
                        className="h-2 rounded-full bg-gradient-to-r from-royal to-sky-400"
                      />
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </StaggerItem>
        <StaggerItem>
          <div className="card-university h-full">
            <h3 className="font-heading text-base font-bold text-navy">Weak Areas &amp; Coding Readiness</h3>
            <div className="mt-3 text-sm text-mutedtext">
              Weak Areas: {(place?.weak_areas || []).length > 0 ? place.weak_areas.join(", ") : "No weak areas flagged yet."}
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2 text-center text-xs">
              {(["c", "python", "java"] as const).map((lang) => (
                <div key={lang} className="rounded-lg bg-bggray p-3 transition-all duration-300 hover:-translate-y-0.5 hover:bg-lightblue/60">
                  <div className="font-bold uppercase text-navy">{lang}</div>
                  <div className="mt-1 text-mutedtext">
                    {place?.coding_language_performance?.[lang]?.accepted ?? 0}/{place?.coding_language_performance?.[lang]?.submissions ?? 0} AC
                  </div>
                </div>
              ))}
            </div>
          </div>
        </StaggerItem>
      </StaggerGrid>
    </div>
  );
};

export const StudentResultsView: React.FC = () => {
  const [results, setResults] = useState<any[]>([]);
  const [subs, setSubs] = useState<any[]>([]);
  useEffect(() => {
    apiRequest("/examinations/results/me").then((d) => setResults(d.results || [])).catch(() => {});
    apiRequest("/coding/submissions/me").then((d) => setSubs(d.submissions || [])).catch(() => {});
  }, []);
  return (
    <div className="space-y-6">
      <FadeInSection className="card-university">
        <h2 className="font-heading text-lg font-bold text-navy">Examination Results</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-bggray text-xs uppercase text-mutedtext">
              <tr><th className="p-3">Exam</th><th className="p-3">Mode</th><th className="p-3">MCQ</th><th className="p-3">Coding</th><th className="p-3">Total</th><th className="p-3">%</th><th className="p-3">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {results.map((r) => (
                <tr key={r.id}>
                  <td className="p-3 font-semibold">{r.exam_title}</td>
                  <td className="p-3">{r.exam_mode}</td>
                  <td className="p-3">{r.mcq_score}</td>
                  <td className="p-3">{r.coding_score}</td>
                  <td className="p-3">{r.total_score}/{r.max_score}</td>
                  <td className="p-3 font-bold">{r.percentage}%</td>
                  <td className="p-3 font-semibold">{r.passed ? "PASS" : "FAIL"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </FadeInSection>

      <FadeInSection delay={0.08} className="card-university">
        <h2 className="font-heading text-lg font-bold text-navy">Coding Submission History</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-bggray text-xs uppercase text-mutedtext">
              <tr><th className="p-3">Problem</th><th className="p-3">Lang</th><th className="p-3">Verdict</th><th className="p-3">Cases</th><th className="p-3">Marks</th><th className="p-3">Time</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {subs.map((s) => (
                <tr key={s.id}>
                  <td className="p-3 font-semibold">{s.problem_title}</td>
                  <td className="p-3 uppercase">{s.language}</td>
                  <td className="p-3 font-semibold">{s.status}</td>
                  <td className="p-3">{s.passed_cases}/{s.total_cases}</td>
                  <td className="p-3">{s.marks_obtained}/{s.max_marks}</td>
                  <td className="p-3">{s.execution_time_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </FadeInSection>
    </div>
  );
};

export const HodAndAdminOverview: React.FC = () => {
  const [overview, setOverview] = useState<any>(null);
  const [placementStats, setPlacementStats] = useState<any>(null);
  const [annForm, setAnnForm] = useState({ title: "", body: "", audience: "ALL", is_important: true, expires_at: "" });
  const [examForm, setExamForm] = useState({ title: "VEMU AI&ML Placement Mock Test", exam_mode: "MCQ", question_count: 25, duration_minutes: 30, total_marks: 25, question_paper_id: "" });
  const [questionPapers, setQuestionPapers] = useState<any[]>([]);
  const [qpForm, setQpForm] = useState({ title: "Mid-Term / Placement Question Paper", subject_code: "AIML501", exam_mode: "MCQ", question_count: 25, total_marks: 25 });
  const [msg, setMsg] = useState("");

  useEffect(() => {
    apiRequest("/admin/dashboard").then(setOverview).catch(() => {});
    apiRequest("/placements-analytics/department").then(setPlacementStats).catch(() => {});
    apiRequest("/examinations/question-papers").then((d) => setQuestionPapers(d.question_papers || [])).catch(() => {});
  }, []);

  const publishAnnouncement = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/admin/announcements", { method: "POST", body: JSON.stringify(annForm) });
    setMsg("Announcement published.");
    setAnnForm({ title: "", body: "", audience: "ALL", is_important: true, expires_at: "" });
  };


  const createQuestionPaper = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/examinations/question-papers", { method: "POST", body: JSON.stringify(qpForm) });
      setMsg("HOD Question Paper prepared and approved for faculty scheduling.");
      apiRequest("/examinations/question-papers").then((d) => setQuestionPapers(d.question_papers || [])).catch(() => {});
    } catch (err: any) {
      setMsg(`Error: ${err.message}`);
    }
  };

  const createExam = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const now = new Date().toISOString();
      const end = new Date(Date.now() + 7 * 86400000).toISOString();
      await apiRequest("/examinations/exams", {
        method: "POST",
        body: JSON.stringify({ ...examForm, question_paper_id: examForm.question_paper_id ? Number(examForm.question_paper_id) : null, start_time: now, end_time: end, publish_immediately: true })
      });
      setMsg("Examination created and published.");
    } catch (err: any) {
      setMsg(`Validation Error: ${err.message}`);
    }
  };

  const o = overview?.overview || {};
  return (
    <div className="space-y-6">
      <StaggerGrid className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StaggerItem><DashStat label="Total Students" value={o.total_students ?? 0} icon={<Users className="h-4 w-4" />} tone="navy" /></StaggerItem>
        <StaggerItem><DashStat label="Total Faculty" value={o.total_faculty ?? 0} icon={<GraduationCap className="h-4 w-4" />} tone="blue" /></StaggerItem>
        <StaggerItem><DashStat label="Examinations" value={o.total_exams ?? 0} icon={<BookOpenCheck className="h-4 w-4" />} tone="violet" /></StaggerItem>
        <StaggerItem><DashStat label="Attendance Sessions" value={o.total_attendance_sessions ?? 0} icon={<CalendarCheck className="h-4 w-4" />} tone="green" /></StaggerItem>
      </StaggerGrid>

      {msg && <div className="rounded-lg bg-lightblue px-4 py-2.5 text-sm font-semibold text-navy">{msg}</div>}


      <FadeInSection>
        <form onSubmit={createQuestionPaper} className="card-university space-y-3">
          <h3 className="font-heading text-base font-bold text-navy">HOD Question Paper Desk — Prepare &amp; Approve Paper ({questionPapers.length})</h3>
          <div className="grid gap-2 sm:grid-cols-4">
            <input required value={qpForm.title} onChange={(e) => setQpForm({ ...qpForm, title: e.target.value })} placeholder="Question Paper Title" className="sm:col-span-2 rounded-lg border px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
            <input value={qpForm.subject_code} onChange={(e) => setQpForm({ ...qpForm, subject_code: e.target.value })} placeholder="Subject Code" className="rounded-lg border px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
            <select value={qpForm.question_count} onChange={(e) => setQpForm({ ...qpForm, question_count: Number(e.target.value), total_marks: Number(e.target.value) })} className="rounded-lg border px-3 py-2 text-sm">
              {[25, 30, 40, 50, 60, 75, 100].map((c) => <option key={c} value={c}>{c} Questions</option>)}
            </select>
          </div>
          <button type="submit" className="btn-navy !text-xs">Issue HOD Question Paper</button>
        </form>
      </FadeInSection>

      <StaggerGrid className="grid gap-6 lg:grid-cols-2">
        <StaggerItem>
          <form onSubmit={createExam} className="card-university h-full space-y-3">
            <h3 className="font-heading text-base font-bold text-navy">Schedule Configurable Placement Exam (25–100 Qs)</h3>
            <input value={examForm.title} onChange={(e) => setExamForm({ ...examForm, title: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Exam Title" />
            <select value={examForm.question_paper_id} onChange={(e) => setExamForm({ ...examForm, question_paper_id: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="">-- Optional: Use HOD Approved Question Paper --</option>
              {questionPapers.map((qp) => <option key={qp.id} value={qp.id}>{qp.title} ({qp.subject_code} • {qp.total_questions} Qs)</option>)}
            </select>
            <div className="grid grid-cols-3 gap-2">
              <select value={examForm.question_count} onChange={(e) => setExamForm({ ...examForm, question_count: Number(e.target.value), total_marks: Number(e.target.value) })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
                {[25, 30, 40, 50, 60, 75, 100].map((c) => <option key={c} value={c}>{c} Questions</option>)}
              </select>
              <input type="number" value={examForm.duration_minutes} onChange={(e) => setExamForm({ ...examForm, duration_minutes: Number(e.target.value) })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Duration (mins)" />
              <button type="submit" className="btn-primary !text-xs">Publish Exam</button>
            </div>
          </form>
        </StaggerItem>

        <StaggerItem>
          <form onSubmit={publishAnnouncement} className="card-university h-full space-y-3">
            <h3 className="font-heading text-base font-bold text-navy">Publish Department Announcement</h3>
            <input required value={annForm.title} onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Announcement Title" />
            <textarea required rows={2} value={annForm.body} onChange={(e) => setAnnForm({ ...annForm, body: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Details..." />
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <label className="inline-flex items-center gap-1.5 font-medium"><input type="checkbox" checked={annForm.is_important} onChange={(e) => setAnnForm({ ...annForm, is_important: e.target.checked })} /> Scroll at Bottom (Important)</label>
              <input type="datetime-local" value={annForm.expires_at} onChange={(e) => setAnnForm({ ...annForm, expires_at: e.target.value })} className="rounded border px-2 py-1 text-xs" title="Stop scrolling after date" />
            </div>
            <button type="submit" className="btn-navy !text-xs">Publish Notice</button>
          </form>
        </StaggerItem>
      </StaggerGrid>

      <FadeInSection className="card-university flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="font-heading text-base font-bold text-navy">Placement Assessment Reports</h3>
          <p className="text-xs text-mutedtext">Evaluated Attempts: {placementStats?.total_attempts ?? 0} • Pass Rate: {placementStats?.pass_rate_percentage ?? 0}%</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => downloadProtectedFile("/placements-analytics/department/export?format=xlsx", "vemu_aiml_placements.xlsx")} className="btn-outline !text-xs"><Download className="h-3.5 w-3.5" /> Excel</button>
          <button onClick={() => downloadProtectedFile("/placements-analytics/department/export?format=pdf", "vemu_aiml_placements.pdf")} className="btn-navy !text-xs"><Download className="h-3.5 w-3.5" /> PDF</button>
        </div>
      </FadeInSection>
    </div>
  );
};
