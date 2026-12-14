import React, { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowUp, Award, ChevronDown, Cloud, Cpu, Menu, Search, ShieldCheck, X, Zap } from "lucide-react";
import { apiRequest } from "../services/api";
import { VemuLogo } from "../components/VemuLogo";
import { usePageMeta } from "../hooks/usePageMeta";
import { PageTransition, ScrollToTop } from "../components/PageTransition";
import { ScrollProgress } from "../components/ScrollProgress";

const NAV_ITEMS = [
  { to: "/", label: "Home" },
  { to: "/about", label: "About" },
  {
    to: "/academics",
    label: "Academics",
    children: [
      { to: "/academics", label: "B.Tech AI&ML & Syllabus" },
      { to: "/faculty", label: "Faculty Directory" },
      { to: "/laboratories", label: "Laboratories" }
    ]
  },
  { to: "/research", label: "Research" },
  { to: "/placements", label: "Placements" },
  {
    to: "/student-activities",
    label: "Campus Life",
    children: [
      { to: "/student-activities", label: "Student Activities & Projects" },
      { to: "/events", label: "Events & Announcements" },
      { to: "/gallery", label: "Photo & Video Gallery" }
    ]
  },
  { to: "/contact", label: "Contact" }
];

const MOBILE_NAV_ITEMS = NAV_ITEMS.flatMap((item) => [
  { to: item.to, label: item.label, child: false },
  ...(item.children ?? [])
    .filter((sub) => sub.to !== item.to)
    .map((sub) => ({ ...sub, child: true }))
]);

const PAGE_META: Record<string, { title: string; description: string }> = {
  "/": {
    title: "VEMU Institute of Technology — Department of AI&ML",
    description:
      "Official departmental website of the Department of Artificial Intelligence and Machine Learning at VEMU Institute of Technology. Explore academics, faculty, laboratories, research, placements, and student life."
  },
  "/about": {
    title: "About the Department — VEMU AI&ML",
    description:
      "Vision, mission, objectives, core values, academic strengths, and learning environment of the Department of AI&ML at VEMU Institute of Technology."
  },
  "/academics": {
    title: "Academics & Curriculum — VEMU AI&ML",
    description:
      "B.Tech AI&ML program overview, PEOs, POs, PSOs, curriculum, syllabus, academic regulations, timetables, and downloadable study resources."
  },
  "/faculty": {
    title: "Faculty Directory — VEMU AI&ML",
    description:
      "Meet the faculty of the Department of Artificial Intelligence and Machine Learning at VEMU Institute of Technology."
  },
  "/laboratories": {
    title: "Laboratories — VEMU AI&ML",
    description:
      "Explore the AI, Machine Learning, Deep Learning, Computer Vision, Programming, and Data Science laboratories."
  },
  "/research": {
    title: "Research & Innovation — VEMU AI&ML",
    description:
      "Faculty and student research in AI, machine learning, deep learning, NLP, computer vision, data science, generative AI, robotics, and intelligent automation."
  },
  "/student-activities": {
    title: "Student Activities & Projects — VEMU AI&ML",
    description:
      "Technical clubs, hackathons, coding competitions, workshops, internships, certifications, and the student project showcase."
  },
  "/placements": {
    title: "Placements & Career Development — VEMU AI&ML",
    description:
      "Verified placement records, internship opportunities, aptitude and technical training, mock interviews, and career guidance."
  },
  "/events": {
    title: "Events & Announcements — VEMU AI&ML",
    description:
      "Upcoming and previous department workshops, hackathons, guest lectures, FDPs, industrial visits, and announcements."
  },
  "/gallery": {
    title: "Photo & Video Gallery — VEMU AI&ML",
    description:
      "Campus photography, laboratory highlights, workshops, hackathons, student activities, and department celebrations."
  },
  "/contact": {
    title: "Contact the Department — VEMU AI&ML",
    description:
      "Contact the Department of Artificial Intelligence and Machine Learning at VEMU Institute of Technology."
  }
};

export const PublicLayout: React.FC = () => {
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<any>(null);
  const [showToTop, setShowToTop] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onScroll = () => setShowToTop(window.scrollY > 640);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const meta = useMemo(() => {
    if (PAGE_META[location.pathname]) return PAGE_META[location.pathname];
    if (location.pathname.startsWith("/faculty/")) {
      return {
        title: "Faculty Profile — VEMU AI&ML",
        description: "Faculty profile at the Department of Artificial Intelligence and Machine Learning, VEMU Institute of Technology."
      };
    }
    if (location.pathname.startsWith("/laboratories/")) {
      return {
        title: "Laboratory — VEMU AI&ML",
        description: "Laboratory facilities at the Department of Artificial Intelligence and Machine Learning, VEMU Institute of Technology."
      };
    }
    return PAGE_META["/"];
  }, [location.pathname]);

  usePageMeta({ title: meta.title, description: meta.description });

  const runSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim().length < 2) return;
    const data = await apiRequest(`/public/search?q=${encodeURIComponent(query.trim())}`);
    setResults(data);
  };

  return (
    <div className="min-h-screen flex flex-col bg-bggray text-darktext">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <ScrollProgress />
      <ScrollToTop />

      <div className="bg-navy-900 text-white">
        <div className="mx-auto flex max-w-campus flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-1.5 text-[11px] sm:px-6 sm:text-xs lg:px-10">
          <span className="hidden font-medium tracking-wide text-slate-300 sm:inline">
            VEMU Institute of Technology <span className="mx-2 text-slate-600">|</span> Department of AI &amp; Machine Learning
          </span>
          <div className="flex items-center gap-4">
            <Link to="/student/login" className="font-medium text-blue-200 transition hover:text-white">
              Student Portal
            </Link>
            <span className="h-3 w-px bg-white/20" aria-hidden="true" />
            <Link to="/login" className="font-medium text-blue-200 transition hover:text-white">
              Faculty / HOD / Admin
            </Link>
          </div>
        </div>
      </div>

      <header className="relative overflow-hidden border-b border-white/10 bg-navy text-white">
        <div
          className="pointer-events-none absolute inset-0"
          aria-hidden="true"
          style={{
            backgroundImage:
              "radial-gradient(circle at 88% 40%, rgba(22,119,255,0.32) 0%, rgba(22,119,255,0) 42%), linear-gradient(115deg, rgba(255,255,255,0.04) 0%, rgba(255,255,255,0) 45%)"
          }}
        />
        <div
          className="aurora-blob -left-16 top-0 h-48 w-48 bg-royal/50"
          aria-hidden="true"
          style={{ animationDelay: "-4s" }}
        />
        <div
          className="aurora-blob right-24 top-0 h-56 w-56 bg-sky-400/30"
          aria-hidden="true"
          style={{ animationDelay: "-9s" }}
        />
        <div className="pointer-events-none absolute -right-8 top-1/2 hidden -translate-y-1/2 text-white/[0.05] lg:block" aria-hidden="true">
          <Cpu className="h-52 w-52 animate-float-slow" strokeWidth={0.75} />
        </div>
        <div className="absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-royal/70 to-transparent" aria-hidden="true" />

        <div className="relative mx-auto flex max-w-campus items-center gap-3 px-4 py-4 sm:gap-5 sm:px-6 lg:px-10 lg:py-5">
          <Link to="/" className="group flex shrink-0 items-center gap-3" aria-label="VEMU Institute of Technology — Department of AI and ML home">
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-white p-1.5 shadow-lg ring-1 ring-white/40 transition-transform duration-500 group-hover:-translate-y-0.5 group-hover:rotate-3 group-hover:scale-105 lg:h-16 lg:w-16">
              <VemuLogo className="h-full w-full" />
            </span>
            <span className="block">
              <span className="block font-heading text-lg font-extrabold leading-none tracking-tight sm:text-2xl lg:text-3xl">
                VEMU
              </span>
              <span className="mt-1 hidden text-[9px] font-semibold uppercase tracking-[0.22em] text-blue-200 sm:block lg:text-[10px]">
                Institute of Technology
              </span>
              <span className="mt-0.5 hidden text-[9px] font-semibold uppercase tracking-[0.16em] text-amber-300/90 sm:block">
                Estd. 2008 • P.Kothakota
              </span>
            </span>
          </Link>

          <span className="hidden h-14 w-px shrink-0 bg-white/25 md:block" aria-hidden="true" />

          <div className="min-w-0 flex-1">
            <div className="text-[9px] font-semibold uppercase tracking-[0.24em] text-blue-200 sm:text-[10px]">
              Department of
            </div>
            <Link
              to="/about"
              className="mt-0.5 block font-heading text-sm font-bold leading-snug text-white transition hover:text-blue-100 sm:text-lg lg:text-[22px]"
            >
              Artificial Intelligence &amp; Machine Learning
            </Link>
            <p className="mt-1 hidden text-[11px] italic leading-5 text-[#9CC7FF] sm:block">
              &ldquo;Empowering Future Innovators Through Artificial Intelligence and Machine Learning.&rdquo;
            </p>
          </div>

          <div className="hidden shrink-0 items-center gap-3 xl:flex">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl border border-white/15 bg-white/5 text-[#9CC7FF]">
              <Cpu className="h-5 w-5 animate-pulse-soft" />
            </span>
            <div className="text-right">
              <div className="text-xs font-semibold tracking-wide text-white">Learn • Innovate • Excel</div>
              <div className="mt-0.5 text-[10px] text-blue-300">AI &amp; ML Department</div>
            </div>
          </div>
        </div>
      </header>

      <div className="sticky top-0 z-40 bg-royal shadow-lg">
        <div className="mx-auto flex max-w-campus items-center justify-between gap-3 px-3 sm:px-6 lg:px-10">
          <span className="py-2.5 text-[11px] font-bold uppercase tracking-[0.18em] text-blue-50/90 xl:hidden">
            Department Menu
          </span>
          <nav className="hidden items-center gap-0.5 xl:flex" aria-label="Primary navigation">
            {NAV_ITEMS.map((item) => (
              <div key={item.label} className="group relative">
                <NavLink
                  to={item.to}
                  end={item.to === "/"}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-1 rounded-md px-2.5 py-3 text-[12.5px] font-semibold transition-all duration-200 hover:-translate-y-px ${
                      isActive
                        ? "bg-navy/35 text-white shadow-inner"
                        : "text-blue-50/90 hover:bg-white/10 hover:text-white"
                    }`
                  }
                >
                  {item.label}
                  {item.children && <ChevronDown className="h-3 w-3 opacity-70" />}
                </NavLink>
                {item.children && (
                  <div className="invisible absolute left-0 top-full z-50 w-60 origin-top-left translate-y-1 scale-95 rounded-lg border border-line bg-white p-1.5 opacity-0 shadow-xl transition-all duration-200 group-hover:visible group-hover:translate-y-0 group-hover:scale-100 group-hover:opacity-100 group-focus-within:visible group-focus-within:translate-y-0 group-focus-within:scale-100 group-focus-within:opacity-100">
                    {item.children.map((sub) => (
                      <Link
                        key={sub.label}
                        to={sub.to}
                        className="block rounded-md px-3 py-2 text-xs font-medium text-darktext transition hover:bg-lightblue hover:text-royal"
                      >
                        {sub.label}
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </nav>

          <div className="flex items-center gap-2 py-1.5">
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              aria-label="Search department website"
              className="rounded-lg border border-white/30 p-2 text-white transition hover:bg-white/10"
            >
              <Search className="h-4 w-4" />
            </button>
            <Link to="/contact" className="hidden rounded-lg bg-white px-3.5 py-2 text-xs font-bold text-royal shadow-sm transition hover:bg-blue-50 sm:inline-flex">
              Contact
            </Link>
            <button
              type="button"
              onClick={() => setMobileOpen(!mobileOpen)}
              className="rounded-lg border border-white/30 p-2 text-white xl:hidden"
              aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        <AnimatePresence initial={false}>
          {mobileOpen && (
            <motion.div
              key="mobile-nav"
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
              className="overflow-hidden border-t border-white/15 bg-navy xl:hidden"
            >
              <div className="px-4 py-4 sm:px-6">
                <div className="grid grid-cols-2 gap-2">
                  {NAV_ITEMS.map((item, index) => (
                    <motion.div
                      key={item.label}
                      initial={{ opacity: 0, y: -6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: 0.04 * index, duration: 0.25 }}
                    >
                      <NavLink
                        to={item.to}
                        onClick={() => setMobileOpen(false)}
                        className={({ isActive }) =>
                          `block rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                            isActive ? "bg-white text-royal" : "bg-white/5 text-white hover:bg-white/10"
                          }`
                        }
                      >
                        {item.label}
                      </NavLink>
                    </motion.div>
                  ))}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 border-t border-white/15 pt-3">
                  <Link to="/student/login" onClick={() => setMobileOpen(false)} className="btn-primary !bg-white !text-royal !py-2.5 !text-xs hover:!bg-blue-50">
                    Student Portal
                  </Link>
                  <Link
                    to="/login"
                    onClick={() => setMobileOpen(false)}
                    className="inline-flex items-center justify-center rounded-xl border border-white/30 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-white/10"
                  >
                    Staff Login
                  </Link>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <main id="main-content" className="flex-1">
        <PageTransition>
          <Outlet />
        </PageTransition>
      </main>

      <footer className="mt-16 bg-navy text-slate-300">
        <div className="border-b border-slate-800">
          <div className="mx-auto grid max-w-campus grid-cols-1 gap-5 px-4 py-6 sm:grid-cols-2 sm:px-6 lg:grid-cols-4 lg:px-10">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/10 text-[#9CC7FF]">
                <ShieldCheck className="h-5 w-5" />
              </span>
              <div>
                <div className="text-xs font-semibold text-white">Secure &amp; Role-Based Access</div>
                <div className="text-[11px] text-slate-400">JWT sessions with RBAC</div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/10 text-[#9CC7FF]">
                <Zap className="h-5 w-5" />
              </span>
              <div>
                <div className="text-xs font-semibold text-white">Real-Time Analytics</div>
                <div className="text-[11px] text-slate-400">Attendance &amp; exam insights</div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/10 text-[#9CC7FF]">
                <Cloud className="h-5 w-5" />
              </span>
              <div>
                <div className="text-xs font-semibold text-white">Scalable Architecture</div>
                <div className="text-[11px] text-slate-400">API-first academic platform</div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/10 text-[#9CC7FF]">
                <Award className="h-5 w-5" />
              </span>
              <div>
                <div className="text-xs font-semibold text-white">Better Learning, Brighter Future</div>
                <div className="text-[11px] text-slate-400">AI &amp; ML department</div>
              </div>
            </div>
          </div>
        </div>

        <div className="mx-auto grid max-w-campus gap-10 px-4 py-12 sm:px-6 md:grid-cols-2 lg:grid-cols-4 lg:px-10">
          <div className="md:col-span-2">
            <div className="flex items-center gap-3">
              <VemuLogo className="h-11 w-auto" />
              <div>
                <h3 className="font-heading text-base font-bold text-white">VEMU INSTITUTE OF TECHNOLOGY</h3>
                <p className="text-xs text-blue-300">Department of Artificial Intelligence and Machine Learning</p>
              </div>
            </div>
            <p className="mt-4 max-w-md text-sm leading-6 text-slate-400">
              Empowering future innovators through academic rigor, practical laboratory training, placement readiness,
              and applied AI research.
            </p>
            <p className="mt-4 max-w-md text-xs leading-5 text-slate-500">
              Institutional contact details, campus address, and official media are maintained by authorized
              administrators and published from the department CMS.
            </p>
          </div>
          <div>
            <h4 className="font-heading text-sm font-semibold text-white">Explore</h4>
            <ul className="mt-3 space-y-2 text-sm">
              <li><Link to="/about" className="transition hover:text-white">About Department</Link></li>
              <li><Link to="/academics" className="transition hover:text-white">Academics &amp; Syllabus</Link></li>
              <li><Link to="/faculty" className="transition hover:text-white">Faculty Directory</Link></li>
              <li><Link to="/laboratories" className="transition hover:text-white">Laboratories</Link></li>
              <li><Link to="/research" className="transition hover:text-white">Research &amp; Innovation</Link></li>
            </ul>
          </div>
          <div>
            <h4 className="font-heading text-sm font-semibold text-white">Academic Portals</h4>
            <ul className="mt-3 space-y-2 text-sm">
              <li><Link to="/student/login" className="transition hover:text-white">Student Portal</Link></li>
              <li><Link to="/login" className="transition hover:text-white">Faculty Portal</Link></li>
              <li><Link to="/login" className="transition hover:text-white">HOD Dashboard</Link></li>
              <li><Link to="/login" className="transition hover:text-white">Super Admin Panel</Link></li>
              <li><Link to="/admin/setup" className="text-xs text-slate-500 transition hover:text-white">First-time administrator setup</Link></li>
            </ul>
          </div>
        </div>
        <div className="border-t border-slate-800 py-4">
          <div className="mx-auto flex max-w-campus flex-col items-center justify-between gap-2 px-4 text-xs text-slate-400 sm:flex-row sm:px-6 lg:px-10">
            <span>© {new Date().getFullYear()} VEMU Institute of Technology — Department of AI&amp;ML. All rights reserved.</span>
            <span>Departmental website &amp; academic management platform</span>
          </div>
        </div>
      </footer>

      <AnimatePresence>
        {showToTop && (
          <motion.button
            type="button"
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
            initial={{ opacity: 0, y: 12, scale: 0.9 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.9 }}
            whileHover={{ y: -3 }}
            whileTap={{ scale: 0.94 }}
            aria-label="Back to top"
            className="fixed bottom-6 right-6 z-40 flex h-11 w-11 items-center justify-center rounded-full bg-navy text-white shadow-xl ring-1 ring-white/20 transition-colors hover:bg-royal"
          >
            <ArrowUp className="h-5 w-5" />
          </motion.button>
        )}
      </AnimatePresence>

      {searchOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-navy/70 p-4 pt-20"
          role="dialog"
          aria-modal="true"
          aria-label="Search department website"
          onClick={() => setSearchOpen(false)}
        >
          <div className="w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h3 className="font-heading text-base font-bold text-navy">Search Department Website</h3>
              <button onClick={() => setSearchOpen(false)} aria-label="Close search" className="rounded-lg p-1 text-mutedtext hover:bg-bggray hover:text-darktext">
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={runSearch} className="mt-4 flex gap-2">
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search faculty, labs, syllabus PDFs, or events..."
                autoFocus
                className="flex-1 rounded-lg border border-line px-3 py-2.5 text-sm focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20"
              />
              <button type="submit" className="btn-primary">Search</button>
            </form>
            {results && (
              <div className="mt-4 max-h-72 space-y-4 overflow-y-auto text-sm">
                <div>
                  <div className="text-xs font-bold uppercase tracking-wide text-mutedtext">Faculty ({results.faculty.length})</div>
                  {results.faculty.map((f: any) => (
                    <Link key={f.id} to={`/faculty/${f.id}`} onClick={() => setSearchOpen(false)} className="block py-1.5 text-royal hover:underline">
                      {f.name} — {f.designation}
                    </Link>
                  ))}
                </div>
                <div>
                  <div className="text-xs font-bold uppercase tracking-wide text-mutedtext">Laboratories ({results.laboratories.length})</div>
                  {results.laboratories.map((l: any) => (
                    <Link key={l.slug} to={`/laboratories/${l.slug}`} onClick={() => setSearchOpen(false)} className="block py-1.5 text-royal hover:underline">
                      {l.name}
                    </Link>
                  ))}
                </div>
                <div>
                  <div className="text-xs font-bold uppercase tracking-wide text-mutedtext">Documents ({results.documents.length})</div>
                  {results.documents.map((d: any) => (
                    <Link key={d.id} to="/academics" onClick={() => setSearchOpen(false)} className="block py-1.5 text-royal hover:underline">
                      {d.title} ({d.category})
                    </Link>
                  ))}
                </div>
                {results.faculty.length + results.laboratories.length + results.documents.length === 0 && (
                  <p className="text-sm text-mutedtext">No matching published records found.</p>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
