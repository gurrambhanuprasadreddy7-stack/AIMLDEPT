import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion, type Variants } from "framer-motion";
import {
  ArrowRight,
  Award,
  BookOpen,
  Building2,
  CalendarDays,
  Code2,
  Cpu,
  FlaskConical,
  GraduationCap,
  Globe2,
  Image as ImageIcon,
  MapPin,
  Microscope,
  ShieldCheck,
  Sparkles,
  Users
} from "lucide-react";
import { apiRequest, assetUrl } from "../services/api";
import { FadeInSection, StaggerGrid, StaggerItem } from "../components/MotionWrappers";
import { AnimatedStatCard, type StatTone } from "../components/AnimatedStatCard";
import campusPhotoUrl from "../assets/vemu-campus.jpeg";

const FOCUS_AREAS = [
  "Artificial Intelligence",
  "Machine Learning",
  "Deep Learning",
  "Data Science",
  "Computer Vision",
  "Generative AI"
];

const fadeUp: Variants = {
  hidden: { opacity: 0, y: 18 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.55, ease: [0.22, 1, 0.36, 1] }
  }
};

export const HomePage: React.FC = () => {
  const [overview, setOverview] = useState<any>(null);
  const [gallery, setGallery] = useState<any[]>([]);
  const [galTab, setGalTab] = useState<"IMAGE" | "VIDEO">("IMAGE");
  const [customHeroFailed, setCustomHeroFailed] = useState(false);

  useEffect(() => {
    apiRequest("/public/overview").then(setOverview).catch(() => {});
    apiRequest("/public/gallery").then((d) => setGallery(d.items || [])).catch(() => {});
  }, []);

  const cfg = overview?.settings || {};
  const stats = cfg.statistics || {};
  const about = cfg.about || {};
  const live = overview?.live_counts || {};
  const customHeroUrl = cfg.hero_image_url ? assetUrl(cfg.hero_image_url) : "";
  const heroUrl = (!customHeroFailed && customHeroUrl) || campusPhotoUrl;
  const announcements = overview?.announcements || [];
  const upcomingEvents = overview?.upcoming_events || [];

  const statItems: { label: string; value: number; placeholder: boolean; icon: React.ReactNode; tone: StatTone }[] = [
    {
      label: "Total Students",
      value: Number(stats.total_students?.value || live.students_in_db || 0),
      placeholder: stats.total_students?.is_placeholder !== false,
      icon: <Users className="h-5 w-5" />,
      tone: "blue"
    },
    {
      label: "Faculty Members",
      value: Number(stats.faculty_members?.value || live.faculty_in_db || 0),
      placeholder: stats.faculty_members?.is_placeholder !== false,
      icon: <GraduationCap className="h-5 w-5" />,
      tone: "green"
    },
    {
      label: "Research Publications",
      value: Number(stats.research_publications?.value || live.publications_in_db || 0),
      placeholder: stats.research_publications?.is_placeholder !== false,
      icon: <BookOpen className="h-5 w-5" />,
      tone: "amber"
    },
    {
      label: "Student Projects",
      value: Number(stats.student_projects?.value || live.projects_in_db || 0),
      placeholder: stats.student_projects?.is_placeholder !== false,
      icon: <Code2 className="h-5 w-5" />,
      tone: "violet"
    },
    {
      label: "Specialized AI&ML Labs",
      value: 6,
      placeholder: false,
      icon: <FlaskConical className="h-5 w-5" />,
      tone: "navy"
    },
    {
      label: "Technical Events",
      value: Number(stats.technical_events?.value || live.events_in_db || 0),
      placeholder: stats.technical_events?.is_placeholder !== false,
      icon: <CalendarDays className="h-5 w-5" />,
      tone: "blue"
    }
  ];

  return (
    <div className="w-full overflow-x-hidden bg-bggray">
      {/* ------------------------------------------------------------------ */}
      {/* FULL-WIDTH CAMPUS HERO                                             */}
      {/* ------------------------------------------------------------------ */}
      <section
        className="relative w-full overflow-hidden border-b border-line bg-gradient-to-br from-lightblue via-white to-white"
        aria-labelledby="hero-heading"
      >
        <div className="hero-grid pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="aurora-blob -right-24 -top-24 h-80 w-80 bg-royal/20" aria-hidden="true" />
        <div
          className="aurora-blob -left-24 bottom-0 h-72 w-72 bg-sky-300/25"
          aria-hidden="true"
          style={{ animationDelay: "-7s" }}
        />
        <div
          className="pointer-events-none absolute right-10 top-10 hidden h-24 w-24 rounded-full border border-royal/10 lg:block"
          aria-hidden="true"
        />

        <div className="relative mx-auto grid w-full max-w-campus items-center gap-10 px-4 py-12 sm:px-6 lg:grid-cols-12 lg:gap-12 lg:px-10 lg:py-16">
          <motion.div
            initial="hidden"
            animate="visible"
            variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.08, delayChildren: 0.05 } } }}
            className="lg:col-span-6"
          >
            <motion.div
              variants={fadeUp}
              className="inline-flex items-center gap-2.5 rounded-full border border-royal/15 bg-white/80 px-3.5 py-1.5 shadow-sm backdrop-blur"
            >
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-royal opacity-60" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-royal" />
              </span>
              <span className="text-[10px] font-bold uppercase tracking-[0.24em] text-royal">
                VEMU Institute of Technology
              </span>
            </motion.div>

            <motion.h1
              id="hero-heading"
              variants={fadeUp}
              className="mt-5 font-heading font-extrabold leading-[1.06]"
            >
              <span className="block text-lg font-semibold uppercase tracking-[0.08em] text-royal sm:text-xl lg:text-2xl">
                Welcome to the Department of
              </span>
              <span className="mt-2 block text-4xl uppercase tracking-tight text-navy sm:text-5xl lg:text-[3.4rem]">
                Artificial Intelligence
                <span className="mt-1 block text-royal">&amp; Machine Learning</span>
              </span>
            </motion.h1>

            <motion.p
              variants={fadeUp}
              className="mt-6 max-w-2xl font-heading text-base font-medium italic leading-relaxed text-navy sm:text-lg"
            >
              &ldquo;{cfg.tagline || "Empowering Future Innovators Through Artificial Intelligence and Machine Learning."}&rdquo;
            </motion.p>
            <motion.p variants={fadeUp} className="mt-4 max-w-2xl text-sm leading-7 text-mutedtext sm:text-base">
              {cfg.hero_description ||
                "Discover a world of intelligent technologies, innovative research, practical learning, and limitless opportunities. Our department focuses on developing future-ready professionals through academic excellence, practical experience, and technological innovation."}
            </motion.p>

            <motion.div variants={fadeUp} className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link to="/about" className="btn-primary !px-6 !py-3">
                Explore Department <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/faculty" className="btn-outline !px-6 !py-3">
                Meet Our Faculty
              </Link>
            </motion.div>

            <motion.div variants={fadeUp} className="mt-8 flex items-center gap-2 text-xs font-medium text-mutedtext">
              <MapPin className="h-3.5 w-3.5 shrink-0 text-royal" />
              VEMU Campus, P.Kothakota, Andhra Pradesh
            </motion.div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 28, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.7, delay: 0.18, ease: [0.22, 1, 0.36, 1] }}
            className="lg:col-span-6"
          >
            <div className="relative">
              <div
                className="absolute -inset-2 rounded-[2rem] bg-gradient-to-tr from-royal/20 via-transparent to-navy/10 blur-[1px]"
                aria-hidden="true"
              />
              <motion.div
                whileHover={{ y: -4 }}
                transition={{ type: "spring", stiffness: 260, damping: 22 }}
                className="group relative overflow-hidden rounded-2xl border border-white bg-white shadow-university"
              >
                <img
                  src={heroUrl}
                  alt="VEMU Institute of Technology campus, P.Kothakota"
                  className="h-60 w-full object-cover transition-transform duration-700 group-hover:scale-[1.04] sm:h-72 lg:h-[340px]"
                  loading="eager"
                  onError={() => {
                    if (cfg.hero_image_url && !customHeroFailed) setCustomHeroFailed(true);
                  }}
                />
                <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-navy/75 via-navy/10 to-transparent" aria-hidden="true" />
                <div className="absolute left-4 top-4 rounded-full bg-white/95 px-3 py-1.5 text-[10px] font-bold uppercase tracking-[0.16em] text-royal shadow-sm backdrop-blur">
                  Learn • Innovate • Excel
                </div>
                <div className="absolute inset-x-0 bottom-0 flex flex-wrap items-center justify-between gap-2 p-4 text-white">
                  <div>
                    <div className="text-[10px] font-bold uppercase tracking-[0.22em] text-blue-200">VEMU Campus</div>
                    <div className="text-sm font-semibold">P.Kothakota, Andhra Pradesh</div>
                  </div>
                  <span className="rounded-full bg-white/15 px-3 py-1 text-[10px] font-bold uppercase tracking-[0.14em] backdrop-blur">
                    Estd. 2008
                  </span>
                </div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, x: -12 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 0.6, duration: 0.5 }}
                className="absolute -left-3 top-1/2 hidden -translate-y-1/2 items-center gap-2 rounded-xl border border-line bg-white/95 px-3 py-2 shadow-lg backdrop-blur sm:flex"
              >
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-lightblue text-royal">
                  <Sparkles className="h-4 w-4" />
                </span>
                <span>
                  <span className="block text-[9px] font-bold uppercase tracking-wide text-mutedtext">Specialized</span>
                  <span className="block text-xs font-bold text-navy">AI &amp; ML Labs</span>
                </span>
              </motion.div>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <Link
                to="/student/login"
                className="group flex items-center justify-between gap-3 rounded-xl border border-line bg-white px-4 py-3 shadow-sm transition-all duration-300 hover:-translate-y-1 hover:border-royal/40 hover:shadow-university"
              >
                <span className="flex min-w-0 items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-lightblue text-royal transition-transform duration-300 group-hover:rotate-6 group-hover:scale-110">
                    <GraduationCap className="h-4 w-4" />
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-xs font-bold text-navy">Student Portal</span>
                    <span className="block truncate text-[10px] text-mutedtext">Attendance, exams &amp; results</span>
                  </span>
                </span>
                <ArrowRight className="h-4 w-4 shrink-0 text-royal transition group-hover:translate-x-1" />
              </Link>
              <Link
                to="/login"
                className="group flex items-center justify-between gap-3 rounded-xl border border-line bg-white px-4 py-3 shadow-sm transition-all duration-300 hover:-translate-y-1 hover:border-royal/40 hover:shadow-university"
              >
                <span className="flex min-w-0 items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-lightblue text-royal transition-transform duration-300 group-hover:rotate-6 group-hover:scale-110">
                    <ShieldCheck className="h-4 w-4" />
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-xs font-bold text-navy">Faculty, HOD &amp; Admin</span>
                    <span className="block truncate text-[10px] text-mutedtext">Academic management</span>
                  </span>
                </span>
                <ArrowRight className="h-4 w-4 shrink-0 text-royal transition group-hover:translate-x-1" />
              </Link>
            </div>
          </motion.div>
        </div>
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* WELCOME / DEPARTMENT INTRODUCTION                                  */}
      {/* ------------------------------------------------------------------ */}
      <section className="border-b border-line bg-white">
        <div className="mx-auto grid max-w-campus gap-10 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:px-10 lg:py-20">
          <FadeInSection className="lg:col-span-7">
            <span className="section-eyebrow">Welcome to the Department</span>
            <h2 className="section-title">A community built around intelligent technology and thoughtful engineering.</h2>
            <div className="mt-5 space-y-4 text-sm leading-7 text-mutedtext sm:text-[15px]">
              <p>
                {about.introduction && !about.introduction.startsWith("[Editable Placeholder]")
                  ? about.introduction
                  : "The Department of Artificial Intelligence and Machine Learning at VEMU Institute of Technology is dedicated to building strong foundations in intelligent systems, data-driven thinking, and responsible engineering. This editable introduction can be replaced by the department with its official approved content."}
              </p>
              <p>
                Learning combines classroom rigor, laboratory practice, research exposure, and placement readiness.
                Students work with modern AI&ML toolchains while developing the communication, teamwork, and ethical
                judgment expected of professional engineers.
              </p>
            </div>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link to="/about" className="btn-navy !text-xs">
                Vision, Mission &amp; Objectives <ArrowRight className="h-3.5 w-3.5" />
              </Link>
              <Link to="/academics" className="btn-outline !text-xs">
                Academic Curriculum
              </Link>
            </div>
          </FadeInSection>

          <FadeInSection delay={0.1} className="lg:col-span-5">
            <div className="rounded-2xl border border-line bg-bggray p-6 sm:p-7">
              <div className="flex items-center gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-lightblue text-royal transition-transform duration-300 group-hover:rotate-3 group-hover:scale-110">
                  <Building2 className="h-5 w-5" />
                </span>
                <div>
                  <h3 className="font-heading text-base font-bold text-navy">Department at a Glance</h3>
                  <p className="text-xs text-mutedtext">Programs, laboratories, and academic support</p>
                </div>
              </div>
              <dl className="mt-6 space-y-4 text-sm">
                <div className="flex items-start justify-between gap-4 border-b border-line pb-3">
                  <dt className="text-mutedtext">Program</dt>
                  <dd className="text-right font-semibold text-navy">B.Tech AI&amp;ML</dd>
                </div>
                <div className="flex items-start justify-between gap-4 border-b border-line pb-3">
                  <dt className="text-mutedtext">Specialized laboratories</dt>
                  <dd className="text-right font-semibold text-navy">6</dd>
                </div>
                <div className="flex items-start justify-between gap-4 border-b border-line pb-3">
                  <dt className="text-mutedtext">Academic resources</dt>
                  <dd className="text-right font-semibold text-navy">Syllabus, notes &amp; papers</dd>
                </div>
                <div className="flex items-start justify-between gap-4">
                  <dt className="text-mutedtext">Placement preparation</dt>
                  <dd className="text-right font-semibold text-navy">MCQ + coding assessments</dd>
                </div>
              </dl>
              <Link
                to="/placements"
                className="mt-6 inline-flex items-center gap-2 text-xs font-semibold text-royal hover:underline"
              >
                Placement &amp; career development <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </FadeInSection>
        </div>
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* DEPARTMENT STATISTICS                                              */}
      {/* ------------------------------------------------------------------ */}
      <section className="bg-bggray">
        <div className="mx-auto max-w-campus px-4 py-14 sm:px-6 lg:px-10 lg:py-16">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <span className="section-eyebrow">Department Statistics</span>
              <h2 className="section-title">Growing through research, teaching, and student achievement.</h2>
            </div>
            <p className="max-w-md text-xs leading-5 text-mutedtext">
              Figures are sourced from published department content and live academic records. Values marked
              &ldquo;Admin Editable&rdquo; are placeholders until verified institutional data is published.
            </p>
          </div>
          <StaggerGrid className="mt-8 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-6">
            {statItems.map((stat) => (
              <StaggerItem key={stat.label}>
                <AnimatedStatCard
                  label={stat.label}
                  value={stat.value}
                  isPlaceholder={stat.placeholder}
                  icon={stat.icon}
                  tone={stat.tone}
                />
              </StaggerItem>
            ))}
          </StaggerGrid>
        </div>
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* ACADEMIC / RESEARCH HIGHLIGHTS                                     */}
      {/* ------------------------------------------------------------------ */}
      <section className="border-y border-line bg-white">
        <div className="mx-auto max-w-campus px-4 py-14 sm:px-6 lg:px-10 lg:py-20">
          <div className="max-w-2xl">
            <span className="section-eyebrow">Academic &amp; Research Ecosystem</span>
            <h2 className="section-title">Learning that connects foundations, laboratories, and career readiness.</h2>
          </div>
          <div className="mt-9 grid gap-5 md:grid-cols-3">
            <FadeInSection className="group rounded-2xl border border-line bg-white p-6 transition-all duration-300 hover:-translate-y-1 hover:border-[#BFD9FF] hover:shadow-university">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-lightblue text-royal transition-transform duration-300 group-hover:rotate-3 group-hover:scale-110">
                <BookOpen className="h-5 w-5" />
              </span>
              <h3 className="mt-5 font-heading text-lg font-bold text-navy">B.Tech AI&amp;ML Curriculum</h3>
              <p className="mt-2 text-sm leading-6 text-mutedtext">
                A structured program spanning programming, data structures, machine learning, deep learning,
                computer vision, NLP, and responsible AI.
              </p>
              <Link to="/academics" className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-royal hover:underline">
                Curriculum &amp; downloads <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </FadeInSection>

            <FadeInSection delay={0.08} className="group rounded-2xl border border-line bg-white p-6 transition-all duration-300 hover:-translate-y-1 hover:border-[#BFD9FF] hover:shadow-university">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-lightblue text-royal transition-transform duration-300 group-hover:rotate-3 group-hover:scale-110">
                <FlaskConical className="h-5 w-5" />
              </span>
              <h3 className="mt-5 font-heading text-lg font-bold text-navy">Specialized Laboratories</h3>
              <p className="mt-2 text-sm leading-6 text-mutedtext">
                Dedicated spaces for artificial intelligence, machine learning, deep learning, computer vision,
                programming, and data science practice.
              </p>
              <Link to="/laboratories" className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-royal hover:underline">
                Explore laboratories <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </FadeInSection>

            <FadeInSection delay={0.16} className="group rounded-2xl border border-line bg-white p-6 transition-all duration-300 hover:-translate-y-1 hover:border-[#BFD9FF] hover:shadow-university">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-lightblue text-royal transition-transform duration-300 group-hover:rotate-3 group-hover:scale-110">
                <Microscope className="h-5 w-5" />
              </span>
              <h3 className="mt-5 font-heading text-lg font-bold text-navy">Research &amp; Innovation</h3>
              <p className="mt-2 text-sm leading-6 text-mutedtext">
                Faculty and student work across applied AI, data science, generative AI, robotics, and intelligent
                automation, with publications and project showcases.
              </p>
              <Link to="/research" className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-royal hover:underline">
                Research portal <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </FadeInSection>
          </div>

          <div className="mt-8 flex flex-wrap items-center gap-2">
            <span className="mr-1 text-xs font-semibold text-mutedtext">Focus areas:</span>
            {FOCUS_AREAS.map((area) => (
              <Link
                key={area}
                to="/research"
                className="rounded-full border border-line bg-bggray px-3 py-1.5 text-xs font-medium text-darktext transition hover:border-royal hover:text-royal"
              >
                {area}
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* NOTICES & EVENTS                                                   */}
      {/* ------------------------------------------------------------------ */}
      <section className="bg-bggray">
        <div className="mx-auto grid max-w-campus gap-6 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:px-10 lg:py-20">
          <FadeInSection className="lg:col-span-5">
            <div className="h-full rounded-2xl border border-line bg-white p-6">
              <div className="flex items-center justify-between border-b border-line pb-4">
                <div className="flex items-center gap-2 font-heading text-base font-bold text-navy">
                  <Sparkles className="h-4 w-4 text-royal" /> Notice Board
                </div>
                <Link to="/events" className="text-xs font-semibold text-royal hover:underline">
                  View all
                </Link>
              </div>
              <div className="mt-4 space-y-4">
                {announcements.length === 0 ? (
                  <p className="text-sm leading-6 text-mutedtext">
                    Department notices published by the HOD or Super Admin will appear here.
                  </p>
                ) : (
                  announcements.map((a: any) => (
                    <article key={a.id} className="border-l-2 border-[#BFD9FF] pl-4">
                      <h3 className="text-sm font-semibold leading-5 text-navy">{a.title}</h3>
                      <p className="mt-1 line-clamp-3 text-xs leading-5 text-mutedtext">{a.body}</p>
                    </article>
                  ))
                )}
              </div>
            </div>
          </FadeInSection>

          <FadeInSection delay={0.1} className="lg:col-span-7">
            <div className="h-full rounded-2xl border border-line bg-white p-6">
              <div className="flex items-center justify-between border-b border-line pb-4">
                <div className="flex items-center gap-2 font-heading text-base font-bold text-navy">
                  <CalendarDays className="h-4 w-4 text-royal" /> Upcoming Department Events
                </div>
                <Link to="/events" className="text-xs font-semibold text-royal hover:underline">
                  Full calendar
                </Link>
              </div>
              <div className="mt-4 divide-y divide-line">
                {upcomingEvents.length === 0 ? (
                  <p className="py-2 text-sm leading-6 text-mutedtext">
                    Workshops, hackathons, guest lectures, and technical events published by the department will be
                    listed here.
                  </p>
                ) : (
                  upcomingEvents.map((ev: any) => (
                    <Link key={ev.id} to="/events" className="flex items-start gap-4 py-4 transition hover:bg-bggray/60">
                      <div className="w-14 shrink-0 rounded-lg border border-line bg-bggray px-2 py-2 text-center">
                        <div className="text-[10px] font-bold uppercase text-royal">
                          {new Date(ev.event_date).toLocaleString("en-IN", { month: "short" })}
                        </div>
                        <div className="font-heading text-lg font-bold text-navy">
                          {new Date(ev.event_date).getDate()}
                        </div>
                      </div>
                      <div className="min-w-0">
                        <div className="text-[11px] font-semibold uppercase tracking-wide text-royal">{ev.category}</div>
                        <h3 className="mt-0.5 font-heading text-sm font-bold text-navy">{ev.title}</h3>
                        <p className="mt-0.5 text-xs text-mutedtext">
                          {ev.event_time || "Time to be announced"} {ev.venue ? `• ${ev.venue}` : ""}
                        </p>
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </div>
          </FadeInSection>
        </div>
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* GALLERY STRIP                                                      */}
      {/* ------------------------------------------------------------------ */}
      <section className="border-t border-line bg-white">
        <div className="mx-auto max-w-campus px-4 py-14 sm:px-6 lg:px-10 lg:py-16">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <span className="section-eyebrow">Campus Life</span>
              <h2 className="section-title">Department gallery</h2>
            </div>
            <div className="flex items-center gap-3">
              <div className="inline-flex rounded-xl border border-line bg-white p-1">
                <button
                  onClick={() => setGalTab("IMAGE")}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    galTab === "IMAGE" ? "bg-royal text-white" : "text-darktext hover:bg-bggray"
                  }`}
                >
                  Photos
                </button>
                <button
                  onClick={() => setGalTab("VIDEO")}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    galTab === "VIDEO" ? "bg-royal text-white" : "text-darktext hover:bg-bggray"
                  }`}
                >
                  Videos
                </button>
              </div>
              <Link to="/gallery" className="text-xs font-semibold text-royal hover:underline">
                Full gallery →
              </Link>
            </div>
          </div>

          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {gallery.filter((g) => g.media_type === galTab).slice(0, 4).length === 0 ? (
              galTab === "IMAGE" ? (
                <Link
                  to="/gallery"
                  className="group relative block overflow-hidden rounded-2xl border border-line sm:col-span-2 lg:col-span-4"
                >
                  <img
                    src={campusPhotoUrl}
                    alt="VEMU Institute of Technology campus, P.Kothakota"
                    loading="lazy"
                    className="h-64 w-full object-cover transition duration-500 group-hover:scale-[1.02] sm:h-72"
                  />
                  <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-navy/95 via-navy/70 to-navy/15" aria-hidden="true" />
                  <div className="absolute inset-0 flex flex-col justify-center p-6 text-white sm:p-10">
                    <div className="text-[10px] font-bold uppercase tracking-[0.22em] text-blue-200">VEMU Campus</div>
                    <div className="mt-1 font-heading text-xl font-bold sm:text-2xl">Life at the Department of AI&amp;ML</div>
                    <p className="mt-2 max-w-md text-xs leading-5 text-blue-100 sm:text-sm">
                      Campus photographs, laboratory images, workshop videos, and event highlights published by the
                      department are collected in the gallery.
                    </p>
                    <span className="mt-4 inline-flex w-fit items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-bold text-royal">
                      Visit Gallery <ArrowRight className="h-3.5 w-3.5" />
                    </span>
                  </div>
                </Link>
              ) : (
                <div className="rounded-2xl border border-dashed border-line bg-bggray px-6 py-10 text-center sm:col-span-2 lg:col-span-4">
                  <ImageIcon className="mx-auto h-8 w-8 text-royal/60" />
                  <p className="mt-3 text-sm font-semibold text-navy">Official media will appear here.</p>
                  <p className="mt-1 text-xs leading-5 text-mutedtext">
                    Campus photographs, laboratory images, workshop videos, and event highlights can be published by
                    authorized administrators.
                  </p>
                </div>
              )
            ) : (
              gallery
                .filter((g) => g.media_type === galTab)
                .slice(0, 4)
                .map((item, idx) => (
                  <Link
                    key={item.id}
                    to="/gallery"
                    className={`group overflow-hidden rounded-2xl border border-line bg-white transition hover:shadow-university ${
                      idx === 0 ? "sm:col-span-2" : ""
                    }`}
                  >
                    {item.media_type === "VIDEO" ? (
                      <video
                        src={assetUrl(item.media_url)}
                        preload="metadata"
                        className="h-52 w-full bg-black object-cover transition duration-300 group-hover:scale-[1.02]"
                      />
                    ) : (
                      <img
                        src={assetUrl(item.media_url)}
                        alt={item.title}
                        loading="lazy"
                        className="h-52 w-full object-cover transition duration-300 group-hover:scale-[1.02]"
                      />
                    )}
                    <div className="p-4">
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-royal">{item.category}</div>
                      <div className="mt-1 font-heading text-sm font-bold text-navy">{item.title}</div>
                    </div>
                  </Link>
                ))
            )}
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* CALL TO ACTION                                                    */}
      {/* ------------------------------------------------------------------ */}
      <section className="border-t border-line bg-white">
        <div className="mx-auto grid max-w-campus items-center gap-10 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:px-10 lg:py-16">
          <div className="lg:col-span-6">
            <span className="section-eyebrow">Building a Smarter Tomorrow</span>
            <h2 className="section-title">Together with VEMU AI&amp;ML</h2>
            <p className="mt-4 max-w-xl text-sm leading-7 text-mutedtext sm:text-[15px]">
              Explore the department, connect with faculty, or sign in to the academic portal to access attendance,
              resources, and placement assessments.
            </p>

            <div className="mt-7 grid gap-4 sm:grid-cols-3">
              {[
                { icon: <Cpu className="h-5 w-5" />, title: "Cutting-Edge Learning" },
                { icon: <FlaskConical className="h-5 w-5" />, title: "Research & Innovation" },
                { icon: <Globe2 className="h-5 w-5" />, title: "Global Career Opportunities" }
              ].map((item) => (
                <div key={item.title} className="rounded-xl border border-line bg-bggray/60 p-4">
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-lightblue text-royal">
                    {item.icon}
                  </span>
                  <div className="mt-3 text-xs font-bold leading-5 text-navy">{item.title}</div>
                </div>
              ))}
            </div>

            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/contact" className="btn-primary !text-xs">
                Contact Department <ArrowRight className="h-3.5 w-3.5" />
              </Link>
              <Link to="/student/login" className="btn-outline !text-xs">
                Student Portal
              </Link>
            </div>
          </div>

          <div className="relative lg:col-span-6">
            <div className="relative overflow-hidden rounded-2xl border border-line bg-bggray shadow-university">
              <img
                src={campusPhotoUrl}
                alt="VEMU Institute of Technology campus building"
                loading="lazy"
                className="h-64 w-full object-cover sm:h-80 lg:h-[360px]"
              />
              <div
                className="pointer-events-none absolute inset-0 bg-gradient-to-t from-navy/85 via-navy/15 to-transparent"
                aria-hidden="true"
              />
              <div className="absolute inset-x-0 bottom-0 p-5 text-white">
                <div className="text-[10px] font-bold uppercase tracking-[0.2em] text-blue-200">
                  VEMU Institute of Technology
                </div>
                <div className="mt-0.5 font-heading text-lg font-bold">Department of AI&amp;ML</div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
};
