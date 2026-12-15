import React, { useEffect, useState } from "react";
import { apiRequest, downloadOneTimeFile, downloadProtectedFile } from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { Trash2, Upload } from "lucide-react";

export const PeopleAndCmsPanel: React.FC = () => {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === "SUPER_ADMIN";
  const canViewPeople = isSuperAdmin || user?.role === "HOD";
  const [students, setStudents] = useState<any[]>([]);
  const [faculty, setFaculty] = useState<any[]>([]);
  const [enquiries, setEnquiries] = useState<any[]>([]);
  const [msg, setMsg] = useState("");

  const [stuForm, setStuForm] = useState({ email: "", full_name: "", password: "", roll_number: "", batch_year: "2024-2028" });
  const [facForm, setFacForm] = useState({ email: "", full_name: "", password: "", role: "FACULTY", employee_code: "", designation: "Assistant Professor", specialization: "AI & ML" });
  const [docForm, setDocForm] = useState({ title: "", category: "Syllabus", semester_number: "5", subject_code: "" });
  const [docFile, setDocFile] = useState<File | null>(null);
  const [heroUrl, setHeroUrl] = useState("");
  const [galForm, setGalForm] = useState({ title: "", category: "Campus", media_type: "IMAGE", media_url: "", caption: "" });
  const [galFile, setGalFile] = useState<File | null>(null);
  const [galleryItems, setGalleryItems] = useState<any[]>([]);
  const [questionPapers, setQuestionPapers] = useState<any[]>([]);
  const [schedForm, setSchedForm] = useState({
    title: "",
    question_paper_id: "",
    duration_minutes: 30,
    start_time: new Date().toISOString().slice(0, 16),
    end_time: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 16)
  });
  const [assignedStudentIds, setAssignedStudentIds] = useState<number[]>([]);
  const [qpUploadForm, setQpUploadForm] = useState({ title: "", subject_code: "AIML501", category_name: "Artificial Intelligence" });
  const [qpFile, setQpFile] = useState<File | null>(null);
  const [resetTarget, setResetTarget] = useState<{ id: number; roll: string } | null>(null);
  const [resetPw, setResetPw] = useState("");
  const [credentialsFile, setCredentialsFile] = useState<{ url: string; batchId: number } | null>(null);
  const [downloadingCredentials, setDownloadingCredentials] = useState(false);

  const loadAll = () => {
    apiRequest("/admin/students").then((d) => setStudents(d.students || [])).catch(() => {});
    if (canViewPeople) {
      apiRequest("/admin/faculty").then((d) => setFaculty(d.faculty || [])).catch(() => {});
      apiRequest("/admin/enquiries").then((d) => setEnquiries(d.enquiries || [])).catch(() => {});
    }
    apiRequest("/public/gallery").then((d) => setGalleryItems(d.items || [])).catch(() => {});
    apiRequest("/examinations/question-papers").then((d) => setQuestionPapers(d.question_papers || [])).catch(() => {});
  };
  useEffect(() => { loadAll(); }, [canViewPeople]);

  const addStudent = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/admin/students", { method: "POST", body: JSON.stringify(stuForm) });
    setMsg("Student created.");
    setStuForm({ email: "", full_name: "", password: "", roll_number: "", batch_year: "2024-2028" });
    loadAll();
  };

  const addFaculty = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/admin/faculty", { method: "POST", body: JSON.stringify(facForm) });
    setMsg(`${facForm.role === "HOD" ? "HOD" : "Faculty"} account created.`);
    setFacForm({ email: "", full_name: "", password: "", role: "FACULTY", employee_code: "", designation: "Assistant Professor", specialization: "AI & ML" });
    loadAll();
  };

  const removeFaculty = async (id: number) => {
    await apiRequest(`/admin/faculty/${id}`, { method: "DELETE" });
    setMsg("Faculty profile removed.");
    loadAll();
  };

  const uploadPdf = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docFile) return;
    const fd = new FormData();
    fd.append("title", docForm.title);
    fd.append("category", docForm.category);
    fd.append("semester_number", docForm.semester_number);
    fd.append("subject_code", docForm.subject_code);
    fd.append("file", docFile);
    await apiRequest("/admin/documents/upload", { method: "POST", body: fd });
    setMsg("Academic PDF uploaded and published.");
    setDocForm({ title: "", category: "Syllabus", semester_number: "5", subject_code: "" });
    setDocFile(null);
  };

  const saveHeroUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/admin/settings/hero_image_url", { method: "PUT", body: JSON.stringify({ value: heroUrl }) });
    setMsg("Official VEMU Campus Hero URL updated.");
  };


  const addGalleryItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (galFile) {
      const fd = new FormData();
      fd.append("title", galForm.title);
      fd.append("category", galForm.category);
      fd.append("media_type", galForm.media_type);
      fd.append("caption", galForm.caption);
      fd.append("file", galFile);
      await apiRequest("/admin/gallery/upload", { method: "POST", body: fd });
    } else {
      await apiRequest("/admin/gallery", { method: "POST", body: JSON.stringify(galForm) });
    }
    setMsg("Gallery photo/video published.");
    setGalForm({ title: "", category: "Campus", media_type: "IMAGE", media_url: "", caption: "" });
    setGalFile(null);
    loadAll();
  };

  const removeGalleryItem = async (id: number) => {
    await apiRequest(`/admin/gallery/${id}`, { method: "DELETE" });
    setMsg("Gallery item deleted.");
    loadAll();
  };


  const uploadAndAnalyzeQp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!qpFile) return;
    const fd = new FormData();
    fd.append("title", qpUploadForm.title);
    fd.append("subject_code", qpUploadForm.subject_code);
    fd.append("category_name", qpUploadForm.category_name);
    fd.append("file", qpFile);
    const res = await apiRequest("/examinations/question-papers/upload-document", { method: "POST", body: fd });
    setMsg(`Document analyzed: ${res.parsed_questions_count} questions extracted and stored as Question Paper "${res.title}" (Ready to Schedule).`);
    setQpUploadForm({ title: "", subject_code: "AIML501", category_name: "Artificial Intelligence" });
    setQpFile(null);
    loadAll();
  };

  const toggleStudentAssign = (sid: number) => {
    setAssignedStudentIds((prev) => (prev.includes(sid) ? prev.filter((x) => x !== sid) : [...prev, sid]));
  };

  const scheduleFromHodPaper = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!schedForm.question_paper_id) return;
    const qp = questionPapers.find((x) => String(x.id) === schedForm.question_paper_id);
    await apiRequest("/examinations/exams", {
      method: "POST",
      body: JSON.stringify({
        title: schedForm.title || qp?.title || "Scheduled Exam",
        exam_mode: qp?.exam_mode || "MCQ",
        question_count: qp?.total_questions || 25,
        total_marks: qp?.total_marks || 25,
        duration_minutes: Number(schedForm.duration_minutes),
        question_paper_id: Number(schedForm.question_paper_id),
        assigned_student_ids: assignedStudentIds,
        start_time: new Date(schedForm.start_time).toISOString(),
        end_time: new Date(schedForm.end_time).toISOString(),
        publish_immediately: true
      })
    });
    setMsg(`Exam scheduled for ${assignedStudentIds.length > 0 ? assignedStudentIds.length + " assigned student(s)" : "all students"} and published to Student Domain.`);
    setSchedForm({ ...schedForm, title: "", question_paper_id: "" });
    setAssignedStudentIds([]);
  };

  const submitStudentPasswordReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTarget) return;
    try {
      const res = await apiRequest(`/admin/students/${resetTarget.id}/reset-password`, {
        method: "POST",
        ...(resetPw ? { body: JSON.stringify({ new_password: resetPw }) } : {})
      });
      setMsg(
        res.temporary_password
          ? `Temporary password for ${resetTarget.roll}: ${res.temporary_password} — shown once. The student must change it at next login.`
          : `Password updated for student ${resetTarget.roll}.`
      );
      setResetTarget(null);
      setResetPw("");
    } catch (err: any) {
      setMsg(err.message || "The student password could not be reset.");
    }
  };


  const bulkUploadStudents = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    try {
      const res = await apiRequest("/admin/students/imports", { method: "POST", body: fd });
      setMsg(
        `Bulk Student Import: ${res.created} created, ${res.skipped} skipped, ${res.errors} errors.`
      );
      setCredentialsFile(
        res.credentials_file?.url
          ? { url: res.credentials_file.url, batchId: res.batch_id }
          : null
      );
      loadAll();
    } catch (err: any) {
      setMsg(err.message || "The student roster could not be imported.");
    } finally {
      e.target.value = "";
    }
  };

  const downloadStudentCredentials = async () => {
    if (!credentialsFile) return;
    setDownloadingCredentials(true);
    try {
      await downloadOneTimeFile(
        credentialsFile.url,
        `student_credentials_batch_${credentialsFile.batchId}.csv`
      );
      setMsg(
        `Credentials CSV for batch ${credentialsFile.batchId} downloaded. The link is now used and cannot be downloaded again.`
      );
      setCredentialsFile(null);
    } catch (err: any) {
      setMsg(err.message || "The credentials download failed.");
    } finally {
      setDownloadingCredentials(false);
    }
  };

  const bulkUploadQuestions = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    const res = await apiRequest("/examinations/questions/bulk-import", { method: "POST", body: fd });
    setMsg(`Bulk MCQ Import: ${res.imported} questions imported.`);
  };

  const triggerAttendanceAlerts = async () => {
    const res = await apiRequest("/attendance/alerts/dispatch", { method: "POST" });
    setMsg(`Dispatched ${res.alerts_dispatched} low-attendance alerts to students.`);
  };

  return (
    <div className="space-y-6">
      {msg && <div className="rounded-lg bg-lightblue px-4 py-2.5 text-sm font-semibold text-navy">{msg}</div>}


      <div className={`card-university grid gap-4 ${isSuperAdmin ? "md:grid-cols-3" : "md:grid-cols-2"}`}>
        {isSuperAdmin && (
          <div>
            <h4 className="font-heading text-sm font-bold text-navy">Bulk Student Logins</h4>
            <input type="file" accept=".csv,.xlsx,.xlsm" onChange={bulkUploadStudents} className="mt-2 text-xs" />
            <p className="mt-1 text-[11px] leading-4 text-mutedtext">
              CSV/XLSX columns: name, roll_number, email, department, section.
            </p>
            {credentialsFile && (
              <div className="mt-2 rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-[11px] text-amber-900">
                <p className="font-semibold">Temporary credentials are ready for batch {credentialsFile.batchId}.</p>
                <p className="mt-0.5">Download them now. This link works exactly once and expires quickly.</p>
                <button
                  type="button"
                  onClick={downloadStudentCredentials}
                  disabled={downloadingCredentials}
                  className="btn-primary mt-2 !py-1.5 !text-xs"
                >
                  {downloadingCredentials ? "Downloading..." : "Download Credentials CSV"}
                </button>
              </div>
            )}
          </div>
        )}
        <div>
          <h4 className="font-heading text-sm font-bold text-navy">Bulk MCQ Bank CSV</h4>
          <input type="file" accept=".csv" onChange={bulkUploadQuestions} className="mt-2 text-xs" />
        </div>
        <div className="flex flex-col gap-2">
          <h4 className="font-heading text-sm font-bold text-navy">Automation &amp; NBA Reports</h4>
          <button type="button" onClick={triggerAttendanceAlerts} className="btn-outline !py-1.5 !text-xs">Send Low-Attendance Alerts</button>
          <button type="button" onClick={() => downloadProtectedFile("/academics-ext/co-po-attainment/export?format=xlsx", "vemu_aiml_co_po.xlsx")} className="btn-navy !py-1.5 !text-xs">Export CO–PO Attainment Excel</button>
        </div>
      </div>

      {isSuperAdmin && (
        <div className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={addStudent} className="card-university space-y-3">
            <h3 className="font-heading text-base font-bold text-navy">Add Student ({students.length} total)</h3>
            <div className="grid grid-cols-2 gap-2">
              <input required value={stuForm.roll_number} onChange={(e) => setStuForm({ ...stuForm, roll_number: e.target.value })} placeholder="Roll Number" className="rounded-lg border px-3 py-2 text-sm" />
              <input required value={stuForm.full_name} onChange={(e) => setStuForm({ ...stuForm, full_name: e.target.value })} placeholder="Full Name" className="rounded-lg border px-3 py-2 text-sm" />
              <input required type="email" value={stuForm.email} onChange={(e) => setStuForm({ ...stuForm, email: e.target.value })} placeholder="Email" className="rounded-lg border px-3 py-2 text-sm" />
              <input required type="password" minLength={8} value={stuForm.password} onChange={(e) => setStuForm({ ...stuForm, password: e.target.value })} placeholder="Initial Password" className="rounded-lg border px-3 py-2 text-sm" />
            </div>
            <button type="submit" className="btn-primary !text-xs">Create Student Account</button>
          </form>

          <form onSubmit={addFaculty} className="card-university space-y-3">
            <h3 className="font-heading text-base font-bold text-navy">Add Faculty / HOD Account</h3>
            <div className="grid grid-cols-2 gap-2">
              <select value={facForm.role} onChange={(e) => setFacForm({ ...facForm, role: e.target.value })} className="rounded-lg border px-3 py-2 text-sm">
                <option value="FACULTY">Faculty Login</option>
                <option value="HOD">HOD Login</option>
              </select>
              <input required value={facForm.employee_code} onChange={(e) => setFacForm({ ...facForm, employee_code: e.target.value })} placeholder="Employee Code" className="rounded-lg border px-3 py-2 text-sm" />
              <input required value={facForm.full_name} onChange={(e) => setFacForm({ ...facForm, full_name: e.target.value })} placeholder="Full Name" className="rounded-lg border px-3 py-2 text-sm" />
              <input required type="email" value={facForm.email} onChange={(e) => setFacForm({ ...facForm, email: e.target.value })} placeholder="Email" className="rounded-lg border px-3 py-2 text-sm" />
              <input required type="password" minLength={10} value={facForm.password} onChange={(e) => setFacForm({ ...facForm, password: e.target.value })} placeholder="Initial Password" className="rounded-lg border px-3 py-2 text-sm" />
              <input required value={facForm.designation} onChange={(e) => setFacForm({ ...facForm, designation: e.target.value })} placeholder="Designation" className="rounded-lg border px-3 py-2 text-sm" />
            </div>
            <button type="submit" className="btn-navy !text-xs">Create Faculty / HOD Account</button>
          </form>
        </div>
      )}

      <div className={`grid gap-6 ${isSuperAdmin ? "lg:grid-cols-2" : ""}`}>
        <form onSubmit={uploadPdf} className="card-university space-y-3">
          <h3 className="font-heading text-base font-bold text-navy">Upload Academic Document (PDF)</h3>
          <input required value={docForm.title} onChange={(e) => setDocForm({ ...docForm, title: e.target.value })} placeholder="Document Title" className="w-full rounded-lg border px-3 py-2 text-sm" />
          <div className="grid grid-cols-3 gap-2">
            <select value={docForm.category} onChange={(e) => setDocForm({ ...docForm, category: e.target.value })} className="rounded-lg border px-3 py-2 text-sm">
              {["Syllabus", "Curriculum", "Academic Regulations", "Academic Calendar", "Timetable", "Course Material", "Lab Manual", "Question Paper", "Study Material"].map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <input value={docForm.subject_code} onChange={(e) => setDocForm({ ...docForm, subject_code: e.target.value })} placeholder="Subject Code" className="rounded-lg border px-3 py-2 text-sm" />
            <input type="file" accept=".pdf" required onChange={(e) => setDocFile(e.target.files?.[0] || null)} className="text-xs" />
          </div>
          <button type="submit" className="btn-primary !text-xs"><Upload className="h-3.5 w-3.5" /> Publish PDF</button>
        </form>

        {isSuperAdmin && (
          <form onSubmit={saveHeroUrl} className="card-university space-y-3">
            <h3 className="font-heading text-base font-bold text-navy">Website CMS — Official VEMU Campus Hero</h3>
            <input required value={heroUrl} onChange={(e) => setHeroUrl(e.target.value)} placeholder="Official VEMU Campus Photograph URL (https://...)" className="w-full rounded-lg border px-3 py-2 text-sm" />
            <button type="submit" className="btn-navy !text-xs">Update Campus Hero Image</button>
          </form>
        )}
      </div>


      <form onSubmit={addGalleryItem} className="card-university space-y-3">
        <h3 className="font-heading text-base font-bold text-navy">Gallery Management — Upload Photos &amp; Videos ({galleryItems.length})</h3>
        <div className="grid gap-2 sm:grid-cols-3">
          <input required value={galForm.title} onChange={(e) => setGalForm({ ...galForm, title: e.target.value })} placeholder="Title" className="rounded-lg border px-3 py-2 text-sm" />
          <select value={galForm.category} onChange={(e) => setGalForm({ ...galForm, category: e.target.value })} className="rounded-lg border px-3 py-2 text-sm">
            {["Campus", "Faculty", "Workshops", "Hackathons", "Laboratories", "Student Activities", "Industrial Visits", "Department Celebrations"].map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <select value={galForm.media_type} onChange={(e) => setGalForm({ ...galForm, media_type: e.target.value })} className="rounded-lg border px-3 py-2 text-sm">
            <option value="IMAGE">Photo (IMAGE)</option>
            <option value="VIDEO">Video (VIDEO)</option>
          </select>
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          <input value={galForm.media_url} onChange={(e) => setGalForm({ ...galForm, media_url: e.target.value })} placeholder="Media URL (optional if uploading file)" className="rounded-lg border px-3 py-2 text-sm" />
          <input type="file" accept="image/*,video/*" onChange={(e) => setGalFile(e.target.files?.[0] || null)} className="text-xs" />
        </div>
        <div className="flex items-center gap-3">
          <button type="submit" className="btn-primary !text-xs"><Upload className="h-3.5 w-3.5" /> Publish to Gallery</button>
        </div>
        {galleryItems.length > 0 && (
          <div className="pt-2 divide-y divide-slate-100 text-xs">
            {galleryItems.slice(0, 8).map((g) => (
              <div key={g.id} className="flex items-center justify-between py-2">
                <span><strong>[{g.media_type}]</strong> {g.title} ({g.category})</span>
                <button type="button" onClick={() => removeGalleryItem(g.id)} className="text-red-600 hover:text-red-800"><Trash2 className="h-4 w-4" /></button>
              </div>
            ))}
          </div>
        )}
      </form>


      <form onSubmit={uploadAndAnalyzeQp} className="card-university space-y-3">
        <h3 className="font-heading text-base font-bold text-navy">Upload Question Paper Document (.PDF, .DOCX, .TXT) — Auto-Analyze &amp; Store</h3>
        <div className="grid gap-2 sm:grid-cols-4">
          <input required value={qpUploadForm.title} onChange={(e) => setQpUploadForm({ ...qpUploadForm, title: e.target.value })} placeholder="Question Paper Title" className="sm:col-span-2 rounded-lg border px-3 py-2 text-sm" />
          <input value={qpUploadForm.subject_code} onChange={(e) => setQpUploadForm({ ...qpUploadForm, subject_code: e.target.value })} placeholder="Subject Code" className="rounded-lg border px-3 py-2 text-sm" />
          <input type="file" accept=".pdf,.docx,.txt" required onChange={(e) => setQpFile(e.target.files?.[0] || null)} className="text-xs" />
        </div>
        <button type="submit" className="btn-navy !text-xs"><Upload className="h-3.5 w-3.5" /> Analyze Document &amp; Prepare Question Paper</button>
      </form>

      <form onSubmit={scheduleFromHodPaper} className="card-university space-y-3">
        <h3 className="font-heading text-base font-bold text-navy">Faculty &amp; HOD Exam Scheduler — Set Timings &amp; Assign Student Logins</h3>
        <div className="grid gap-2 sm:grid-cols-3">
          <select required value={schedForm.question_paper_id} onChange={(e) => setSchedForm({ ...schedForm, question_paper_id: e.target.value })} className="sm:col-span-2 rounded-lg border px-3 py-2 text-sm">
            <option value="">Select Ready Question Paper...</option>
            {questionPapers.map((qp) => <option key={qp.id} value={qp.id}>{qp.title} ({qp.subject_code} • {qp.total_questions} Qs)</option>)}
          </select>
          <input type="number" value={schedForm.duration_minutes} onChange={(e) => setSchedForm({ ...schedForm, duration_minutes: Number(e.target.value) })} placeholder="Duration (mins)" className="rounded-lg border px-3 py-2 text-sm" />
        </div>
        <div className="grid gap-2 sm:grid-cols-3">
          <input value={schedForm.title} onChange={(e) => setSchedForm({ ...schedForm, title: e.target.value })} placeholder="Exam Title (optional)" className="rounded-lg border px-3 py-2 text-sm" />
          <input type="datetime-local" value={schedForm.start_time} onChange={(e) => setSchedForm({ ...schedForm, start_time: e.target.value })} className="rounded-lg border px-3 py-2 text-xs" />
          <input type="datetime-local" value={schedForm.end_time} onChange={(e) => setSchedForm({ ...schedForm, end_time: e.target.value })} className="rounded-lg border px-3 py-2 text-xs" />
        </div>
        <div className="rounded-lg border border-slate-200 p-3 bg-bggray">
          <div className="text-xs font-semibold text-navy mb-2">Assign Specific Student Logins (leave unchecked for all students):</div>
          <div className="flex flex-wrap gap-2 max-h-28 overflow-y-auto">
            {students.map((st) => (
              <label key={st.id} className="inline-flex items-center gap-1.5 rounded bg-white border px-2.5 py-1 text-xs cursor-pointer">
                <input type="checkbox" checked={assignedStudentIds.includes(st.id)} onChange={() => toggleStudentAssign(st.id)} />
                <span className="font-mono font-semibold">{st.roll_number}</span>
              </label>
            ))}
          </div>
        </div>
        <button type="submit" className="btn-primary !text-xs">Schedule Timings &amp; Publish to Assigned Students</button>
      </form>

      {isSuperAdmin && (
        <div className="card-university space-y-3">
          <h3 className="font-heading text-base font-bold text-navy">Issued Student Logins ({students.length}) — Admin Managed</h3>
          <div className="divide-y divide-slate-100 text-xs">
            {students.slice(0, 15).map((st) => (
              <div key={st.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span><strong className="font-mono text-navy">{st.roll_number}</strong> — {st.full_name} ({st.email})</span>
                <button type="button" onClick={() => setResetTarget({ id: st.id, roll: st.roll_number })} className="btn-outline !py-1 !px-2.5 !text-xs">Reset Login Password</button>
              </div>
            ))}
          </div>
          {resetTarget && (
            <form onSubmit={submitStudentPasswordReset} className="space-y-2 pt-2 border-t">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold text-navy">Reset Password for {resetTarget.roll}:</span>
                <input
                  type="password"
                  minLength={8}
                  autoComplete="new-password"
                  value={resetPw}
                  onChange={(e) => setResetPw(e.target.value)}
                  placeholder="Optional new password (min 8 chars)"
                  className="rounded border px-3 py-1.5 text-xs"
                />
                <button type="submit" className="btn-primary !py-1.5 !text-xs">
                  {resetPw ? "Save Password" : "Generate Temporary Password"}
                </button>
                <button type="button" onClick={() => setResetTarget(null)} className="btn-outline !py-1.5 !text-xs">Cancel</button>
              </div>
              <p className="text-[11px] text-mutedtext">
                Leave the field blank to generate a random temporary password. The student must change it at next login.
              </p>
            </form>
          )}
        </div>
      )}

      {canViewPeople && (
        <>
          <div className="card-university">
            <h3 className="font-heading text-base font-bold text-navy">Faculty Directory Management</h3>
            <div className="mt-3 divide-y divide-slate-100 text-sm">
              {faculty.map((f) => (
                <div key={f.id} className="flex items-center justify-between py-2.5">
                  <div><strong>{f.name}</strong> <span className="text-xs text-mutedtext">({f.designation}) • {f.email}</span></div>
                  {isSuperAdmin && (
                    <button onClick={() => removeFaculty(f.id)} className="text-red-600 hover:text-red-800 p-1" title="Delete Faculty"><Trash2 className="h-4 w-4" /></button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="card-university">
            <h3 className="font-heading text-base font-bold text-navy">Recent Contact Enquiries ({enquiries.length})</h3>
            <div className="mt-3 divide-y divide-slate-100 text-xs">
              {enquiries.slice(0, 10).map((e) => (
                <div key={e.id} className="py-2"><strong>{e.subject}</strong> — {e.name} ({e.email}): {e.message}</div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
