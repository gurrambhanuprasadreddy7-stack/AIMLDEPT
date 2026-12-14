import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { apiRequest, downloadProtectedFile } from "../services/api";
import { Download } from "lucide-react";

export const StudentAttendanceView: React.FC = () => {
  const [data, setData] = useState<any>(null);
  useEffect(() => { apiRequest("/attendance/student/me").then(setData).catch(() => {}); }, []);
  if (!data) return <div className="text-sm text-mutedtext">Loading attendance records...</div>;
  const s = data.summary;
  const badgeColor = s.alert_status === "CRITICAL" ? "bg-red-100 text-red-700" : s.alert_status === "WARNING" ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-700";

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="card-university"><div className="text-xs text-mutedtext">Working Days</div><div className="mt-1 text-2xl font-bold text-navy">{s.total_working_days}</div></div>
        <div className="card-university"><div className="text-xs text-mutedtext">Classes Conducted</div><div className="mt-1 text-2xl font-bold text-navy">{s.classes_conducted}</div></div>
        <div className="card-university"><div className="text-xs text-mutedtext">Attended (incl. OD)</div><div className="mt-1 text-2xl font-bold text-emerald-700">{s.classes_attended}</div></div>
        <div className="card-university"><div className="text-xs text-mutedtext">Absent</div><div className="mt-1 text-2xl font-bold text-red-600">{s.classes_absent}</div></div>
        <div className="card-university">
          <div className="text-xs text-mutedtext">Attendance %</div>
          <div className="mt-1 flex items-center gap-2">
            <span className="text-2xl font-bold text-navy">{s.attendance_percentage}%</span>
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${badgeColor}`}>{s.alert_status}</span>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-bggray">
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${Math.max(0, Math.min(100, Number(s.attendance_percentage) || 0))}%` }}
              transition={{ duration: 1, ease: [0.22, 1, 0.36, 1] }}
              className={`h-1.5 rounded-full ${s.alert_status === "CRITICAL" ? "bg-red-500" : s.alert_status === "WARNING" ? "bg-amber-500" : "bg-emerald-500"}`}
            />
          </div>
        </div>
      </div>

      {s.classes_conducted === 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-800">
          Attendance has not been released by your Faculty or HOD yet.
        </div>
      )}
      <div className="card-university">
        <h2 className="font-heading text-base font-bold text-navy">Subject-Wise Attendance</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-bggray text-xs uppercase text-mutedtext">
              <tr><th className="p-3">Subject</th><th className="p-3">Conducted</th><th className="p-3">Attended</th><th className="p-3">Absent</th><th className="p-3">%</th><th className="p-3">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.subject_wise || []).map((row: any) => (
                <tr key={row.subject_code}>
                  <td className="p-3 font-medium">{row.subject_code} — {row.subject_name}</td>
                  <td className="p-3">{row.conducted}</td>
                  <td className="p-3">{row.attended}</td>
                  <td className="p-3">{row.absent}</td>
                  <td className="p-3 font-bold">
                    <div className="flex items-center gap-2">
                      <span className="w-10 tabular-nums">{row.percentage}%</span>
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-bggray">
                        <motion.div
                          initial={{ width: 0 }}
                          whileInView={{ width: `${Math.max(0, Math.min(100, Number(row.percentage) || 0))}%` }}
                          viewport={{ once: true }}
                          transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
                          className={`h-1.5 rounded-full ${Number(row.percentage) < 75 ? "bg-amber-500" : "bg-emerald-500"}`}
                        />
                      </div>
                    </div>
                  </td>
                  <td className="p-3 text-xs font-semibold">{row.alert}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export const FacultyAttendanceMarker: React.FC = () => {
  const [meta, setMeta] = useState<any>({ academic_years: [], semesters: [], sections: [], subjects: [] });
  const [form, setForm] = useState({ academic_year_id: "", semester_id: "", section_id: "", subject_id: "", session_date: new Date().toISOString().slice(0, 10), period_number: 1, topic_covered: "" });
  const [students, setStudents] = useState<any[]>([]);
  const [marks, setMarks] = useState<Record<number, "PRESENT" | "ABSENT" | "ON_DUTY">>({});
  const [msg, setMsg] = useState("");

  useEffect(() => {
    apiRequest("/attendance/meta").then((d) => {
      setMeta(d);
      setForm((prev) => ({
        ...prev,
        academic_year_id: d.academic_years[0]?.id || "",
        semester_id: d.semesters[4]?.id || d.semesters[0]?.id || "",
        section_id: d.sections[0]?.id || "",
        subject_id: d.subjects[0]?.id || ""
      }));
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (!form.section_id) return;
    apiRequest(`/attendance/section-students?section_id=${form.section_id}`).then((d) => {
      setStudents(d.students || []);
      const init: Record<number, "PRESENT" | "ABSENT" | "ON_DUTY"> = {};
      (d.students || []).forEach((s: any) => { init[s.id] = "PRESENT"; });
      setMarks(init);
    }).catch(() => {});
  }, [form.section_id]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("Saving...");
    try {
      const res = await apiRequest("/attendance/sessions", {
        method: "POST",
        body: JSON.stringify({
          academic_year_id: Number(form.academic_year_id),
          semester_id: Number(form.semester_id),
          section_id: Number(form.section_id),
          subject_id: Number(form.subject_id),
          session_date: form.session_date,
          period_number: Number(form.period_number),
          topic_covered: form.topic_covered,
          records: students.map((s) => ({ student_id: s.id, status: marks[s.id] || "PRESENT", remarks: "" }))
        })
      });
      setMsg(res.message);
    } catch (err: any) {
      setMsg(`Error: ${err.message}`);
    }
  };

  return (
    <form onSubmit={submit} className="card-university space-y-5">
      <h2 className="font-heading text-lg font-bold text-navy">Mark Class Attendance</h2>
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <select value={form.academic_year_id} onChange={(e) => setForm({ ...form, academic_year_id: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {meta.academic_years.map((y: any) => <option key={y.id} value={y.id}>{y.label}</option>)}
        </select>
        <select value={form.semester_id} onChange={(e) => setForm({ ...form, semester_id: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {meta.semesters.map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </select>
        <select value={form.section_id} onChange={(e) => setForm({ ...form, section_id: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {meta.sections.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <select value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {meta.subjects.map((s: any) => <option key={s.id} value={s.id}>{s.code} - {s.name}</option>)}
        </select>
        <input type="date" value={form.session_date} onChange={(e) => setForm({ ...form, session_date: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        <select value={form.period_number} onChange={(e) => setForm({ ...form, period_number: Number(e.target.value) })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((p) => <option key={p} value={p}>Period {p}</option>)}
        </select>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-bggray text-xs uppercase text-mutedtext">
            <tr><th className="p-3">Roll Number</th><th className="p-3">Student Name</th><th className="p-3">Status</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {students.map((st) => (
              <tr key={st.id}>
                <td className="p-3 font-mono font-semibold">{st.roll_number}</td>
                <td className="p-3">{st.full_name}</td>
                <td className="p-3 flex gap-2">
                  {(["PRESENT", "ABSENT", "ON_DUTY"] as const).map((status) => (
                    <button
                      key={status}
                      type="button"
                      onClick={() => setMarks({ ...marks, [st.id]: status })}
                      className={`rounded-md px-3 py-1 text-xs font-semibold ${
                        marks[st.id] === status
                          ? status === "PRESENT" ? "bg-emerald-600 text-white" : status === "ABSENT" ? "bg-red-600 text-white" : "bg-royal text-white"
                          : "border border-slate-300 bg-white text-darktext"
                      }`}
                    >
                      {status.replace("_", " ")}
                    </button>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="btn-primary">Submit Attendance (Private to Faculty/HOD)</button>
        <button
          type="button"
          onClick={async () => {
            const res = await apiRequest("/attendance/release", { method: "POST", body: JSON.stringify({ section_id: Number(form.section_id), subject_id: Number(form.subject_id), is_released: true }) });
            setMsg(`Released ${res.updated_sessions} session(s) to Student Logins.`);
          }}
          className="btn-navy"
        >
          Release Attendance to Students
        </button>
        {msg && <span className="text-sm font-medium text-royal">{msg}</span>}
      </div>
    </form>
  );
};

export const AttendanceReportsPanel: React.FC = () => {
  const [report, setReport] = useState<any>(null);
  const [shortageOnly, setShortageOnly] = useState(false);

  useEffect(() => {
    apiRequest(`/attendance/reports?shortage_only=${shortageOnly}`).then(setReport).catch(() => {});
  }, [shortageOnly]);

  return (
    <div className="card-university space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-heading text-lg font-bold text-navy">Department Attendance Analytics &amp; Exports</h2>
          <p className="text-xs text-mutedtext">Thresholds: Warning &lt; {report?.thresholds?.warning ?? 75}% | Critical &lt; {report?.thresholds?.critical ?? 65}%</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="flex items-center gap-2 text-xs font-medium">
            <input type="checkbox" checked={shortageOnly} onChange={(e) => setShortageOnly(e.target.checked)} /> Shortage List Only
          </label>
          <button onClick={() => downloadProtectedFile(`/attendance/reports/export?format=xlsx&shortage_only=${shortageOnly}`, "vemu_aiml_attendance.xlsx")} className="btn-outline !py-1.5 !px-3 !text-xs">
            <Download className="h-3.5 w-3.5" /> Export Excel
          </button>
          <button onClick={() => downloadProtectedFile(`/attendance/reports/export?format=pdf&shortage_only=${shortageOnly}`, "vemu_aiml_attendance.pdf")} className="btn-navy !py-1.5 !px-3 !text-xs">
            <Download className="h-3.5 w-3.5" /> Export PDF
          </button>
          <button
            type="button"
            onClick={() => apiRequest("/attendance/release", { method: "POST", body: JSON.stringify({ is_released: true }) }).then(() => alert("Attendance released to all student logins."))}
            className="btn-primary !py-1.5 !px-3 !text-xs"
          >
            Release to Students
          </button>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-bggray text-xs uppercase text-mutedtext">
            <tr><th className="p-3">Roll No</th><th className="p-3">Student</th><th className="p-3">Section</th><th className="p-3">Attended / Conducted</th><th className="p-3">%</th><th className="p-3">Status</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {(report?.students || []).map((r: any) => (
              <tr key={r.roll_number}>
                <td className="p-3 font-mono font-semibold">{r.roll_number}</td>
                <td className="p-3">{r.student_name}</td>
                <td className="p-3">{r.section}</td>
                <td className="p-3">{r.attended} / {r.conducted}</td>
                <td className="p-3 font-bold">{r.percentage}%</td>
                <td className="p-3 text-xs font-semibold">{r.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
