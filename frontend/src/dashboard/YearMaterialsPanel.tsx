import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Download, Edit3, FileText, Trash2, Upload } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { apiRequest, downloadProtectedFile } from "../services/api";

const YEARS = [
  { year: 1, label: "1st Year B.Tech" },
  { year: 2, label: "2nd Year B.Tech" },
  { year: 3, label: "3rd Year B.Tech" },
  { year: 4, label: "4th Year B.Tech" }
];

export const YearMaterialsPanel: React.FC = () => {
  const { user } = useAuth();
  const canManage = user?.role === "FACULTY" || user?.role === "HOD" || user?.role === "SUPER_ADMIN";
  const [selectedYear, setSelectedYear] = useState(1);
  const [materials, setMaterials] = useState<any[]>([]);
  const [form, setForm] = useState({ title: "", category: "Timetable", description: "" });
  const [file, setFile] = useState<File | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [msg, setMsg] = useState("");

  const load = () => {
    apiRequest(`/academics-ext/year-materials?year_of_study=${selectedYear}`)
      .then((d) => setMaterials(d.materials || []))
      .catch(() => {});
  };
  useEffect(() => { load(); }, [selectedYear]);

  const submitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("title", form.title);
    fd.append("category", form.category);
    fd.append("year_of_study", String(selectedYear));
    fd.append("description", form.description);
    if (file) fd.append("file", file);

    if (editingId !== null) {
      await apiRequest(`/academics-ext/year-materials/${editingId}`, { method: "PUT", body: fd });
      setMsg(`Updated Year ${selectedYear} ${form.category}.`);
    } else {
      if (!file) return;
      await apiRequest("/academics-ext/year-materials", { method: "POST", body: fd });
      setMsg(`Uploaded Year ${selectedYear} ${form.category}.`);
    }
    setForm({ title: "", category: "Timetable", description: "" });
    setFile(null);
    setEditingId(null);
    load();
  };

  const deleteItem = async (id: number) => {
    await apiRequest(`/academics-ext/year-materials/${id}`, { method: "DELETE" });
    setMsg("Timetable/Syllabus deleted.");
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-heading text-xl font-bold text-navy">4-Year B.Tech Timetables &amp; Syllabi (Portal Only)</h2>
          <p className="text-xs text-mutedtext">Visible across Student, Faculty, HOD, and Admin portals — hidden from the public website.</p>
        </div>
        <div className="inline-flex flex-wrap rounded-xl border border-slate-200 bg-white p-1 gap-1">
          {YEARS.map((y) => (
            <button
              key={y.year}
              onClick={() => { setSelectedYear(y.year); setEditingId(null); }}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                selectedYear === y.year ? "bg-royal text-white shadow-sm" : "text-darktext hover:bg-slate-100"
              }`}
            >
              {y.label}
            </button>
          ))}
        </div>
      </div>

      {msg && <div className="rounded-lg bg-lightblue px-4 py-2 text-xs font-semibold text-navy">{msg}</div>}

      {canManage && (
        <form onSubmit={submitForm} className="card-university space-y-3">
          <h3 className="font-heading text-sm font-bold text-navy">
            {editingId ? `Update Year ${selectedYear} Document` : `Upload Year ${selectedYear} Timetable or Syllabus (PDF)`}
          </h3>
          <div className="grid gap-2 sm:grid-cols-4">
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Title (e.g. 2nd Year Sem 3 Timetable)" className="sm:col-span-2 rounded-lg border px-3 py-2 text-sm" />
            <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="rounded-lg border px-3 py-2 text-sm">
              <option value="Timetable">Timetable</option>
              <option value="Syllabus">Syllabus</option>
            </select>
            <input type="file" accept=".pdf" required={!editingId} onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-xs" />
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary !text-xs"><Upload className="h-3.5 w-3.5" /> {editingId ? "Save Changes" : "Upload PDF"}</button>
            {editingId && <button type="button" onClick={() => { setEditingId(null); setForm({ title: "", category: "Timetable", description: "" }); }} className="btn-outline !text-xs">Cancel</button>}
          </div>
        </form>
      )}

      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={selectedYear}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
          className="grid gap-4 md:grid-cols-2"
        >
          {(["Timetable", "Syllabus"] as const).map((cat) => {
            const items = materials.filter((m) => m.category === cat);
            return (
              <div key={cat} className="card-university space-y-3">
                <div className="font-heading text-base font-bold text-navy border-b border-slate-100 pb-2">
                  Year {selectedYear} — {cat} ({items.length})
                </div>
                {items.length === 0 ? (
                  <p className="text-xs text-mutedtext">No {cat.toLowerCase()} uploaded for Year {selectedYear} yet.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {items.map((it) => (
                      <div key={it.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 transition-colors hover:bg-lightblue/30">
                        <div className="flex items-center gap-2.5">
                          <FileText className="h-4 w-4 text-royal shrink-0" />
                          <div>
                            <div className="text-sm font-semibold text-navy">{it.title}</div>
                            <div className="text-[11px] text-mutedtext">{it.file_name} • By {it.uploaded_by_name || "Faculty/HOD"}</div>
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => downloadProtectedFile(`/academics-ext/year-materials/${it.id}/download`, it.file_name)}
                            className="btn-outline !py-1 !px-2.5 !text-xs"
                          >
                            <Download className="h-3.5 w-3.5" /> PDF
                          </button>
                          {canManage && (
                            <>
                              <button
                                type="button"
                                onClick={() => { setEditingId(it.id); setForm({ title: it.title, category: it.category, description: it.description || "" }); }}
                                className="rounded border p-1.5 text-navy hover:text-royal"
                                title="Edit"
                              >
                                <Edit3 className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => deleteItem(it.id)}
                                className="rounded border p-1.5 text-red-600 hover:bg-red-50"
                                title="Delete"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </motion.div>
      </AnimatePresence>
    </div>
  );
};
