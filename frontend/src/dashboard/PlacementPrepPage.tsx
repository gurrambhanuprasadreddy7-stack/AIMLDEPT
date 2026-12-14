import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowRight,
  Award,
  BarChart3,
  BookOpenCheck,
  CalendarClock,
  CheckCircle2,
  Code2,
  Target,
  TrendingUp,
  TriangleAlert
} from "lucide-react";
import { apiRequest } from "../services/api";
import { FadeInSection, StaggerGrid, StaggerItem } from "../components/MotionWrappers";

const LANGUAGE_LABELS: Record<string, string> = { c: "C (GCC)", python: "Python 3", java: "Java" };

export const PlacementPrepPage: React.FC = () => {
  const [placement, setPlacement] = useState<any>(null);
  const [exams, setExams] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiRequest("/placements-analytics/student/me").catch(() => null),
      apiRequest("/examinations/exams").then((d) => d.exams || []).catch(() => [])
    ]).then(([p, e]) => {
      setPlacement(p);
      setExams(e);
      setLoading(false);
    });
  }, []);

  const available = useMemo(() => {
    const now = Date.now();
    return exams.filter((e) => {
      const start = e.start_time ? new Date(e.start_time).getTime() : 0;
      const end = e.end_time ? new Date(e.end_time).getTime() : Number.MAX_SAFE_INTEGER;
      return e.is_published && now >= start && now <= end;
    });
  }, [exams]);

  const upcoming = useMemo(() => {
    const now = Date.now();
    return exams
      .filter((e) => e.is_published && e.start_time && new Date(e.start_time).getTime() > now)
      .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime());
  }, [exams]);

  const recent = placement?.recent_attempts || [];
  const categoryPerformance = placement?.category_performance || [];
  const codingPerformance = placement?.coding_language_performance || {};
  const weakAreas = placement?.weak_areas || [];

  const recommended = useMemo(() => {
    if (weakAreas.length === 0) return available.slice(0, 3);
    return available
      .filter((exam) => weakAreas.some((w: string) => exam.title?.toLowerCase().includes(w.toLowerCase())))
      .concat(available)
      .filter((exam, index, arr) => arr.findIndex((x) => x.id === exam.id) === index)
      .slice(0, 3);
  }, [available, weakAreas]);

  if (loading) {
    return <div className="card-university text-sm text-mutedtext">Loading placement preparation dashboard...</div>;
  }

  return (
    <div className="space-y-6">
      <motion.div
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
        className="relative overflow-hidden rounded-2xl border border-line bg-navy p-6 text-white sm:p-7"
      >
        <div className="aurora-blob -right-10 top-0 h-48 w-48 bg-royal/40" aria-hidden="true" />
        <div className="aurora-blob -left-12 bottom-0 h-40 w-40 bg-sky-400/25" aria-hidden="true" style={{ animationDelay: "-7s" }} />
        <div className="relative flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-[0.22em] text-blue-300">Placement Preparation</div>
            <h2 className="mt-2 font-heading text-2xl font-bold">Your placement readiness, in one view.</h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-300">
              Performance is calculated from your evaluated MCQ and coding assessments. Practice consistently, review
              weak areas, and track improvement over time.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link to="/student/mcq-exams" className="btn-primary !text-xs">
              <BookOpenCheck className="h-3.5 w-3.5" /> Take MCQ Test
            </Link>
            <Link
              to="/student/coding-exams"
              className="inline-flex items-center gap-2 rounded-xl border border-white/30 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-white hover:text-navy"
            >
              <Code2 className="h-3.5 w-3.5" /> Coding Practice
            </Link>
          </div>
        </div>
      </motion.div>

      <StaggerGrid className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StaggerItem>
          <div className="card-university h-full">
            <div className="flex items-center justify-between text-mutedtext">
              <span className="text-xs font-medium">Best Score</span>
              <Award className="h-4 w-4 text-royal" />
            </div>
            <div className="mt-2 font-heading text-3xl font-bold text-navy">{placement?.best_score_percentage ?? 0}%</div>
            <div className="mt-1 text-[11px] text-mutedtext">Across evaluated attempts</div>
          </div>
        </StaggerItem>
        <StaggerItem>
          <div className="card-university h-full">
            <div className="flex items-center justify-between text-mutedtext">
              <span className="text-xs font-medium">Average Score</span>
              <TrendingUp className="h-4 w-4 text-royal" />
            </div>
            <div className="mt-2 font-heading text-3xl font-bold text-navy">{placement?.average_score_percentage ?? 0}%</div>
            <div className="mt-1 text-[11px] text-mutedtext">All completed assessments</div>
          </div>
        </StaggerItem>
        <StaggerItem>
          <div className="card-university h-full">
            <div className="flex items-center justify-between text-mutedtext">
              <span className="text-xs font-medium">Completed Tests</span>
              <CheckCircle2 className="h-4 w-4 text-royal" />
            </div>
            <div className="mt-2 font-heading text-3xl font-bold text-navy">{placement?.completed_tests_count ?? 0}</div>
            <div className="mt-1 text-[11px] text-mutedtext">Evaluated examination attempts</div>
          </div>
        </StaggerItem>
        <StaggerItem>
          <div className="card-university h-full">
            <div className="flex items-center justify-between text-mutedtext">
              <span className="text-xs font-medium">Available Now</span>
              <CalendarClock className="h-4 w-4 text-royal" />
            </div>
            <div className="mt-2 font-heading text-3xl font-bold text-navy">{available.length}</div>
            <div className="mt-1 text-[11px] text-mutedtext">Published and within the exam window</div>
          </div>
        </StaggerItem>
      </StaggerGrid>

      <StaggerGrid className="grid gap-6 lg:grid-cols-12">
        <StaggerItem className="lg:col-span-7">
          <section className="card-university h-full">
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-2 font-heading text-base font-bold text-navy">
                <BarChart3 className="h-4 w-4 text-royal" /> Subject &amp; Category Performance
              </h3>
              <span className="text-[11px] text-mutedtext">Accuracy %</span>
            </div>
            {categoryPerformance.length === 0 ? (
              <p className="mt-4 text-sm leading-6 text-mutedtext">
                Complete an MCQ examination to unlock category-level accuracy, weak-area detection, and recommendations.
              </p>
            ) : (
              <div className="mt-5 space-y-4">
                {categoryPerformance.map((c: any, index: number) => (
                  <div key={c.category}>
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-darktext">{c.category}</span>
                      <span className={c.accuracy < 60 ? "font-bold text-amber-700" : "font-bold text-royal"}>
                        {c.accuracy}%
                      </span>
                    </div>
                    <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-bggray">
                      <motion.div
                        initial={{ width: 0 }}
                        whileInView={{ width: `${Math.max(2, Math.min(100, c.accuracy))}%` }}
                        viewport={{ once: true }}
                        transition={{ duration: 0.9, delay: index * 0.07, ease: [0.22, 1, 0.36, 1] }}
                        className={`h-2 rounded-full ${c.accuracy < 60 ? "bg-amber-500" : "bg-royal"}`}
                      />
                    </div>
                    <div className="mt-1 text-[10px] text-mutedtext">{c.attempted} question(s) evaluated</div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </StaggerItem>

        <StaggerItem className="lg:col-span-5">
          <section className="card-university h-full">
          <h3 className="flex items-center gap-2 font-heading text-base font-bold text-navy">
            <Target className="h-4 w-4 text-royal" /> Weak Areas &amp; Recommendations
          </h3>
          {weakAreas.length === 0 ? (
            <p className="mt-4 text-sm leading-6 text-mutedtext">
              No weak areas are currently flagged. Keep practising to maintain your performance across categories.
            </p>
          ) : (
            <div className="mt-4">
              <p className="text-xs text-mutedtext">Categories below 60% accuracy:</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {weakAreas.map((w: string) => (
                  <span key={w} className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800">
                    <TriangleAlert className="h-3.5 w-3.5" /> {w}
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="mt-5 border-t border-line pt-4">
            <h4 className="text-xs font-bold uppercase tracking-wide text-mutedtext">Coding Language Readiness</h4>
            <div className="mt-3 grid grid-cols-3 gap-2">
              {(["c", "python", "java"] as const).map((lang) => {
                const stat = codingPerformance[lang] || { submissions: 0, accepted: 0 };
                const rate = stat.submissions ? Math.round((stat.accepted / stat.submissions) * 100) : 0;
                return (
                  <div key={lang} className="rounded-lg border border-line bg-bggray p-3 text-center">
                    <div className="text-[11px] font-bold uppercase text-navy">{LANGUAGE_LABELS[lang]}</div>
                    <div className="mt-1 font-heading text-lg font-bold text-royal">{rate}%</div>
                    <div className="text-[10px] text-mutedtext">{stat.accepted}/{stat.submissions} accepted</div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
        </StaggerItem>
      </StaggerGrid>

      <FadeInSection className="card-university">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="flex items-center gap-2 font-heading text-base font-bold text-navy">
            <BookOpenCheck className="h-4 w-4 text-royal" /> Recommended Practice Tests
          </h3>
          <Link to="/student/mcq-exams" className="text-xs font-semibold text-royal hover:underline">
            All assessments →
          </Link>
        </div>
        {recommended.length === 0 ? (
          <p className="mt-4 text-sm leading-6 text-mutedtext">
            No assessments are currently open. Upcoming examinations and assigned mock tests will appear here.
          </p>
        ) : (
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            {recommended.map((exam: any) => (
              <div key={exam.id} className="rounded-xl border border-line bg-bggray p-4 transition-all duration-300 hover:-translate-y-0.5 hover:border-royal/30 hover:bg-lightblue/50">
                <div className="text-[11px] font-bold uppercase tracking-wide text-royal">{exam.exam_mode}</div>
                <h4 className="mt-1 font-heading text-sm font-bold text-navy">{exam.title}</h4>
                <p className="mt-1.5 text-xs text-mutedtext">
                  {exam.question_count} questions • {exam.duration_minutes} min • {exam.total_marks} marks
                </p>
                <Link to="/student/mcq-exams" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-royal hover:underline">
                  Start practice <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ))}
          </div>
        )}
      </FadeInSection>

      <StaggerGrid className="grid gap-6 lg:grid-cols-12">
        <StaggerItem className="lg:col-span-7">
          <section className="card-university h-full">
            <h3 className="font-heading text-base font-bold text-navy">Recent Assessment Results</h3>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-bggray text-xs uppercase text-mutedtext">
                  <tr>
                    <th className="p-3">Assessment</th>
                    <th className="p-3">Mode</th>
                    <th className="p-3">Score</th>
                    <th className="p-3">%</th>
                    <th className="p-3">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {recent.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="p-4 text-xs text-mutedtext">
                        No evaluated attempts yet.
                      </td>
                    </tr>
                  ) : (
                    recent.map((r: any) => (
                      <tr key={r.id} className="transition-colors hover:bg-lightblue/40">
                        <td className="p-3 font-semibold text-darktext">{r.exam_title}</td>
                        <td className="p-3 text-xs">{r.exam_mode}</td>
                        <td className="p-3">{r.total_score}/{r.max_score}</td>
                        <td className="p-3 font-bold text-navy">{r.percentage}%</td>
                        <td className="p-3">
                          <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${r.passed ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>
                            {r.passed ? "PASS" : "FAIL"}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            <Link to="/student/results" className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-royal hover:underline">
              Full results &amp; analytics <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </section>
        </StaggerItem>

        <StaggerItem className="lg:col-span-5">
          <section className="card-university h-full">
          <h3 className="flex items-center gap-2 font-heading text-base font-bold text-navy">
            <CalendarClock className="h-4 w-4 text-royal" /> Upcoming Assessments
          </h3>
          {upcoming.length === 0 ? (
            <p className="mt-3 text-sm leading-6 text-mutedtext">No upcoming examinations have been scheduled for you.</p>
          ) : (
            <div className="mt-3 divide-y divide-line">
              {upcoming.slice(0, 5).map((exam: any) => (
                <div key={exam.id} className="py-3">
                  <div className="text-sm font-semibold text-navy">{exam.title}</div>
                  <div className="mt-0.5 text-xs text-mutedtext">
                    Opens {new Date(exam.start_time).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}
                  </div>
                  <div className="text-xs text-mutedtext">
                    {exam.question_count} questions • {exam.duration_minutes} minutes
                  </div>
                </div>
              ))}
            </div>
          )}
          </section>
        </StaggerItem>
      </StaggerGrid>
    </div>
  );
};
