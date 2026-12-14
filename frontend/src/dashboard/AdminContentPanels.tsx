import React, { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Download, Plus, RefreshCw, Save, Trash2, Upload, X } from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../services/api";
import { useAuth } from "../hooks/useAuth";

type Role = "SUPER_ADMIN" | "HOD" | "FACULTY" | "STUDENT" | "PLACEMENT_COORDINATOR";
type Notify = (text: string, isError?: boolean) => void;

const inputCls =
  "w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-darktext focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20";
const labelCls = "mb-1 block text-xs font-semibold text-navy";
const helpCls = "text-xs text-mutedtext";

const errText = (e: unknown) => (e instanceof Error ? e.message : "Request failed. Please try again.");

const StatusBanner: React.FC<{ text: string; isError?: boolean }> = ({ text, isError }) => (
  <div
    role="status"
    className={`rounded-lg px-4 py-2.5 text-sm font-semibold ${
      isError ? "bg-red-50 text-red-700" : "bg-lightblue text-navy"
    }`}
  >
    {text}
  </div>
);

/* ------------------------------------------------------------------ */
/* MCQ Question Bank                                                   */
/* ------------------------------------------------------------------ */
type Category = { id: number; name: string; group_name: string; question_count: number };
type Question = {
  id: number;
  category_id: number;
  category_name: string;
  statement: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  correct_option: string;
  explanation: string;
  difficulty: string;
  marks: number;
  negative_marks: number;
};

const blankQuestion = {
  category_id: "",
  statement: "",
  option_a: "",
  option_b: "",
  option_c: "",
  option_d: "",
  correct_option: "A",
  explanation: "",
  difficulty: "MEDIUM",
  marks: "1",
  negative_marks: "0"
};

const McqBankTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [categories, setCategories] = useState<Category[]>([]);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [form, setForm] = useState({ ...blankQuestion });
  const [editingId, setEditingId] = useState<number | null>(null);
  const [filter, setFilter] = useState("all");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const [catRes, qRes] = await Promise.all([
        apiRequest<{ categories: Category[] }>("/examinations/categories"),
        apiRequest<{ questions: Question[] }>("/examinations/questions")
      ]);
      setCategories(catRes.categories || []);
      setQuestions(qRes.questions || []);
      setForm((prev) =>
        prev.category_id || !catRes.categories?.length
          ? prev
          : { ...prev, category_id: String(catRes.categories[0].id) }
      );
    } catch (e) {
      notify(errText(e), true);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const shown = useMemo(
    () => (filter === "all" ? questions : questions.filter((q) => String(q.category_id) === filter)),
    [questions, filter]
  );

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.category_id) {
      notify("Select a question category first.", true);
      return;
    }
    setBusy(true);
    try {
      const payload = {
        category_id: Number(form.category_id),
        statement: form.statement,
        option_a: form.option_a,
        option_b: form.option_b,
        option_c: form.option_c,
        option_d: form.option_d,
        correct_option: form.correct_option.toUpperCase(),
        explanation: form.explanation,
        difficulty: form.difficulty,
        marks: Number(form.marks),
        negative_marks: Number(form.negative_marks)
      };
      if (editingId) {
        await apiRequest(`/examinations/questions/${editingId}`, { method: "PUT", body: JSON.stringify(payload) });
        notify("MCQ question updated.");
      } else {
        await apiRequest("/examinations/questions", { method: "POST", body: JSON.stringify(payload) });
        notify("MCQ question added to the question bank.");
      }
      setForm({ ...blankQuestion, category_id: form.category_id });
      setEditingId(null);
      await load();
    } catch (error) {
      notify(errText(error), true);
    } finally {
      setBusy(false);
    }
  };

  const startEdit = (q: Question) => {
    setEditingId(q.id);
    setForm({
      category_id: String(q.category_id),
      statement: q.statement,
      option_a: q.option_a,
      option_b: q.option_b,
      option_c: q.option_c,
      option_d: q.option_d,
      correct_option: q.correct_option,
      explanation: q.explanation || "",
      difficulty: q.difficulty || "MEDIUM",
      marks: String(q.marks ?? 1),
      negative_marks: String(q.negative_marks ?? 0)
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const remove = async (q: Question) => {
    if (!window.confirm(`Delete MCQ #${q.id}? This cannot be undone.`)) return;
    try {
      await apiRequest(`/examinations/questions/${q.id}`, { method: "DELETE" });
      notify("MCQ question deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  const bulkImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiRequest<{ imported: number }>("/examinations/questions/bulk-import", { method: "POST", body: fd });
      notify(`${res.imported} MCQ question(s) imported from CSV.`);
      e.target.value = "";
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card-university space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-heading text-lg font-bold text-navy">
            {editingId ? `Edit MCQ Question #${editingId}` : "Add MCQ Question"}
          </h3>
          <label className="btn-outline cursor-pointer !py-1.5 !text-xs">
            <Upload className="h-3.5 w-3.5" /> Bulk Import CSV
            <input type="file" accept=".csv" onChange={bulkImport} className="hidden" />
          </label>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className={labelCls}>Category</label>
            <select value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })} className={inputCls} required>
              <option value="">Select category</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>{c.name} ({c.question_count})</option>
              ))}
            </select>
          </div>
          <div>
            <label className={labelCls}>Difficulty</label>
            <select value={form.difficulty} onChange={(e) => setForm({ ...form, difficulty: e.target.value })} className={inputCls}>
              {["EASY", "MEDIUM", "HARD"].map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Correct Option</label>
            <select value={form.correct_option} onChange={(e) => setForm({ ...form, correct_option: e.target.value })} className={inputCls}>
              {["A", "B", "C", "D"].map((o) => <option key={o} value={o}>Option {o}</option>)}
            </select>
          </div>
        </div>
        <div>
          <label className={labelCls}>Question Statement</label>
          <textarea required minLength={5} rows={2} value={form.statement} onChange={(e) => setForm({ ...form, statement: e.target.value })} className={inputCls} placeholder="Enter the full MCQ statement..." />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {(["option_a", "option_b", "option_c", "option_d"] as const).map((key, idx) => (
            <div key={key}>
              <label className={labelCls}>Option {String.fromCharCode(65 + idx)}</label>
              <input required value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} className={inputCls} />
            </div>
          ))}
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className={labelCls}>Marks</label>
            <input type="number" step="0.25" min="0.25" value={form.marks} onChange={(e) => setForm({ ...form, marks: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Negative Marks</label>
            <input type="number" step="0.25" min="0" value={form.negative_marks} onChange={(e) => setForm({ ...form, negative_marks: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Explanation (optional)</label>
            <input value={form.explanation} onChange={(e) => setForm({ ...form, explanation: e.target.value })} className={inputCls} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="submit" disabled={busy} className="btn-primary !text-xs">
            <Save className="h-3.5 w-3.5" /> {busy ? "Saving..." : editingId ? "Update Question" : "Add Question"}
          </button>
          {editingId && (
            <button type="button" onClick={() => { setEditingId(null); setForm({ ...blankQuestion, category_id: form.category_id }); }} className="btn-outline !text-xs">
              <X className="h-3.5 w-3.5" /> Cancel Edit
            </button>
          )}
        </div>
      </form>

      <div className="card-university">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-heading text-lg font-bold text-navy">Question Bank ({questions.length})</h3>
          <div className="flex items-center gap-2">
            <select value={filter} onChange={(e) => setFilter(e.target.value)} className="rounded-lg border border-line px-3 py-1.5 text-xs">
              <option value="all">All categories</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <button type="button" onClick={load} className="btn-outline !px-2.5 !py-1.5 !text-xs" title="Refresh">
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
        <div className="mt-3 max-h-[480px] divide-y divide-line/70 overflow-y-auto text-sm">
          {shown.length === 0 && <p className={helpCls}>No questions found for this filter.</p>}
          {shown.map((q) => (
            <div key={q.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium text-darktext">#{q.id} {q.statement}</p>
                <p className="mt-1 text-xs text-mutedtext">
                  {q.category_name} · {q.difficulty} · Answer {q.correct_option} · {q.marks} mark(s)
                  {q.negative_marks > 0 ? ` · -${q.negative_marks} negative` : ""}
                </p>
              </div>
              <div className="flex gap-1">
                <button type="button" onClick={() => startEdit(q)} className="btn-outline !px-2.5 !py-1 !text-xs">Edit</button>
                <button type="button" onClick={() => remove(q)} className="rounded-lg p-1.5 text-red-600 hover:bg-red-50" title="Delete question">
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Coding Problems & Test Cases                                        */
/* ------------------------------------------------------------------ */
type TestCase = { id: number; input_data: string; expected_output: string; is_sample: number | boolean; marks: number };
type CodingProblem = {
  id: number;
  title: string;
  slug: string;
  category: string;
  difficulty: string;
  description: string;
  input_format: string;
  output_format: string;
  constraints: string;
  allowed_languages: string[];
  time_limit_seconds: number;
  memory_limit_mb: number;
  total_marks: number;
  test_cases?: TestCase[];
};

const blankProblem = {
  title: "",
  category: "Arrays",
  difficulty: "MEDIUM",
  description: "",
  input_format: "",
  output_format: "",
  constraints: "",
  total_marks: "20",
  time_limit_seconds: "2",
  memory_limit_mb: "256",
  sample_input: "",
  sample_output: "",
  hidden_input: "",
  hidden_output: "",
  languages: ["c", "python", "java"] as string[]
};

const CodingProblemsTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [problems, setProblems] = useState<CodingProblem[]>([]);
  const [form, setForm] = useState({ ...blankProblem });
  const [busy, setBusy] = useState(false);
  const [tcProblemId, setTcProblemId] = useState<number | null>(null);
  const [tcForm, setTcForm] = useState({ input_data: "", expected_output: "", is_sample: false, marks: "2" });

  const load = async () => {
    try {
      const res = await apiRequest<{ problems: CodingProblem[] }>("/coding/problems");
      setProblems(res.problems || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const toggleLanguage = (lang: string) => {
    setForm((prev) => ({
      ...prev,
      languages: prev.languages.includes(lang)
        ? prev.languages.filter((l) => l !== lang)
        : [...prev.languages, lang]
    }));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (form.languages.length === 0) {
      notify("Select at least one allowed language.", true);
      return;
    }
    if (!form.sample_output.trim()) {
      notify("At least one sample test case with expected output is required.", true);
      return;
    }
    setBusy(true);
    try {
      const test_cases = [
        { input_data: form.sample_input, expected_output: form.sample_output, is_sample: true, marks: 2 },
        ...(form.hidden_output.trim()
          ? [{ input_data: form.hidden_input, expected_output: form.hidden_output, is_sample: false, marks: 5 }]
          : [])
      ];
      await apiRequest("/coding/problems", {
        method: "POST",
        body: JSON.stringify({
          title: form.title,
          category: form.category,
          difficulty: form.difficulty,
          description: form.description,
          input_format: form.input_format,
          output_format: form.output_format,
          constraints: form.constraints,
          allowed_languages: form.languages,
          time_limit_seconds: Number(form.time_limit_seconds),
          memory_limit_mb: Number(form.memory_limit_mb),
          total_marks: Number(form.total_marks),
          test_cases
        })
      });
      notify("Coding problem published with sample and hidden test cases.");
      setForm({ ...blankProblem });
      await load();
    } catch (error) {
      notify(errText(error), true);
    } finally {
      setBusy(false);
    }
  };

  const addTestCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tcProblemId) return;
    try {
      await apiRequest(`/coding/problems/${tcProblemId}/test-cases`, {
        method: "POST",
        body: JSON.stringify([
          {
            input_data: tcForm.input_data,
            expected_output: tcForm.expected_output,
            is_sample: tcForm.is_sample,
            marks: Number(tcForm.marks)
          }
        ])
      });
      notify("Test case added.");
      setTcForm({ input_data: "", expected_output: "", is_sample: false, marks: "2" });
      setTcProblemId(null);
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  const removeTestCase = async (problemId: number, testCaseId: number) => {
    if (!window.confirm("Delete this test case?")) return;
    try {
      await apiRequest(`/coding/problems/${problemId}/test-cases/${testCaseId}`, { method: "DELETE" });
      notify("Test case deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  const removeProblem = async (p: CodingProblem) => {
    if (!window.confirm(`Delete coding problem "${p.title}"? Problems with exam or submission history cannot be deleted.`)) return;
    try {
      await apiRequest(`/coding/problems/${p.id}`, { method: "DELETE" });
      notify("Coding problem deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card-university space-y-4">
        <h3 className="font-heading text-lg font-bold text-navy">Add Coding Problem</h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="sm:col-span-2">
            <label className={labelCls}>Title</label>
            <input required minLength={3} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className={inputCls} placeholder="e.g. Two Sum" />
          </div>
          <div>
            <label className={labelCls}>Category</label>
            <input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Difficulty</label>
            <select value={form.difficulty} onChange={(e) => setForm({ ...form, difficulty: e.target.value })} className={inputCls}>
              {["EASY", "MEDIUM", "HARD"].map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </div>
        </div>
        <div>
          <label className={labelCls}>Problem Statement</label>
          <textarea required rows={4} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={inputCls} placeholder="Describe the problem, constraints and expected behaviour..." />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className={labelCls}>Input Format</label>
            <input value={form.input_format} onChange={(e) => setForm({ ...form, input_format: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Output Format</label>
            <input value={form.output_format} onChange={(e) => setForm({ ...form, output_format: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Constraints</label>
            <input value={form.constraints} onChange={(e) => setForm({ ...form, constraints: e.target.value })} className={inputCls} />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className={labelCls}>Marks</label>
              <input type="number" min="1" value={form.total_marks} onChange={(e) => setForm({ ...form, total_marks: e.target.value })} className={inputCls} />
            </div>
            <div>
              <label className={labelCls}>Time (s)</label>
              <input type="number" step="0.5" min="0.5" max="10" value={form.time_limit_seconds} onChange={(e) => setForm({ ...form, time_limit_seconds: e.target.value })} className={inputCls} />
            </div>
            <div>
              <label className={labelCls}>Memory (MB)</label>
              <input type="number" min="64" max="512" value={form.memory_limit_mb} onChange={(e) => setForm({ ...form, memory_limit_mb: e.target.value })} className={inputCls} />
            </div>
          </div>
        </div>
        <div>
          <span className={labelCls}>Allowed Languages</span>
          <div className="flex flex-wrap gap-3">
            {["c", "python", "java"].map((lang) => (
              <label key={lang} className="inline-flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-xs font-semibold uppercase text-darktext">
                <input type="checkbox" checked={form.languages.includes(lang)} onChange={() => toggleLanguage(lang)} />
                {lang}
              </label>
            ))}
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <fieldset className="rounded-xl border border-line p-3">
            <legend className="px-1 text-xs font-bold text-navy">Sample Test Case</legend>
            <label className={labelCls}>Input</label>
            <textarea rows={2} value={form.sample_input} onChange={(e) => setForm({ ...form, sample_input: e.target.value })} className={`${inputCls} font-mono`} />
            <label className={`${labelCls} mt-2`}>Expected Output</label>
            <textarea required rows={2} value={form.sample_output} onChange={(e) => setForm({ ...form, sample_output: e.target.value })} className={`${inputCls} font-mono`} />
          </fieldset>
          <fieldset className="rounded-xl border border-line p-3">
            <legend className="px-1 text-xs font-bold text-navy">Hidden Test Case (optional)</legend>
            <label className={labelCls}>Input</label>
            <textarea rows={2} value={form.hidden_input} onChange={(e) => setForm({ ...form, hidden_input: e.target.value })} className={`${inputCls} font-mono`} />
            <label className={`${labelCls} mt-2`}>Expected Output</label>
            <textarea rows={2} value={form.hidden_output} onChange={(e) => setForm({ ...form, hidden_output: e.target.value })} className={`${inputCls} font-mono`} />
          </fieldset>
        </div>
        <button type="submit" disabled={busy} className="btn-primary !text-xs">
          <Plus className="h-3.5 w-3.5" /> {busy ? "Publishing..." : "Publish Coding Problem"}
        </button>
      </form>

      {tcProblemId !== null && (
        <form onSubmit={addTestCase} className="card-university space-y-3 border-royal/40">
          <div className="flex items-center justify-between">
            <h3 className="font-heading text-base font-bold text-navy">Add Test Case to Problem #{tcProblemId}</h3>
            <button type="button" onClick={() => setTcProblemId(null)} className="rounded p-1 text-mutedtext hover:bg-bggray" aria-label="Close">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <div>
              <label className={labelCls}>Input</label>
              <textarea rows={2} value={tcForm.input_data} onChange={(e) => setTcForm({ ...tcForm, input_data: e.target.value })} className={`${inputCls} font-mono`} />
            </div>
            <div>
              <label className={labelCls}>Expected Output</label>
              <textarea required rows={2} value={tcForm.expected_output} onChange={(e) => setTcForm({ ...tcForm, expected_output: e.target.value })} className={`${inputCls} font-mono`} />
            </div>
            <div>
              <label className={labelCls}>Marks</label>
              <input type="number" step="0.5" min="0.5" value={tcForm.marks} onChange={(e) => setTcForm({ ...tcForm, marks: e.target.value })} className={inputCls} />
            </div>
            <label className="flex items-end gap-2 pb-2 text-xs font-semibold text-navy">
              <input type="checkbox" checked={tcForm.is_sample} onChange={(e) => setTcForm({ ...tcForm, is_sample: e.target.checked })} />
              Visible as sample
            </label>
          </div>
          <button type="submit" className="btn-navy !text-xs"><Plus className="h-3.5 w-3.5" /> Add Test Case</button>
        </form>
      )}

      <div className="card-university">
        <div className="flex items-center justify-between">
          <h3 className="font-heading text-lg font-bold text-navy">Coding Problems ({problems.length})</h3>
          <button type="button" onClick={load} className="btn-outline !px-2.5 !py-1.5 !text-xs" title="Refresh"><RefreshCw className="h-3.5 w-3.5" /></button>
        </div>
        <div className="mt-3 space-y-4">
          {problems.length === 0 && <p className={helpCls}>No coding problems yet.</p>}
          {problems.map((p) => (
            <div key={p.id} className="rounded-xl border border-line p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-heading text-sm font-bold text-navy">#{p.id} {p.title}</p>
                  <p className="mt-1 text-xs text-mutedtext">
                    {p.category} · {p.difficulty} · {p.total_marks} marks · {p.time_limit_seconds}s / {p.memory_limit_mb}MB · {p.allowed_languages.join(", ").toUpperCase()}
                  </p>
                </div>
                <div className="flex gap-1">
                  <button type="button" onClick={() => setTcProblemId(p.id)} className="btn-outline !px-2.5 !py-1 !text-xs">+ Test Case</button>
                  <button type="button" onClick={() => removeProblem(p)} className="rounded-lg p-1.5 text-red-600 hover:bg-red-50" title="Delete problem"><Trash2 className="h-4 w-4" /></button>
                </div>
              </div>
              {p.test_cases && p.test_cases.length > 0 && (
                <div className="mt-2 divide-y divide-line/60 rounded-lg bg-bggray px-3 py-1 text-xs">
                  {p.test_cases.map((tc) => (
                    <div key={tc.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                      <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-mutedtext">
                        {tc.is_sample ? "SAMPLE" : "HIDDEN"} · in: {tc.input_data || "(empty)"} → out: {tc.expected_output} · {tc.marks} mark(s)
                      </span>
                      <button type="button" onClick={() => removeTestCase(p.id, tc.id)} className="p-1 text-red-600 hover:text-red-800" title="Delete test case">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Events                                                              */
/* ------------------------------------------------------------------ */
type EventRow = {
  id: number;
  title: string;
  category: string;
  description: string;
  event_date: string;
  event_time: string;
  venue: string;
  registration_url: string;
  status: string;
};

const blankEvent = {
  title: "",
  category: "Workshop",
  description: "",
  event_date: new Date().toISOString().slice(0, 10),
  event_time: "",
  venue: "",
  registration_url: "",
  status: "UPCOMING"
};

const EventsTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [events, setEvents] = useState<EventRow[]>([]);
  const [form, setForm] = useState({ ...blankEvent });
  const [editingId, setEditingId] = useState<number | null>(null);

  const load = async () => {
    try {
      const res = await apiRequest<{ events: EventRow[] }>("/public/events");
      setEvents(res.events || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editingId) {
        await apiRequest(`/admin/events/${editingId}`, { method: "PUT", body: JSON.stringify(form) });
        notify("Event updated.");
      } else {
        await apiRequest("/admin/events", { method: "POST", body: JSON.stringify(form) });
        notify("Event published.");
      }
      setForm({ ...blankEvent });
      setEditingId(null);
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  const edit = (ev: EventRow) => {
    setEditingId(ev.id);
    setForm({
      title: ev.title,
      category: ev.category,
      description: ev.description,
      event_date: ev.event_date,
      event_time: ev.event_time || "",
      venue: ev.venue || "",
      registration_url: ev.registration_url || "",
      status: ev.status
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const remove = async (ev: EventRow) => {
    if (!window.confirm(`Delete event "${ev.title}"?`)) return;
    try {
      await apiRequest(`/admin/events/${ev.id}`, { method: "DELETE" });
      notify("Event deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">{editingId ? `Edit Event #${editingId}` : "Publish Event"}</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <label className={labelCls}>Title</label>
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Category</label>
            <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className={inputCls}>
              {["Workshop", "Seminar", "Hackathon", "Guest Lecture", "Industrial Visit", "Cultural", "Sports", "Other"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Date</label>
            <input type="date" required value={form.event_date} onChange={(e) => setForm({ ...form, event_date: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Time</label>
            <input type="time" value={form.event_time} onChange={(e) => setForm({ ...form, event_time: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Status</label>
            <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })} className={inputCls}>
              {["UPCOMING", "ONGOING", "COMPLETED"].map((s) => <option key={s}>{s}</option>)}
            </select>
          </div>
          <div className="sm:col-span-2">
            <label className={labelCls}>Venue</label>
            <input value={form.venue} onChange={(e) => setForm({ ...form, venue: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Registration URL</label>
            <input value={form.registration_url} onChange={(e) => setForm({ ...form, registration_url: e.target.value })} className={inputCls} placeholder="https://..." />
          </div>
        </div>
        <div>
          <label className={labelCls}>Description</label>
          <textarea required rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={inputCls} />
        </div>
        <div className="flex gap-2">
          <button type="submit" className="btn-primary !text-xs"><Save className="h-3.5 w-3.5" /> {editingId ? "Update Event" : "Publish Event"}</button>
          {editingId && <button type="button" onClick={() => { setEditingId(null); setForm({ ...blankEvent }); }} className="btn-outline !text-xs"><X className="h-3.5 w-3.5" /> Cancel</button>}
        </div>
      </form>

      <div className="card-university">
        <h3 className="font-heading text-lg font-bold text-navy">Published Events ({events.length})</h3>
        <div className="mt-3 divide-y divide-line/70">
          {events.map((ev) => (
            <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
              <div>
                <p className="font-medium text-darktext">{ev.title} <span className="text-xs text-mutedtext">({ev.category} · {ev.event_date} · {ev.status})</span></p>
                <p className="text-xs text-mutedtext">{ev.venue || "Venue TBA"}</p>
              </div>
              <div className="flex gap-1">
                <button type="button" onClick={() => edit(ev)} className="btn-outline !px-2.5 !py-1 !text-xs">Edit</button>
                <button type="button" onClick={() => remove(ev)} className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button>
              </div>
            </div>
          ))}
          {events.length === 0 && <p className={helpCls}>No events published.</p>}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Announcements                                                       */
/* ------------------------------------------------------------------ */
type Announcement = { id: number; title: string; body: string; audience: string; is_pinned: number; is_important: number; expires_at: string; created_at: string };
const blankAnnouncement = { title: "", body: "", audience: "ALL", is_pinned: false, is_important: false, expires_at: "" };

const AnnouncementsTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [items, setItems] = useState<Announcement[]>([]);
  const [form, setForm] = useState({ ...blankAnnouncement });

  const load = async () => {
    try {
      const res = await apiRequest<{ announcements: Announcement[] }>("/admin/announcements");
      setItems(res.announcements || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/admin/announcements", { method: "POST", body: JSON.stringify(form) });
      notify("Announcement published.");
      setForm({ ...blankAnnouncement });
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  const remove = async (a: Announcement) => {
    if (!window.confirm(`Delete announcement "${a.title}"?`)) return;
    try {
      await apiRequest(`/admin/announcements/${a.id}`, { method: "DELETE" });
      notify("Announcement deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Publish Announcement</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className={labelCls}>Title</label>
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Audience</label>
            <select value={form.audience} onChange={(e) => setForm({ ...form, audience: e.target.value })} className={inputCls}>
              {["ALL", "PUBLIC", "STUDENTS", "FACULTY"].map((a) => <option key={a}>{a}</option>)}
            </select>
          </div>
        </div>
        <div>
          <label className={labelCls}>Body</label>
          <textarea required rows={3} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} className={inputCls} />
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className={labelCls}>Expires At (optional)</label>
            <input type="datetime-local" value={form.expires_at} onChange={(e) => setForm({ ...form, expires_at: e.target.value })} className={inputCls} />
          </div>
          <label className="flex items-end gap-2 pb-2 text-xs font-semibold text-navy">
            <input type="checkbox" checked={form.is_pinned} onChange={(e) => setForm({ ...form, is_pinned: e.target.checked })} /> Pin to top
          </label>
          <label className="flex items-end gap-2 pb-2 text-xs font-semibold text-navy">
            <input type="checkbox" checked={form.is_important} onChange={(e) => setForm({ ...form, is_important: e.target.checked })} /> Show in important ticker
          </label>
        </div>
        <button type="submit" className="btn-primary !text-xs"><Plus className="h-3.5 w-3.5" /> Publish Announcement</button>
      </form>

      <div className="card-university">
        <h3 className="font-heading text-lg font-bold text-navy">Announcements ({items.length})</h3>
        <div className="mt-3 divide-y divide-line/70">
          {items.map((a) => (
            <div key={a.id} className="flex flex-wrap items-start justify-between gap-2 py-2.5 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium text-darktext">
                  {a.is_pinned ? "📌 " : ""}{a.title}
                  {a.is_important ? <span className="ml-2 rounded bg-lightblue px-1.5 py-0.5 text-[10px] font-bold text-royal">IMPORTANT</span> : null}
                </p>
                <p className="mt-0.5 text-xs text-mutedtext">{a.audience} · {a.created_at}</p>
                <p className="mt-1 whitespace-pre-line text-xs text-mutedtext">{a.body}</p>
              </div>
              <button type="button" onClick={() => remove(a)} className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button>
            </div>
          ))}
          {items.length === 0 && <p className={helpCls}>No announcements yet.</p>}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Research Publications                                               */
/* ------------------------------------------------------------------ */
type Publication = { id: number; title: string; authors: string; domain: string; publication_type: string; venue: string; year: number; doi_or_url: string; is_student_research: number };
const blankPublication = {
  title: "",
  authors: "",
  domain: "Artificial Intelligence",
  publication_type: "Journal",
  venue: "",
  year: String(new Date().getFullYear()),
  doi_or_url: "",
  is_student_research: false
};

const PublicationsTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [items, setItems] = useState<Publication[]>([]);
  const [form, setForm] = useState({ ...blankPublication });

  const load = async () => {
    try {
      const res = await apiRequest<{ publications: Publication[] }>("/admin/publications");
      setItems(res.publications || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/admin/publications", {
        method: "POST",
        body: JSON.stringify({ ...form, year: Number(form.year) })
      });
      notify("Research publication added.");
      setForm({ ...blankPublication });
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  const remove = async (p: Publication) => {
    if (!window.confirm(`Delete publication "${p.title}"?`)) return;
    try {
      await apiRequest(`/admin/publications/${p.id}`, { method: "DELETE" });
      notify("Publication deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Add Research Publication</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className={labelCls}>Title</label>
            <input required minLength={3} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Authors</label>
            <input required value={form.authors} onChange={(e) => setForm({ ...form, authors: e.target.value })} className={inputCls} placeholder="Author names, comma separated" />
          </div>
          <div>
            <label className={labelCls}>Domain</label>
            <select value={form.domain} onChange={(e) => setForm({ ...form, domain: e.target.value })} className={inputCls}>
              {["Artificial Intelligence", "Machine Learning", "Deep Learning", "Natural Language Processing", "Computer Vision", "Data Science", "Generative AI", "Robotics", "Intelligent Automation"].map((d) => <option key={d}>{d}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Type</label>
            <select value={form.publication_type} onChange={(e) => setForm({ ...form, publication_type: e.target.value })} className={inputCls}>
              {["Journal", "Conference", "Book Chapter", "Patent"].map((t) => <option key={t}>{t}</option>)}
            </select>
          </div>
          <div>
            <label className={labelCls}>Year</label>
            <input type="number" min="1900" max="2100" required value={form.year} onChange={(e) => setForm({ ...form, year: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Venue</label>
            <input value={form.venue} onChange={(e) => setForm({ ...form, venue: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>DOI / URL</label>
            <input value={form.doi_or_url} onChange={(e) => setForm({ ...form, doi_or_url: e.target.value })} className={inputCls} />
          </div>
        </div>
        <label className="flex items-center gap-2 text-xs font-semibold text-navy">
          <input type="checkbox" checked={form.is_student_research} onChange={(e) => setForm({ ...form, is_student_research: e.target.checked })} /> Student research contribution
        </label>
        <button type="submit" className="btn-primary !text-xs"><Plus className="h-3.5 w-3.5" /> Add Publication</button>
      </form>

      <div className="card-university">
        <h3 className="font-heading text-lg font-bold text-navy">Publications ({items.length})</h3>
        <div className="mt-3 divide-y divide-line/70">
          {items.map((p) => (
            <div key={p.id} className="flex flex-wrap items-start justify-between gap-2 py-2.5 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium text-darktext">{p.title}</p>
                <p className="text-xs text-mutedtext">{p.authors} · {p.publication_type} · {p.venue || p.domain} · {p.year}</p>
              </div>
              <button type="button" onClick={() => remove(p)} className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button>
            </div>
          ))}
          {items.length === 0 && <p className={helpCls}>No publications recorded.</p>}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Student Projects                                                    */
/* ------------------------------------------------------------------ */
type Project = { id: number; title: string; description: string; technologies: string[]; team_members: string[]; github_url: string; live_demo_url: string; academic_year: string };
const blankProject = { title: "", description: "", technologies: "", team_members: "", github_url: "", live_demo_url: "", academic_year: "" };

const ProjectsTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [items, setItems] = useState<Project[]>([]);
  const [form, setForm] = useState({ ...blankProject });

  const load = async () => {
    try {
      const res = await apiRequest<{ projects: Project[] }>("/public/projects");
      setItems(res.projects || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/admin/projects", {
        method: "POST",
        body: JSON.stringify({
          title: form.title,
          description: form.description,
          technologies: form.technologies.split(",").map((x) => x.trim()).filter(Boolean),
          team_members: form.team_members.split(",").map((x) => x.trim()).filter(Boolean),
          github_url: form.github_url,
          live_demo_url: form.live_demo_url,
          academic_year: form.academic_year
        })
      });
      notify("Student project published.");
      setForm({ ...blankProject });
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  const remove = async (p: Project) => {
    if (!window.confirm(`Delete project "${p.title}"?`)) return;
    try {
      await apiRequest(`/admin/projects/${p.id}`, { method: "DELETE" });
      notify("Project deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Publish Student Project</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className={labelCls}>Title</label>
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Academic Year</label>
            <input value={form.academic_year} onChange={(e) => setForm({ ...form, academic_year: e.target.value })} className={inputCls} placeholder="2025-2026" />
          </div>
        </div>
        <div>
          <label className={labelCls}>Description</label>
          <textarea required rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={inputCls} />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className={labelCls}>Technologies (comma separated)</label>
            <input value={form.technologies} onChange={(e) => setForm({ ...form, technologies: e.target.value })} className={inputCls} placeholder="Python, TensorFlow, React" />
          </div>
          <div>
            <label className={labelCls}>Team Members (comma separated)</label>
            <input value={form.team_members} onChange={(e) => setForm({ ...form, team_members: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>GitHub URL</label>
            <input value={form.github_url} onChange={(e) => setForm({ ...form, github_url: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Live Demo URL</label>
            <input value={form.live_demo_url} onChange={(e) => setForm({ ...form, live_demo_url: e.target.value })} className={inputCls} />
          </div>
        </div>
        <button type="submit" className="btn-primary !text-xs"><Plus className="h-3.5 w-3.5" /> Publish Project</button>
      </form>

      <div className="card-university">
        <h3 className="font-heading text-lg font-bold text-navy">Student Projects ({items.length})</h3>
        <div className="mt-3 divide-y divide-line/70">
          {items.map((p) => (
            <div key={p.id} className="flex flex-wrap items-start justify-between gap-2 py-2.5 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium text-darktext">{p.title} {p.academic_year ? <span className="text-xs text-mutedtext">({p.academic_year})</span> : null}</p>
                <p className="text-xs text-mutedtext">{(p.technologies || []).join(", ") || "No technologies listed"}</p>
              </div>
              <button type="button" onClick={() => remove(p)} className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button>
            </div>
          ))}
          {items.length === 0 && <p className={helpCls}>No student projects yet.</p>}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Placement Records                                                   */
/* ------------------------------------------------------------------ */
type PlacementRecord = { id: number; academic_year: string; company_name: string; role_title: string; students_placed: number; package_lpa: string; record_type: string; notes: string };
const blankPlacement = { academic_year: "", company_name: "", role_title: "", students_placed: "0", package_lpa: "", record_type: "PLACEMENT", notes: "" };

const PlacementsTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [items, setItems] = useState<PlacementRecord[]>([]);
  const [form, setForm] = useState({ ...blankPlacement });

  const load = async () => {
    try {
      const res = await apiRequest<{ records: PlacementRecord[] }>("/public/placements");
      setItems(res.records || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/admin/placements", {
        method: "POST",
        body: JSON.stringify({ ...form, students_placed: Number(form.students_placed) })
      });
      notify("Placement record published.");
      setForm({ ...blankPlacement });
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  const remove = async (r: PlacementRecord) => {
    if (!window.confirm(`Delete placement record for "${r.company_name}"?`)) return;
    try {
      await apiRequest(`/admin/placements/${r.id}`, { method: "DELETE" });
      notify("Placement record deleted.");
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-royal/30 bg-lightblue px-4 py-3 text-xs font-medium text-navy">
        Use verified departmental placement data only. Do not publish unconfirmed offers or packages.
      </div>
      <form onSubmit={submit} className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Add Placement / Internship / Alumni Record</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className={labelCls}>Academic Year</label>
            <input required value={form.academic_year} onChange={(e) => setForm({ ...form, academic_year: e.target.value })} className={inputCls} placeholder="2025-2026" />
          </div>
          <div>
            <label className={labelCls}>Company</label>
            <input required value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Role</label>
            <input value={form.role_title} onChange={(e) => setForm({ ...form, role_title: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Students Placed</label>
            <input type="number" min="0" value={form.students_placed} onChange={(e) => setForm({ ...form, students_placed: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Package (LPA)</label>
            <input value={form.package_lpa} onChange={(e) => setForm({ ...form, package_lpa: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className={labelCls}>Record Type</label>
            <select value={form.record_type} onChange={(e) => setForm({ ...form, record_type: e.target.value })} className={inputCls}>
              {["PLACEMENT", "INTERNSHIP", "ALUMNI"].map((t) => <option key={t}>{t}</option>)}
            </select>
          </div>
        </div>
        <div>
          <label className={labelCls}>Notes</label>
          <input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className={inputCls} />
        </div>
        <button type="submit" className="btn-primary !text-xs"><Plus className="h-3.5 w-3.5" /> Add Record</button>
      </form>

      <div className="card-university">
        <h3 className="font-heading text-lg font-bold text-navy">Placement Records ({items.length})</h3>
        <div className="mt-3 divide-y divide-line/70">
          {items.map((r) => (
            <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
              <div>
                <p className="font-medium text-darktext">{r.company_name} <span className="text-xs text-mutedtext">({r.record_type} · {r.academic_year})</span></p>
                <p className="text-xs text-mutedtext">{r.role_title || "Role not specified"} · {r.students_placed} student(s) · {r.package_lpa || "Package not disclosed"}</p>
              </div>
              <button type="button" onClick={() => remove(r)} className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button>
            </div>
          ))}
          {items.length === 0 && <p className={helpCls}>No placement records yet.</p>}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Contact Enquiries                                                   */
/* ------------------------------------------------------------------ */
type Enquiry = { id: number; name: string; email: string; phone: string; subject: string; message: string; status: string; created_at: string };

const EnquiriesTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [items, setItems] = useState<Enquiry[]>([]);

  const load = async () => {
    try {
      const res = await apiRequest<{ enquiries: Enquiry[] }>("/admin/enquiries");
      setItems(res.enquiries || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const setStatus = async (id: number, status: string) => {
    try {
      await apiRequest(`/admin/enquiries/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
      setItems((prev) => prev.map((x) => (x.id === id ? { ...x, status } : x)));
      notify(`Enquiry #${id} marked ${status.replace("_", " ").toLowerCase()}.`);
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="card-university">
      <div className="flex items-center justify-between">
        <h3 className="font-heading text-lg font-bold text-navy">Contact Enquiries ({items.length})</h3>
        <button type="button" onClick={load} className="btn-outline !px-2.5 !py-1.5 !text-xs" title="Refresh"><RefreshCw className="h-3.5 w-3.5" /></button>
      </div>
      <div className="mt-3 divide-y divide-line/70">
        {items.map((en) => (
          <div key={en.id} className="py-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-medium text-darktext">#{en.id} {en.subject}</p>
              <select value={en.status} onChange={(e) => setStatus(en.id, e.target.value)} className="rounded-lg border border-line px-2 py-1 text-xs">
                {["NEW", "IN_REVIEW", "RESOLVED"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
              </select>
            </div>
            <p className="mt-1 text-xs text-mutedtext">{en.name} · {en.email}{en.phone ? ` · ${en.phone}` : ""} · {en.created_at}</p>
            <p className="mt-1 whitespace-pre-line text-xs text-darktext">{en.message}</p>
          </div>
        ))}
        {items.length === 0 && <p className={helpCls}>No contact enquiries received.</p>}
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Users & RBAC                                                        */
/* ------------------------------------------------------------------ */
type UserRow = { id: number; email: string; full_name: string; role: Role; is_active: number; phone: string; last_login_at: string; created_at: string };

const UsersRolesTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const { user } = useAuth();
  const [users, setUsers] = useState<UserRow[]>([]);
  const [roles, setRoles] = useState<string[]>([]);

  const load = async () => {
    try {
      const res = await apiRequest<{ users: UserRow[]; valid_roles: string[] }>("/admin/users");
      setUsers(res.users || []);
      setRoles(res.valid_roles || []);
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const patch = async (u: UserRow, body: { role?: string; is_active?: boolean }) => {
    try {
      await apiRequest(`/admin/users/${u.id}`, { method: "PATCH", body: JSON.stringify(body) });
      notify(`Access updated for ${u.full_name}.`);
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="card-university space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="font-heading text-lg font-bold text-navy">Users &amp; Role-Based Access ({users.length})</h3>
          <p className={helpCls}>The last active Super Admin cannot be deactivated or demoted. You cannot change your own role or deactivate yourself.</p>
        </div>
        <button type="button" onClick={load} className="btn-outline !px-2.5 !py-1.5 !text-xs" title="Refresh"><RefreshCw className="h-3.5 w-3.5" /></button>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-xs">
          <thead>
            <tr className="border-b border-line text-[11px] uppercase tracking-wide text-mutedtext">
              <th className="px-2 py-2">User</th>
              <th className="px-2 py-2">Role</th>
              <th className="px-2 py-2">Status</th>
              <th className="px-2 py-2">Last Login</th>
              <th className="px-2 py-2">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line/60">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="px-2 py-2">
                  <p className="font-semibold text-darktext">{u.full_name}{u.id === user?.id ? " (you)" : ""}</p>
                  <p className="text-mutedtext">{u.email}</p>
                </td>
                <td className="px-2 py-2">
                  <select
                    value={u.role}
                    onChange={(e) => patch(u, { role: e.target.value })}
                    disabled={u.id === user?.id}
                    className="rounded-lg border border-line px-2 py-1 text-xs disabled:bg-bggray"
                  >
                    {roles.map((r) => <option key={r} value={r}>{r}</option>)}
                  </select>
                </td>
                <td className="px-2 py-2">
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${u.is_active ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>
                    {u.is_active ? "ACTIVE" : "DISABLED"}
                  </span>
                </td>
                <td className="px-2 py-2 text-mutedtext">{u.last_login_at || "Never"}</td>
                <td className="px-2 py-2">
                  <button
                    type="button"
                    onClick={() => patch(u, { is_active: !u.is_active })}
                    disabled={u.id === user?.id}
                    className="btn-outline !px-2.5 !py-1 !text-[11px] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {u.is_active ? "Disable" : "Enable"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Settings, Audit Logs and Exports                                    */
/* ------------------------------------------------------------------ */
type SettingRow = { key: string; value: unknown; updated_at: string };
type AuditLog = { id: number; actor_user_id: number | null; actor_role: string; action: string; entity_type: string; entity_id: string; created_at: string };

const SettingsAuditTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const [settings, setSettings] = useState<SettingRow[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [audit, setAudit] = useState<AuditLog[]>([]);
  const [heroUrl, setHeroUrl] = useState("");
  const [newSetting, setNewSetting] = useState({ key: "", value: "" });

  const load = async () => {
    try {
      const [setRes, auditRes] = await Promise.all([
        apiRequest<{ settings: SettingRow[] }>("/admin/settings"),
        apiRequest<{ audit_logs: AuditLog[] }>("/admin/audit-logs?limit=75")
      ]);
      setSettings(setRes.settings || []);
      setAudit(auditRes.audit_logs || []);
      const next: Record<string, string> = {};
      for (const s of setRes.settings || []) next[s.key] = JSON.stringify(s.value, null, 2);
      setDrafts(next);
      const hero = (setRes.settings || []).find((s) => s.key === "hero_image_url");
      setHeroUrl(typeof hero?.value === "string" ? hero.value : "");
    } catch (e) {
      notify(errText(e), true);
    }
  };
  useEffect(() => { load(); }, []);

  const saveSetting = async (key: string, raw: string) => {
    let value: unknown = raw;
    try {
      value = JSON.parse(raw);
    } catch {
      // Plain unquoted text is stored as a string.
    }
    try {
      await apiRequest(`/admin/settings/${encodeURIComponent(key)}`, { method: "PUT", body: JSON.stringify({ value }) });
      notify(`Setting "${key}" saved.`);
      await load();
    } catch (e) {
      notify(errText(e), true);
    }
  };

  const addSetting = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSetting.key.trim()) return;
    let value: unknown = newSetting.value;
    try {
      value = JSON.parse(newSetting.value);
    } catch {
      // keep as string
    }
    try {
      await apiRequest(`/admin/settings/${encodeURIComponent(newSetting.key.trim())}`, { method: "PUT", body: JSON.stringify({ value }) });
      notify(`Setting "${newSetting.key.trim()}" saved.`);
      setNewSetting({ key: "", value: "" });
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  const saveHero = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/admin/settings/hero_image_url", { method: "PUT", body: JSON.stringify({ value: heroUrl }) });
      notify("Homepage hero image URL updated.");
      await load();
    } catch (error) {
      notify(errText(error), true);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={saveHero} className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Homepage Hero Photograph</h3>
        <p className={helpCls}>
          Paste the URL of an authentic VEMU campus photograph. Leave blank to show the clearly labelled editable placeholder.
        </p>
        <input value={heroUrl} onChange={(e) => setHeroUrl(e.target.value)} className={inputCls} placeholder="https://.../vemu-campus.jpg" />
        <button type="submit" className="btn-primary !text-xs"><Save className="h-3.5 w-3.5" /> Save Hero Image URL</button>
      </form>

      <form onSubmit={addSetting} className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Add / Update Setting</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <input required value={newSetting.key} onChange={(e) => setNewSetting({ ...newSetting, key: e.target.value })} className={inputCls} placeholder="setting_key" />
          <input value={newSetting.value} onChange={(e) => setNewSetting({ ...newSetting, value: e.target.value })} className={`${inputCls} sm:col-span-2`} placeholder='Value (text, number, JSON, or "quoted string")' />
        </div>
        <button type="submit" className="btn-navy !text-xs"><Plus className="h-3.5 w-3.5" /> Save Setting</button>
      </form>

      <div className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Department Settings ({settings.length})</h3>
        <div className="space-y-4">
          {settings.map((s) => (
            <div key={s.key} className="rounded-xl border border-line p-3">
              <div className="flex items-center justify-between">
                <p className="font-mono text-xs font-bold text-navy">{s.key}</p>
                <span className="text-[10px] text-mutedtext">{s.updated_at}</span>
              </div>
              <textarea
                rows={2}
                value={drafts[s.key] ?? ""}
                onChange={(e) => setDrafts({ ...drafts, [s.key]: e.target.value })}
                className={`${inputCls} mt-2 font-mono text-xs`}
              />
              <button type="button" onClick={() => saveSetting(s.key, drafts[s.key] ?? "")} className="btn-outline mt-2 !px-2.5 !py-1 !text-[11px]">
                <Save className="h-3 w-3" /> Save
              </button>
            </div>
          ))}
          {settings.length === 0 && <p className={helpCls}>No settings stored yet.</p>}
        </div>
      </div>

      <div className="card-university">
        <h3 className="font-heading text-lg font-bold text-navy">Recent Audit Log ({audit.length})</h3>
        <div className="mt-3 max-h-80 divide-y divide-line/60 overflow-y-auto text-xs">
          {audit.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span><strong className="text-navy">{a.action}</strong> · {a.entity_type} {a.entity_id ? `#${a.entity_id}` : ""}</span>
              <span className="text-mutedtext">{a.actor_role} (user {a.actor_user_id ?? "system"}) · {a.created_at}</span>
            </div>
          ))}
          {audit.length === 0 && <p className={helpCls}>No audit activity recorded.</p>}
        </div>
      </div>
    </div>
  );
};

const ExportsTab: React.FC<{ notify: Notify }> = ({ notify }) => {
  const { user } = useAuth();
  const role = user?.role;
  const canDepartmentReports = role === "SUPER_ADMIN" || role === "HOD";
  const canPlacementReports = canDepartmentReports || role === "PLACEMENT_COORDINATOR";

  const download = async (path: string, name: string) => {
    try {
      await downloadProtectedFile(path, name);
      notify(`Downloaded ${name}.`);
    } catch (e) {
      notify(errText(e), true);
    }
  };

  return (
    <div className="space-y-6">
      <div className="card-university space-y-3">
        <h3 className="font-heading text-lg font-bold text-navy">Verified Departmental Reports</h3>
        <p className={helpCls}>Reports are generated from live database records. Empty databases produce an honest empty report.</p>
        <div className="grid gap-4 md:grid-cols-2">
          {canDepartmentReports && (
            <div className="rounded-xl border border-line p-4">
              <h4 className="font-heading text-sm font-bold text-navy">Attendance Report</h4>
              <p className={helpCls}>All students with conducted/attended percentages.</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" onClick={() => download("/attendance/reports/export?format=xlsx", "vemu_aiml_attendance.xlsx")} className="btn-outline !px-3 !py-1.5 !text-xs"><Download className="h-3.5 w-3.5" /> Excel</button>
                <button type="button" onClick={() => download("/attendance/reports/export?format=pdf", "vemu_aiml_attendance.pdf")} className="btn-navy !px-3 !py-1.5 !text-xs"><Download className="h-3.5 w-3.5" /> PDF</button>
              </div>
            </div>
          )}
          {canPlacementReports && (
            <div className="rounded-xl border border-line p-4">
              <h4 className="font-heading text-sm font-bold text-navy">Placement Assessment Analytics</h4>
              <p className={helpCls}>Exam attempts, pass rate and average percentage.</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" onClick={() => download("/placements-analytics/department/export?format=xlsx", "vemu_aiml_placements.xlsx")} className="btn-outline !px-3 !py-1.5 !text-xs"><Download className="h-3.5 w-3.5" /> Excel</button>
                <button type="button" onClick={() => download("/placements-analytics/department/export?format=pdf", "vemu_aiml_placements.pdf")} className="btn-navy !px-3 !py-1.5 !text-xs"><Download className="h-3.5 w-3.5" /> PDF</button>
              </div>
            </div>
          )}
          {canDepartmentReports && (
            <div className="rounded-xl border border-line p-4">
              <h4 className="font-heading text-sm font-bold text-navy">CO–PO Attainment (NBA / NAAC)</h4>
              <p className={helpCls}>Course outcome attainment mapped to programme outcomes.</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" onClick={() => download("/academics-ext/co-po-attainment/export?format=xlsx", "vemu_aiml_co_po.xlsx")} className="btn-outline !px-3 !py-1.5 !text-xs"><Download className="h-3.5 w-3.5" /> Excel</button>
                <button type="button" onClick={() => download("/academics-ext/co-po-attainment/export?format=pdf", "vemu_aiml_co_po.pdf")} className="btn-navy !px-3 !py-1.5 !text-xs"><Download className="h-3.5 w-3.5" /> PDF</button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Shell                                                               */
/* ------------------------------------------------------------------ */
type TabKey = "mcq" | "coding" | "events" | "announcements" | "publications" | "projects" | "placements" | "enquiries" | "users" | "settings" | "exports";

const TAB_META: Array<{ key: TabKey; label: string; roles: Role[] }> = [
  { key: "mcq", label: "MCQ Question Bank", roles: ["SUPER_ADMIN", "HOD", "FACULTY", "PLACEMENT_COORDINATOR"] },
  { key: "coding", label: "Coding Problems", roles: ["SUPER_ADMIN", "HOD", "FACULTY", "PLACEMENT_COORDINATOR"] },
  { key: "events", label: "Events", roles: ["SUPER_ADMIN", "HOD", "FACULTY"] },
  { key: "announcements", label: "Announcements", roles: ["SUPER_ADMIN", "HOD", "FACULTY"] },
  { key: "publications", label: "Research Publications", roles: ["SUPER_ADMIN", "HOD", "FACULTY"] },
  { key: "projects", label: "Student Projects", roles: ["SUPER_ADMIN", "HOD", "FACULTY"] },
  { key: "placements", label: "Placement Records", roles: ["SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR"] },
  { key: "enquiries", label: "Contact Enquiries", roles: ["SUPER_ADMIN", "HOD"] },
  { key: "users", label: "Users & RBAC", roles: ["SUPER_ADMIN"] },
  { key: "settings", label: "Settings & Audit", roles: ["SUPER_ADMIN"] },
  { key: "exports", label: "Reports & Exports", roles: ["SUPER_ADMIN", "HOD", "PLACEMENT_COORDINATOR"] }
];

export const ContentAndQuestionBankPanel: React.FC = () => {
  const { user } = useAuth();
  const [tab, setTab] = useState<TabKey>("mcq");
  const [notice, setNotice] = useState<{ text: string; isError: boolean } | null>(null);

  const allowedTabs = useMemo(
    () => TAB_META.filter((t) => (user ? t.roles.includes(user.role) : false)),
    [user]
  );
  const activeTab = allowedTabs.some((t) => t.key === tab) ? tab : allowedTabs[0]?.key;

  const notify: Notify = (text, isError = false) => setNotice({ text, isError });

  if (!user) return null;

  if (allowedTabs.length === 0) {
    return <div className="card-university text-sm text-mutedtext">Your role does not have content management permissions.</div>;
  }

  return (
    <div className="space-y-5">
      <div className="card-university !p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-heading text-xl font-bold text-navy">Content &amp; Question Bank</h2>
            <p className="text-xs text-mutedtext">Manage academic content, assessments, CMS records and exports for the Department of AI&amp;ML.</p>
          </div>
          <span className="rounded-full bg-lightblue px-3 py-1 text-[11px] font-bold text-royal">{user.role.replace("_", " ")}</span>
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {allowedTabs.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => { setTab(t.key); setNotice(null); }}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                activeTab === t.key ? "bg-royal text-white shadow-sm" : "bg-bggray text-darktext hover:bg-lightblue hover:text-royal"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {notice && <StatusBanner text={notice.text} isError={notice.isError} />}

      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={activeTab}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
        >
          {activeTab === "mcq" && <McqBankTab notify={notify} />}
          {activeTab === "coding" && <CodingProblemsTab notify={notify} />}
          {activeTab === "events" && <EventsTab notify={notify} />}
          {activeTab === "announcements" && <AnnouncementsTab notify={notify} />}
          {activeTab === "publications" && <PublicationsTab notify={notify} />}
          {activeTab === "projects" && <ProjectsTab notify={notify} />}
          {activeTab === "placements" && <PlacementsTab notify={notify} />}
          {activeTab === "enquiries" && <EnquiriesTab notify={notify} />}
          {activeTab === "users" && <UsersRolesTab notify={notify} />}
          {activeTab === "settings" && <SettingsAuditTab notify={notify} />}
          {activeTab === "exports" && <ExportsTab notify={notify} />}
        </motion.div>
      </AnimatePresence>
    </div>
  );
};
