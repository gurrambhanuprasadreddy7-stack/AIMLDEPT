import React, { useEffect, useState } from "react";
import { Bell, BookOpen, Calendar, Download, FileText, GraduationCap, User } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { API_BASE, apiRequest, downloadProtectedFile } from "../services/api";
import { FadeInSection, StaggerGrid, StaggerItem } from "../components/MotionWrappers";

export const StudentProfilePage: React.FC = () => {
  const { user, changePassword } = useAuth();
  const [overview, setOverview] = useState<any>(null);
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState("");

  useEffect(() => {
    apiRequest("/student/overview").then(setOverview).catch(() => {});
  }, []);

  const d = overview?.student || {};
  const subjects = overview?.enrolled_subjects || [];

  const submitPasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await changePassword(pwForm.current_password, pwForm.new_password);
      setMsg("Password changed successfully.");
      setPwForm({ current_password: "", new_password: "" });
    } catch (err: any) {
      setMsg(`Error: ${err.message}`);
    }
  };

  return (
    <div className="space-y-6">
      <StaggerGrid className="grid gap-6 lg:grid-cols-2">
        <StaggerItem>
          <div className="card-university h-full space-y-4">
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-lightblue text-royal">
                <User className="h-6 w-6" />
              </div>
              <div>
                <h2 className="font-heading text-lg font-bold text-navy">{d.full_name || user?.full_name}</h2>
                <p className="text-xs text-mutedtext">{d.email || user?.email}</p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3 pt-3 text-sm border-t border-slate-100">
              <div><span className="text-xs text-mutedtext block">Roll / Hall Ticket No.</span><strong className="font-mono text-navy">{d.roll_number || "—"}</strong></div>
              <div><span className="text-xs text-mutedtext block">Program &amp; Branch</span><strong>B.Tech — {d.department || "AI&ML"}</strong></div>
              <div><span className="text-xs text-mutedtext block">Academic Year</span><strong>{d.academic_year_label || "—"}</strong></div>
              <div><span className="text-xs text-mutedtext block">Semester &amp; Section</span><strong>{d.semester_label || "—"} • {d.section_name || "—"}</strong></div>
              <div><span className="text-xs text-mutedtext block">Batch</span><strong>{d.batch_year || "—"}</strong></div>
              <div><span className="text-xs text-mutedtext block">Current CGPA</span><strong>{d.cgpa ?? "—"}</strong></div>
              <div className="col-span-2">
                <span className="text-xs text-mutedtext block">Faculty Mentor / Class Advisor</span>
                <strong>{d.mentor_name || "Assigned by Department"}</strong>
                {d.mentor_email && <span className="ml-2 text-xs text-royal">({d.mentor_email})</span>}
              </div>
            </div>
          </div>
        </StaggerItem>

        <StaggerItem>
          <form onSubmit={submitPasswordChange} className="card-university h-full space-y-4">
            <h3 className="font-heading text-base font-bold text-navy">Account Security &amp; Password</h3>
            <input type="password" required autoComplete="current-password" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} placeholder="Current Password" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
            <input type="password" required minLength={8} autoComplete="new-password" value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} placeholder="New Password (min 8 chars)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
            <p className="text-[11px] leading-4 text-mutedtext">Use at least 8 characters with uppercase, lowercase, and a digit.</p>
            <button type="submit" className="btn-primary">Update Password</button>
            {msg && <div className="text-xs font-semibold text-royal">{msg}</div>}
          </form>
        </StaggerItem>
      </StaggerGrid>

      {/* Enrolled Subjects Table */}
      <FadeInSection className="card-university">
        <div className="flex items-center gap-2 font-heading text-base font-bold text-navy">
          <BookOpen className="h-5 w-5 text-royal" /> Enrolled Subjects &amp; Faculty ({d.semester_label || "Current Semester"})
        </div>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-bggray text-xs uppercase text-mutedtext">
              <tr><th className="p-3">Code</th><th className="p-3">Subject Name</th><th className="p-3">Type</th><th className="p-3">Credits</th><th className="p-3">Faculty</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {subjects.length === 0 ? (
                <tr><td colSpan={5} className="p-4 text-mutedtext">No subjects enrolled yet.</td></tr>
              ) : (
                subjects.map((sub: any) => (
                  <tr key={sub.id} className="transition-colors hover:bg-lightblue/40">
                    <td className="p-3 font-mono font-semibold text-navy">{sub.code}</td>
                    <td className="p-3 font-medium">{sub.name}</td>
                    <td className="p-3">{sub.subject_type}</td>
                    <td className="p-3">{sub.credits}</td>
                    <td className="p-3 text-xs text-mutedtext">{sub.faculty_name || "TBA"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </FadeInSection>
    </div>
  );
};

export const StudentAcademicResourcesPage: React.FC = () => {
  const [docs, setDocs] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const load = () => {
    apiRequest(`/public/academics${q ? `?q=${encodeURIComponent(q)}` : ""}`).then((d) => setDocs(d.documents || [])).catch(() => {});
  };
  useEffect(() => { load(); }, []);

  return (
    <FadeInSection className="card-university space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <GraduationCap className="h-5 w-5 text-royal" />
          <h2 className="font-heading text-lg font-bold text-navy">College Timetable, Syllabus, Lab Manuals &amp; Question Papers</h2>
        </div>
        <div className="flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search PDFs..." className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
          <button onClick={load} className="btn-primary !py-1.5">Search</button>
        </div>
      </div>
      <div className="divide-y divide-slate-100">
        {docs.length === 0 ? <p className="py-4 text-sm text-mutedtext">No academic documents published yet.</p> : docs.map((d) => (
          <div key={d.id} className="flex items-center justify-between py-3 transition-colors hover:bg-lightblue/30">
            <div className="flex items-center gap-3">
              <FileText className="h-5 w-5 text-royal" />
              <div>
                <div className="text-sm font-semibold text-darktext">{d.title}</div>
                <div className="text-xs text-mutedtext">{d.category} • {d.subject_code || "General"} {d.semester_number ? `• Sem ${d.semester_number}` : ""}</div>
              </div>
            </div>
            <a href={`${API_BASE}/public/documents/${d.id}/download`} className="btn-outline !py-1.5 !px-3 !text-xs">
              <Download className="h-3.5 w-3.5" /> PDF
            </a>
          </div>
        ))}
      </div>
    </FadeInSection>
  );
};

export const StudentNotificationsPage: React.FC = () => {
  const [items, setItems] = useState<any[]>([]);
  useEffect(() => { apiRequest("/admin/notifications/me").then((d) => setItems(d.notifications || [])).catch(() => {}); }, []);
  return (
    <FadeInSection className="card-university space-y-4">
      <div className="flex items-center gap-2 font-heading text-lg font-bold text-navy">
        <Bell className="h-5 w-5 text-royal" /> College &amp; Department Notifications
      </div>
      <div className="divide-y divide-slate-100">
        {items.length === 0 ? <p className="py-4 text-sm text-mutedtext">No notifications at this time.</p> : items.map((n) => (
          <div key={n.id} className="py-3 transition-colors hover:bg-lightblue/30">
            <div className="flex items-center gap-2 text-sm font-semibold text-navy">
              <Calendar className="h-4 w-4 text-royal" /> {n.title}
            </div>
            <p className="mt-1 text-xs text-mutedtext">{n.body}</p>
          </div>
        ))}
      </div>
    </FadeInSection>
  );
};


export const StudentExtraModulesPage: React.FC = () => {
  const [odList, setOdList] = useState<any[]>([]);
  const [certs, setCerts] = useState<any[]>([]);
  const [assignments, setAssignments] = useState<any[]>([]);
  const [leaders, setLeaders] = useState<any[]>([]);
  const [odForm, setOdForm] = useState({ request_type: "ON_DUTY", from_date: "", to_date: "", reason: "" });
  const [certForm, setCertForm] = useState({ title: "", issuer: "", issue_date: "", credential_url: "" });
  const [msg, setMsg] = useState("");

  const loadAll = () => {
    apiRequest("/attendance/leave-od").then((d) => setOdList(d.requests || [])).catch(() => {});
    apiRequest("/student/certificates").then((d) => setCerts(d.certificates || [])).catch(() => {});
    apiRequest("/academics-ext/assignments").then((d) => setAssignments(d.assignments || [])).catch(() => {});
    apiRequest("/placements-analytics/leaderboard").then((d) => setLeaders(d.leaderboard || [])).catch(() => {});
  };
  useEffect(() => { loadAll(); }, []);

  const submitOd = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/attendance/leave-od", { method: "POST", body: JSON.stringify(odForm) });
    setMsg("Leave / On-Duty request submitted.");
    setOdForm({ request_type: "ON_DUTY", from_date: "", to_date: "", reason: "" });
    loadAll();
  };

  const submitCert = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/student/certificates", { method: "POST", body: JSON.stringify(certForm) });
    setMsg("Certificate added for mentor verification.");
    setCertForm({ title: "", issuer: "", issue_date: "", credential_url: "" });
    loadAll();
  };

  return (
    <div className="space-y-6">
      {msg && <div className="rounded-lg bg-lightblue px-4 py-2 text-sm font-semibold text-navy">{msg}</div>}

      {/* Placement Resume PDF + Certificate Vault */}
      <StaggerGrid className="grid gap-6 lg:grid-cols-2">
        <StaggerItem>
          <form onSubmit={submitCert} className="card-university h-full space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-heading text-base font-bold text-navy">Certificate Vault</h3>
              <a href={`${API_BASE}/student/resume/pdf`} onClick={(e) => { e.preventDefault(); downloadProtectedFile("/student/resume/pdf", "VEMU_Placement_Resume.pdf").catch((err: unknown) => setMsg(`Error: ${(err as Error).message}`)); }} className="btn-navy !py-1.5 !px-3 !text-xs">
                <Download className="h-3.5 w-3.5" /> Export Placement Resume PDF
              </a>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <input required value={certForm.title} onChange={(e) => setCertForm({ ...certForm, title: e.target.value })} placeholder="Certificate Title" className="rounded-lg border px-3 py-2 text-sm" />
              <input required value={certForm.issuer} onChange={(e) => setCertForm({ ...certForm, issuer: e.target.value })} placeholder="Issuer (NPTEL, AWS, etc.)" className="rounded-lg border px-3 py-2 text-sm" />
              <input value={certForm.issue_date} onChange={(e) => setCertForm({ ...certForm, issue_date: e.target.value })} placeholder="Date (YYYY-MM)" className="rounded-lg border px-3 py-2 text-sm" />
              <input value={certForm.credential_url} onChange={(e) => setCertForm({ ...certForm, credential_url: e.target.value })} placeholder="Credential URL" className="rounded-lg border px-3 py-2 text-sm" />
            </div>
            <button type="submit" className="btn-primary !text-xs">Add Certificate</button>
            <div className="divide-y divide-slate-100 text-xs pt-2">
              {certs.map((c) => (
                <div key={c.id} className="flex justify-between py-1.5">
                  <span><strong>{c.title}</strong> ({c.issuer})</span>
                  <span className="font-semibold text-royal">{c.verification_status}</span>
                </div>
              ))}
            </div>
          </form>
        </StaggerItem>

        {/* Online Leave / OD Application */}
        <StaggerItem>
          <form onSubmit={submitOd} className="card-university h-full space-y-3">
            <h3 className="font-heading text-base font-bold text-navy">Apply for On-Duty (OD) / Leave</h3>
            <div className="grid grid-cols-3 gap-2">
              <select value={odForm.request_type} onChange={(e) => setOdForm({ ...odForm, request_type: e.target.value })} className="rounded-lg border px-3 py-2 text-sm">
                <option value="ON_DUTY">On Duty (Hackathon/Event)</option>
                <option value="MEDICAL_LEAVE">Medical Leave</option>
                <option value="OTHER">Other</option>
              </select>
              <input required type="date" value={odForm.from_date} onChange={(e) => setOdForm({ ...odForm, from_date: e.target.value })} className="rounded-lg border px-3 py-2 text-sm" />
              <input required type="date" value={odForm.to_date} onChange={(e) => setOdForm({ ...odForm, to_date: e.target.value })} className="rounded-lg border px-3 py-2 text-sm" />
            </div>
            <input required value={odForm.reason} onChange={(e) => setOdForm({ ...odForm, reason: e.target.value })} placeholder="Reason & Event Details" className="w-full rounded-lg border px-3 py-2 text-sm" />
            <button type="submit" className="btn-primary !text-xs">Submit Request</button>
            <div className="divide-y divide-slate-100 text-xs pt-2">
              {odList.map((r) => (
                <div key={r.id} className="flex justify-between py-1.5">
                  <span>{r.request_type} ({r.from_date} to {r.to_date})</span>
                  <span className="font-semibold text-navy">{r.status}</span>
                </div>
              ))}
            </div>
          </form>
        </StaggerItem>
      </StaggerGrid>

      {/* Department Coding & Placement Leaderboard */}
      <FadeInSection className="card-university">
        <h3 className="font-heading text-base font-bold text-navy">AI&amp;ML Department Coding &amp; Placement Leaderboard</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-bggray text-xs uppercase text-mutedtext">
              <tr><th className="p-2.5">Rank</th><th className="p-2.5">Roll No</th><th className="p-2.5">Student</th><th className="p-2.5">Avg Score</th><th className="p-2.5">Coding Solved</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {leaders.map((l, i) => (
                <tr key={l.roll_number} className="transition-colors hover:bg-lightblue/40">
                  <td className="p-2.5 font-bold text-royal">#{i + 1}</td>
                  <td className="p-2.5 font-mono">{l.roll_number}</td>
                  <td className="p-2.5 font-medium">{l.full_name}</td>
                  <td className="p-2.5 font-bold">{l.avg_percentage}%</td>
                  <td className="p-2.5">{l.coding_solved}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </FadeInSection>

      {/* Assignments List */}
      <FadeInSection className="card-university">
        <h3 className="font-heading text-base font-bold text-navy">Course Assignments ({assignments.length})</h3>
        <div className="mt-3 divide-y divide-slate-100 text-sm">
          {assignments.map((a) => (
            <div key={a.id} className="py-2.5 flex justify-between transition-colors hover:bg-lightblue/30">
              <div><strong>{a.title}</strong> <span className="text-xs text-mutedtext">({a.co_code} • Due {a.due_date})</span></div>
              <span className="text-xs font-semibold text-royal">{a.my_submission ? `Submitted (${a.my_submission.marks_obtained ?? "Pending Grade"})` : "Pending"}</span>
            </div>
          ))}
        </div>
      </FadeInSection>
    </div>
  );
};


export const StudentCollegeExtrasView: React.FC = () => {
  const [timetable, setTimetable] = useState<any[]>([]);
  const [semResults, setSemResults] = useState<any[]>([]);
  const [feeNotices, setFeeNotices] = useState<any[]>([]);

  useEffect(() => {
    apiRequest("/college/timetable").then((d) => setTimetable(d.slots || [])).catch(() => {});
    apiRequest("/college/semester-results/me").then((d) => setSemResults(d.results || [])).catch(() => {});
    apiRequest("/college/fee-notices").then((d) => setFeeNotices(d.notices || [])).catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <FadeInSection className="card-university">
        <h3 className="font-heading text-base font-bold text-navy">Weekly Class Timetable ({timetable.length} slots)</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-bggray uppercase text-mutedtext"><tr><th className="p-2">Day</th><th className="p-2">Period</th><th className="p-2">Subject</th><th className="p-2">Faculty</th><th className="p-2">Room</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {timetable.map((t) => <tr key={t.id} className="transition-colors hover:bg-lightblue/40"><td className="p-2 font-semibold">{t.day_of_week}</td><td className="p-2">P{t.period_number}</td><td className="p-2">{t.subject_code} — {t.subject_name}</td><td className="p-2">{t.faculty_name}</td><td className="p-2">{t.room_no}</td></tr>)}
            </tbody>
          </table>
        </div>
      </FadeInSection>

      <StaggerGrid className="grid gap-6 lg:grid-cols-2">
        <StaggerItem>
          <div className="card-university h-full">
            <h3 className="font-heading text-base font-bold text-navy">Semester Results ({semResults.length})</h3>
            <div className="mt-3 divide-y divide-slate-100 text-xs">
              {semResults.map((r) => <div key={r.id} className="flex justify-between py-2"><span>Sem {r.semester_number} • {r.subject_code} {r.subject_name}</span><strong>{r.total_marks} ({r.grade})</strong></div>)}
            </div>
          </div>
        </StaggerItem>
        <StaggerItem>
          <div className="card-university h-full">
            <h3 className="font-heading text-base font-bold text-navy">Fee &amp; Scholarship Notices ({feeNotices.length})</h3>
            <div className="mt-3 divide-y divide-slate-100 text-xs">
              {feeNotices.map((n) => <div key={n.id} className="py-2"><strong>[{n.notice_type}] {n.title}</strong> {n.due_date ? `(Due: ${n.due_date})` : ""}<div className="text-mutedtext">{n.description}</div></div>)}
            </div>
          </div>
        </StaggerItem>
      </StaggerGrid>
    </div>
  );
};
