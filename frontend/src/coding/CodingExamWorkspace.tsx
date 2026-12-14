import React, { useEffect, useState } from "react";
import "./monacoSetup";
import Editor from "@monaco-editor/react";
import { AnimatePresence, motion } from "framer-motion";
import { Loader2, Play, RotateCcw, Send } from "lucide-react";
import { apiRequest } from "../services/api";

export const CodingExamWorkspace: React.FC = () => {
  const [problems, setProblems] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [language, setLanguage] = useState<"c" | "python" | "java">("python");
  const [code, setCode] = useState("");
  const [running, setRunning] = useState(false);
  const [output, setOutput] = useState<any>(null);

  useEffect(() => {
    apiRequest("/coding/problems").then((d) => {
      const list = d.problems || [];
      setProblems(list);
      if (list[0]) selectProblem(list[0], "python");
    }).catch(() => {});
  }, []);

  const selectProblem = (prob: any, lang: "c" | "python" | "java") => {
    setSelected(prob);
    setLanguage(lang);
    const saved = localStorage.getItem(`vemu_code_${prob.id}_${lang}`);
    setCode(saved ?? prob.starter_code?.[lang] ?? "");
    setOutput(null);
  };

  const handleCodeChange = (val: string | undefined) => {
    const next = val || "";
    setCode(next);
    if (selected) localStorage.setItem(`vemu_code_${selected.id}_${language}`, next);
  };

  const execute = async (sampleOnly: boolean) => {
    if (!selected) return;
    setRunning(true);
    try {
      const res = await apiRequest("/coding/submit", {
        method: "POST",
        body: JSON.stringify({
          problem_id: selected.id,
          language,
          source_code: code,
          run_sample_only: sampleOnly
        })
      });
      setOutput(res);
    } catch (err: any) {
      setOutput({ status: "ERROR", compiler_output: err.message });
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-4" onContextMenu={(e) => e.preventDefault()} onPaste={(e) => { e.preventDefault(); setOutput({ status: "PASTE_BLOCKED", compiler_output: "Copy/Paste is disabled during coding assessments." }); }} onCopy={(e) => e.preventDefault()}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {problems.map((p) => (
            <motion.button
              whileTap={{ scale: 0.97 }}
              key={p.id}
              onClick={() => selectProblem(p, language)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-all duration-200 ${selected?.id === p.id ? "bg-navy text-white shadow-sm" : "bg-white border border-slate-200 text-darktext hover:border-royal/40 hover:text-royal"}`}
            >
              {p.title}
            </motion.button>
          ))}
        </div>
        <span className="text-xs text-mutedtext">Recommended desktop experience for timed coding assessments.</span>
      </div>

      {selected && (
        <div className="grid gap-4 lg:grid-cols-2">
          {/* LEFT PANEL: Problem Statement */}
          <div className="card-university space-y-4 max-h-[75vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h2 className="font-heading text-lg font-bold text-navy">{selected.title}</h2>
              <span className="rounded-full bg-lightblue px-2.5 py-0.5 text-xs font-semibold text-royal">{selected.difficulty} • {selected.total_marks} Marks</span>
            </div>
            <p className="text-sm leading-relaxed text-darktext">{selected.description}</p>
            <div>
              <div className="text-xs font-bold uppercase text-navy">Input Format</div>
              <p className="mt-1 text-xs text-mutedtext">{selected.input_format}</p>
            </div>
            <div>
              <div className="text-xs font-bold uppercase text-navy">Output Format</div>
              <p className="mt-1 text-xs text-mutedtext">{selected.output_format}</p>
            </div>
            <div>
              <div className="text-xs font-bold uppercase text-navy">Constraints</div>
              <p className="mt-1 font-mono text-xs text-mutedtext">{selected.constraints}</p>
            </div>
            <div className="space-y-2">
              <div className="text-xs font-bold uppercase text-navy">Sample Test Cases</div>
              {(selected.sample_test_cases || []).map((tc: any, i: number) => (
                <div key={tc.id} className="rounded-lg bg-bggray p-3 font-mono text-xs space-y-1">
                  <div><strong>Sample Input {i + 1}:</strong><pre className="mt-0.5 whitespace-pre-wrap">{tc.input_data}</pre></div>
                  <div><strong>Sample Output {i + 1}:</strong><pre className="mt-0.5 whitespace-pre-wrap">{tc.expected_output}</pre></div>
                </div>
              ))}
            </div>
          </div>

          {/* RIGHT PANEL: Monaco Editor + Output */}
          <div className="card-university !p-0 overflow-hidden flex flex-col">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-bggray px-4 py-2.5">
              <select
                value={language}
                onChange={(e) => selectProblem(selected, e.target.value as "c" | "python" | "java")}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold"
              >
                <option value="c">C (GCC)</option>
                <option value="python">Python 3</option>
                <option value="java">Java</option>
              </select>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => handleCodeChange(selected.starter_code?.[language] || "")}
                  className="btn-outline !py-1.5 !px-2.5 !text-xs"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Reset
                </button>
                <button disabled={running} onClick={() => execute(true)} className="btn-outline !py-1.5 !px-3 !text-xs">
                  <Play className="h-3.5 w-3.5" /> Run Code
                </button>
                <button disabled={running} onClick={() => execute(false)} className="btn-primary !py-1.5 !px-3 !text-xs">
                  <Send className="h-3.5 w-3.5" /> Submit Code
                </button>
              </div>
            </div>

            <div className="h-[380px] border-b border-slate-200">
              <Editor
                height="100%"
                language={language}
                value={code}
                onChange={handleCodeChange}
                theme="vs-dark"
                options={{ minimap: { enabled: false }, fontSize: 13, automaticLayout: true }}
              />
            </div>

            <div className="p-4 bg-white text-xs space-y-2 max-h-56 overflow-y-auto">
              <div className="font-bold text-navy">Execution Output &amp; Test Case Results</div>
              <AnimatePresence mode="wait" initial={false}>
                {running && (
                  <motion.div
                    key="running"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    className="flex items-center gap-2 text-royal"
                  >
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> Executing in isolated sandbox...
                  </motion.div>
                )}
                {!running && output && (
                  <motion.div
                    key={`${output.status}-${output.passed_cases}-${output.marks_obtained}`}
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
                    className="space-y-2"
                  >
                    <div className="flex flex-wrap gap-3 font-semibold">
                      <span className={output.status === "ACCEPTED" ? "text-emerald-700" : "text-red-600"}>Verdict: {output.status}</span>
                      <span>Passed: {output.passed_cases}/{output.total_cases}</span>
                      <span>Marks: {output.marks_obtained}/{output.max_marks}</span>
                      <span>Time: {output.execution_time_ms} ms</span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${Math.round(((Number(output.passed_cases) || 0) / (Number(output.total_cases) || 1)) * 100)}%` }}
                        transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                        className={`h-1.5 rounded-full ${output.status === "ACCEPTED" ? "bg-emerald-500" : "bg-amber-500"}`}
                      />
                    </div>
                    {output.compiler_output && (
                      <pre className="rounded bg-red-50 p-2 text-red-800 whitespace-pre-wrap">{output.compiler_output}</pre>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
