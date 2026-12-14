import React, { useEffect, useState } from "react";
import "../coding/monacoSetup";
import Editor from "@monaco-editor/react";
import { AnimatePresence, motion } from "framer-motion";
import { apiRequest } from "../services/api";
import { Clock, Flag, CheckCircle2, Play, Send } from "lucide-react";
import { StaggerGrid, StaggerItem } from "../components/MotionWrappers";

export const McqExamRunner: React.FC = () => {
  const [exams, setExams] = useState<any[]>([]);
  const [active, setActive] = useState<any>(null);
  const [sectionTab, setSectionTab] = useState<"MCQ" | "CODING">("MCQ");
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState<Record<number, string | null>>({});
  const [marked, setMarked] = useState<Record<number, boolean>>({});
  const [visited, setVisited] = useState<Record<number, boolean>>({ 0: true });
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [violations, setViolations] = useState(0);
  const [proctorWarning, setProctorWarning] = useState("");

  // Combined exam coding state
  const [cIdx, setCIdx] = useState(0);
  const [cLang, setCLang] = useState<"c" | "python" | "java">("python");
  const [cCode, setCCode] = useState("");
  const [cOut, setCOut] = useState<any>(null);

  useEffect(() => {
    apiRequest("/examinations/exams").then((d) => setExams(d.exams || [])).catch(() => {});
  }, []);

  useEffect(() => {
    if (!active || secondsLeft <= 0) return;
    const t = window.setInterval(() => {
      setSecondsLeft((s) => {
        if (s <= 1) {
          window.clearInterval(t);
          submitExam();
          return 0;
        }
        return s - 1;
      });
    }, 1000);
    return () => window.clearInterval(t);
  }, [active]);


  useEffect(() => {
    if (!active) return;
    const onVisibility = async () => {
      if (document.hidden) {
        try {
          const res = await apiRequest(`/examinations/attempts/${active.attempt_id}/proctor-event`, {
            method: "POST",
            body: JSON.stringify({ event_type: "TAB_SWITCH", details: "Student switched browser tab during exam" })
          });
          setViolations(res.violation_count);
          setProctorWarning(`Proctoring Warning: Tab switch detected (${res.violation_count}/5).`);
          if (res.auto_submit_recommended) submitExam();
        } catch {}
      }
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [active]);

  const startExam = async (examId: number) => {
    const data = await apiRequest(`/examinations/exams/${examId}/start`, { method: "POST" });
    setActive(data);
    setSectionTab(data.questions?.length > 0 ? "MCQ" : "CODING");
    setIdx(0);
    setAnswers({});
    setMarked({});
    setVisited({ 0: true });
    setResult(null);
    setConfirmOpen(false);
    setViolations(0);
    setProctorWarning("");
    document.documentElement.requestFullscreen?.().catch(() => {});
    setSecondsLeft((data.exam.duration_minutes || 30) * 60);
    if (data.coding_problems?.[0]) {
      setCIdx(0);
      setCCode(data.coding_problems[0].starter_code?.python || "");
    }
  };

  const selectOption = async (qId: number, opt: string | null) => {
    setAnswers((prev) => ({ ...prev, [qId]: opt }));
    await apiRequest(`/examinations/attempts/${active.attempt_id}/answer`, {
      method: "POST",
      body: JSON.stringify({ question_id: qId, selected_option: opt, is_marked_for_review: !!marked[qId] })
    });
  };

  const toggleReview = async (qId: number) => {
    const next = !marked[qId];
    setMarked((prev) => ({ ...prev, [qId]: next }));
    await apiRequest(`/examinations/attempts/${active.attempt_id}/answer`, {
      method: "POST",
      body: JSON.stringify({ question_id: qId, selected_option: answers[qId] || null, is_marked_for_review: next })
    });
  };

  const submitCodingPart = async (sampleOnly: boolean) => {
    const prob = active.coding_problems[cIdx];
    if (!prob) return;
    const res = await apiRequest("/coding/submit", {
      method: "POST",
      body: JSON.stringify({
        problem_id: prob.id,
        attempt_id: active.attempt_id,
        language: cLang,
        source_code: cCode,
        run_sample_only: sampleOnly
      })
    });
    setCOut(res);
  };

  const submitExam = async () => {
    if (!active) return;
    setConfirmOpen(false);
    setViolations(0);
    setProctorWarning("");
    document.documentElement.requestFullscreen?.().catch(() => {});
    const res = await apiRequest(`/examinations/attempts/${active.attempt_id}/submit`, { method: "POST" });
    setResult(res);
    setActive(null);
  };

  if (result) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 18, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
        className="card-university max-w-2xl mx-auto space-y-4"
      >
        <div className="flex items-center gap-2 text-emerald-700 font-heading text-xl font-bold">
          <motion.span
            initial={{ scale: 0, rotate: -20 }}
            animate={{ scale: 1, rotate: 0 }}
            transition={{ type: "spring", stiffness: 260, damping: 16, delay: 0.15 }}
            className="inline-flex"
          >
            <CheckCircle2 className="h-6 w-6" />
          </motion.span>
          Examination Submitted &amp; Evaluated
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
          {[
            { label: "Total Score", value: `${result.total_score}/${result.max_score}`, tone: "text-navy" },
            { label: "Percentage", value: `${result.percentage}%`, tone: "text-royal" },
            { label: "MCQ / Coding", value: `${result.mcq_score} / ${result.coding_score}`, tone: "text-navy" },
            { label: "Result", value: result.passed ? "PASS" : "FAIL", tone: result.passed ? "text-emerald-700" : "text-red-600" }
          ].map((item, i) => (
            <motion.div
              key={item.label}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, delay: 0.18 + i * 0.07, ease: [0.22, 1, 0.36, 1] }}
              className="rounded-lg bg-bggray p-3"
            >
              <div className="text-xs text-mutedtext">{item.label}</div>
              <div className={`text-xl font-bold ${item.tone}`}>{item.value}</div>
            </motion.div>
          ))}
        </div>
        <button onClick={() => setResult(null)} className="btn-primary">Back to Examinations</button>
      </motion.div>
    );
  }

  if (!active) {
    return (
      <div className="space-y-4">
        <motion.h2
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
          className="font-heading text-xl font-bold text-navy"
        >
          Available Placement, MCQ &amp; Combined Examinations
        </motion.h2>
        {exams.length === 0 ? (
          <div className="card-university text-sm text-mutedtext">No published examinations available yet.</div>
        ) : (
          <StaggerGrid className="grid gap-4 md:grid-cols-2">
            {exams.map((ex, i) => (
              <StaggerItem key={ex.id} delay={i * 0.05} className="h-full">
                <div className="card-university flex h-full flex-col justify-between">
                  <div>
                    <span className="rounded-full bg-lightblue px-2.5 py-0.5 text-xs font-semibold text-royal">{ex.exam_mode}</span>
                    <h3 className="mt-2 font-heading text-lg font-bold text-navy">{ex.title}</h3>
                    <p className="mt-1 text-xs text-mutedtext">{ex.question_count} Questions • {ex.duration_minutes} mins • {ex.total_marks} Marks</p>
                  </div>
                  <motion.button
                    whileHover={{ y: -1 }}
                    whileTap={{ scale: 0.98 }}
                    onClick={() => startExam(ex.id)}
                    className="mt-4 btn-primary"
                  >
                    Start Examination
                  </motion.button>
                </div>
              </StaggerItem>
            ))}
          </StaggerGrid>
        )}
      </div>
    );
  }

  const q = active.questions[idx];
  const mins = String(Math.floor(secondsLeft / 60)).padStart(2, "0");
  const secs = String(secondsLeft % 60).padStart(2, "0");
  const hasCoding = (active.coding_problems || []).length > 0;
  const cProb = active.coding_problems?.[cIdx];

  const blockCopyPaste = async (e: React.ClipboardEvent | React.MouseEvent, type: string) => {
    e.preventDefault();
    if (!active) return;
    try {
      const res = await apiRequest(`/examinations/attempts/${active.attempt_id}/proctor-event`, {
        method: "POST",
        body: JSON.stringify({ event_type: type, details: "Clipboard/context-menu attempt blocked" })
      });
      setProctorWarning(`Security Alert: ${type} blocked (${res.violation_count}/5).`);
    } catch {}
  };

  return (
    <div className="space-y-4" onContextMenu={(e) => blockCopyPaste(e, "RIGHT_CLICK")} onCopy={(e) => blockCopyPaste(e, "COPY_ATTEMPT")} onPaste={(e) => blockCopyPaste(e, "PASTE_ATTEMPT")}>
      <AnimatePresence>
        {proctorWarning && (
          <motion.div
            key={proctorWarning}
            initial={{ opacity: 0, y: -8, scale: 0.995 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
            className="rounded-lg bg-red-50 border border-red-200 px-4 py-2 text-xs font-semibold text-red-700"
          >
            {proctorWarning}
          </motion.div>
        )}
      </AnimatePresence>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-white p-4 border border-slate-200">
        <div className="flex items-center gap-2">
          <h2 className="font-heading text-base font-bold text-navy">{active.exam.title}</h2>
          {hasCoding && active.questions.length > 0 && (
            <div className="ml-4 flex gap-1.5">
              <button onClick={() => setSectionTab("MCQ")} className={`rounded-md px-3 py-1 text-xs font-semibold transition-all duration-200 ${sectionTab === "MCQ" ? "bg-royal text-white shadow-sm" : "bg-slate-100 hover:bg-slate-200"}`}>MCQ Section</button>
              <button onClick={() => setSectionTab("CODING")} className={`rounded-md px-3 py-1 text-xs font-semibold transition-all duration-200 ${sectionTab === "CODING" ? "bg-royal text-white shadow-sm" : "bg-slate-100 hover:bg-slate-200"}`}>Coding Section</button>
            </div>
          )}
        </div>
        <div className="flex items-center gap-3">
          <motion.div
            animate={secondsLeft <= 60 && secondsLeft > 0 ? { scale: [1, 1.04, 1] } : { scale: 1 }}
            transition={secondsLeft <= 60 && secondsLeft > 0 ? { duration: 1, repeat: Infinity, ease: "easeInOut" } : { duration: 0.2 }}
            className={`flex items-center gap-2 rounded-lg px-3 py-1.5 font-mono text-sm font-bold text-white transition-colors ${secondsLeft <= 60 ? "bg-red-600 ring-2 ring-red-300" : "bg-navy"}`}
          >
            <Clock className="h-4 w-4 text-blue-300" /> {mins}:{secs}
          </motion.div>
          <button onClick={() => setConfirmOpen(true)} className="btn-navy !py-2">Submit Exam</button>
        </div>
      </div>

      {sectionTab === "MCQ" ? (
        <div className="grid gap-6 lg:grid-cols-4">
          <div className="lg:col-span-3 card-university space-y-5 overflow-hidden">
            <AnimatePresence mode="wait" initial={false}>
              {q && (
                <motion.div
                  key={q.id}
                  initial={{ opacity: 0, x: 16 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -16 }}
                  transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
                  className="space-y-4"
                >
                <div className="text-xs font-semibold text-royal">{q.category_name} • Question {idx + 1} of {active.questions.length}</div>
                <p className="text-base font-medium text-darktext">{q.statement}</p>
                <div className="space-y-2.5">
                  {(["A", "B", "C", "D"] as const).map((letter) => {
                    const label = q[`option_${letter.toLowerCase()}`];
                    const selected = answers[q.id] === letter;
                    return (
                      <motion.button
                        key={letter}
                        type="button"
                        whileTap={{ scale: 0.99 }}
                        onClick={() => selectOption(q.id, letter)}
                        className={`flex w-full items-center gap-3 rounded-lg border p-3.5 text-left text-sm transition-all duration-200 ${
                          selected ? "border-royal bg-lightblue font-semibold text-navy shadow-sm" : "border-slate-200 hover:border-royal/50 hover:bg-bggray/60"
                        }`}
                      >
                        <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold transition-colors ${selected ? "bg-royal text-white" : "bg-slate-100 text-darktext"}`}>{letter}</span>
                        <span>{label}</span>
                      </motion.button>
                    );
                  })}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-4 border-t border-slate-100">
                  <div className="flex gap-2">
                    <button type="button" onClick={() => toggleReview(q.id)} className="btn-outline !py-2 !px-3 !text-xs">
                      <Flag className="h-3.5 w-3.5" /> {marked[q.id] ? "Unmark Review" : "Mark for Review"}
                    </button>
                    <button type="button" onClick={() => selectOption(q.id, null)} className="btn-outline !py-2 !px-3 !text-xs">Clear</button>
                  </div>
                  <div className="flex gap-2">
                    <button disabled={idx === 0} onClick={() => { setIdx(idx - 1); setVisited({ ...visited, [idx - 1]: true }); }} className="btn-outline !py-2">Previous</button>
                    {idx < active.questions.length - 1 && (
                      <button onClick={() => { setIdx(idx + 1); setVisited({ ...visited, [idx + 1]: true }); }} className="btn-primary !py-2">Next</button>
                    )}
                  </div>
                </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
          <div className="card-university space-y-4">
            <h3 className="font-heading text-sm font-bold text-navy">Question Palette</h3>
            <div className="grid grid-cols-5 gap-2">
              {active.questions.map((item: any, i: number) => {
                const isAns = !!answers[item.id];
                const isMark = !!marked[item.id];
                const isVis = !!visited[i];
                const cls = isMark ? "bg-amber-500 text-white" : isAns ? "bg-emerald-600 text-white" : isVis ? "bg-red-100 text-red-700" : "bg-slate-100 text-mutedtext";
                return (
                  <motion.button whileTap={{ scale: 0.92 }} key={item.id} onClick={() => { setIdx(i); setVisited({ ...visited, [i]: true }); }} className={`h-9 rounded-md text-xs font-bold transition-all duration-200 hover:brightness-95 ${cls}`}>
                    {i + 1}
                  </motion.button>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        cProb && (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card-university space-y-3">
              <h3 className="font-heading text-lg font-bold text-navy">{cProb.title}</h3>
              <p className="text-sm text-darktext">{cProb.description}</p>
              <div className="text-xs text-mutedtext"><strong>Constraints:</strong> {cProb.constraints}</div>
            </div>
            <div className="card-university !p-0 overflow-hidden">
              <div className="flex items-center justify-between bg-bggray px-4 py-2 border-b">
                <select value={cLang} onChange={(e) => { const l = e.target.value as "c" | "python" | "java"; setCLang(l); setCCode(cProb.starter_code?.[l] || ""); }} className="rounded border px-2 py-1 text-xs font-semibold">
                  <option value="c">C (GCC)</option>
                  <option value="python">Python 3</option>
                  <option value="java">Java</option>
                </select>
                <div className="flex gap-2">
                  <button onClick={() => submitCodingPart(true)} className="btn-outline !py-1 !px-2.5 !text-xs"><Play className="h-3 w-3" /> Run</button>
                  <button onClick={() => submitCodingPart(false)} className="btn-primary !py-1 !px-2.5 !text-xs"><Send className="h-3 w-3" /> Submit Code</button>
                </div>
              </div>
              <div className="h-80">
                <Editor height="100%" language={cLang} value={cCode} onChange={(v) => setCCode(v || "")} theme="vs-dark" options={{ minimap: { enabled: false }, fontSize: 13 }} />
              </div>
              {cOut && (
                <motion.div
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
                  className="p-3 text-xs font-semibold text-navy bg-white border-t"
                >
                  Verdict: {cOut.status} ({cOut.passed_cases}/{cOut.total_cases} • {cOut.marks_obtained}/{cOut.max_marks} marks)
                </motion.div>
              )}
            </div>
          </div>
        )
      )}

      <AnimatePresence>
        {confirmOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-navy/60 p-4 backdrop-blur-[2px]"
          >
            <motion.div
              initial={{ opacity: 0, y: 18, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.98 }}
              transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
              className="max-w-md rounded-xl bg-white p-6 shadow-xl space-y-4"
            >
              <h3 className="font-heading text-lg font-bold text-navy">Confirm Examination Submission</h3>
              <p className="text-sm text-mutedtext">
                You have answered {Object.values(answers).filter(Boolean).length} of {active.questions.length} MCQs. Once submitted, answers cannot be modified.
              </p>
              <div className="flex justify-end gap-2">
                <button onClick={() => setConfirmOpen(false)} className="btn-outline">Review Answers</button>
                <button onClick={submitExam} className="btn-primary">Confirm &amp; Submit</button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
