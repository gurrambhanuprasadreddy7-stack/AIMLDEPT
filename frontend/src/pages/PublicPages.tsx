import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { API_BASE, apiRequest, assetUrl } from "../services/api";
import { usePageMeta } from "../hooks/usePageMeta";
import { FadeInSection, StaggerGrid, StaggerItem } from "../components/MotionWrappers";
import campusPhotoUrl from "../assets/vemu-campus.jpeg";
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  FlaskConical,
  Mail,
  MapPin,
  Phone,
  X
} from "lucide-react";

const PageHeader: React.FC<{ eyebrow: string; title: string; subtitle?: string }> = ({ eyebrow, title, subtitle }) => (
  <div className="relative overflow-hidden bg-navy py-14 text-white">
    <motion.img
      src={campusPhotoUrl}
      alt=""
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-25"
      initial={{ scale: 1.08 }}
      animate={{ scale: 1 }}
      transition={{ duration: 1.4, ease: [0.22, 1, 0.36, 1] }}
    />
    <div className="absolute inset-0 bg-gradient-to-r from-navy via-navy/95 to-navy/55" aria-hidden="true" />
    <div className="aurora-blob -right-16 top-0 h-56 w-56 bg-royal/40" aria-hidden="true" />
    <div
      className="aurora-blob -left-10 bottom-0 h-40 w-40 bg-sky-400/30"
      aria-hidden="true"
      style={{ animationDelay: "-8s" }}
    />
    <div className="hero-grid pointer-events-none absolute inset-0 opacity-40" aria-hidden="true" />
    <div className="relative mx-auto max-w-7xl px-4">
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
        className="text-xs font-bold uppercase tracking-widest text-blue-300"
      >
        {eyebrow}
      </motion.div>
      <motion.h1
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.07, ease: [0.22, 1, 0.36, 1] }}
        className="mt-2 font-heading text-3xl font-bold sm:text-4xl"
      >
        {title}
      </motion.h1>
      {subtitle && (
        <motion.p
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.15, ease: [0.22, 1, 0.36, 1] }}
          className="mt-3 max-w-2xl text-sm text-slate-300"
        >
          {subtitle}
        </motion.p>
      )}
      <motion.div
        initial={{ scaleX: 0 }}
        animate={{ scaleX: 1 }}
        transition={{ duration: 0.7, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
        className="mt-5 h-1 w-16 origin-left rounded-full bg-gradient-to-r from-royal via-sky-400 to-cyan-300"
        aria-hidden="true"
      />
    </div>
  </div>
);

export const AboutPage: React.FC = () => {
  const [about, setAbout] = useState<any>(null);
  useEffect(() => {
    apiRequest("/public/overview").then((d) => setAbout(d.settings?.about || {})).catch(() => {});
  }, []);
  return (
    <div>
      <PageHeader eyebrow="About Department" title="Department of Artificial Intelligence & Machine Learning" subtitle="Vision, Mission, Objectives, Core Values, and Academic Environment." />
      <div className="mx-auto max-w-7xl px-4 py-12 space-y-8">
        <FadeInSection>
          <div className="card-university grid gap-6 md:grid-cols-3">
            <div className="md:col-span-2">
              <h2 className="font-heading text-xl font-bold text-navy">Department Introduction &amp; History</h2>
              <p className="mt-3 text-sm leading-relaxed text-mutedtext">{about?.introduction}</p>
              <p className="mt-3 text-sm leading-relaxed text-mutedtext">{about?.history}</p>
            </div>
            <div className="relative min-h-52 overflow-hidden rounded-xl border border-line bg-bggray">
              <img
                src={campusPhotoUrl}
                alt="VEMU Institute of Technology campus, P.Kothakota"
                loading="lazy"
                className="absolute inset-0 h-full w-full object-cover transition-transform duration-700 hover:scale-105"
              />
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-navy/95 via-navy/60 to-transparent p-4 text-white">
                <div className="text-[10px] font-bold uppercase tracking-[0.2em] text-blue-200">VEMU Campus</div>
                <div className="mt-0.5 text-sm font-semibold">P.Kothakota, Andhra Pradesh</div>
              </div>
            </div>
          </div>
        </FadeInSection>
        <StaggerGrid className="grid gap-6 md:grid-cols-2">
          <StaggerItem>
            <div className="card-university h-full border-l-4 border-l-royal">
              <h3 className="font-heading text-lg font-bold text-navy">Vision</h3>
              <p className="mt-2 text-sm text-mutedtext">{about?.vision}</p>
            </div>
          </StaggerItem>
          <StaggerItem>
            <div className="card-university h-full border-l-4 border-l-navy">
              <h3 className="font-heading text-lg font-bold text-navy">Mission</h3>
              <ul className="mt-2 list-disc pl-5 space-y-1.5 text-sm text-mutedtext">
                {(about?.mission || []).map((m: string, i: number) => <li key={i}>{m}</li>)}
              </ul>
            </div>
          </StaggerItem>
        </StaggerGrid>
        <StaggerGrid className="grid gap-6 md:grid-cols-3">
          <StaggerItem>
            <div className="card-university h-full">
              <h3 className="font-heading text-base font-bold text-navy">Academic Strengths</h3>
              <p className="mt-2 text-sm text-mutedtext">{about?.academic_strengths}</p>
            </div>
          </StaggerItem>
          <StaggerItem>
            <div className="card-university h-full">
              <h3 className="font-heading text-base font-bold text-navy">Industry Relevance</h3>
              <p className="mt-2 text-sm text-mutedtext">{about?.industry_relevance}</p>
            </div>
          </StaggerItem>
          <StaggerItem>
            <div className="card-university h-full">
              <h3 className="font-heading text-base font-bold text-navy">Learning Environment</h3>
              <p className="mt-2 text-sm text-mutedtext">{about?.learning_environment}</p>
            </div>
          </StaggerItem>
        </StaggerGrid>
      </div>
    </div>
  );
};

export const AcademicsPage: React.FC = () => {
  const [data, setData] = useState<any>({ program: {}, documents: [] });
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");

  const loadDocs = () => {
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (search) params.set("q", search);
    apiRequest(`/public/academics?${params.toString()}`).then(setData).catch(() => {});
  };
  useEffect(() => { loadDocs(); }, [category]);

  return (
    <div>
      <PageHeader eyebrow="Academics & Curriculum" title={data.program?.program_name || "B.Tech AI&ML Program"} subtitle="Program Outcomes, Curriculum, Syllabus, Academic Calendar, Timetables, Lab Manuals & Study Materials." />
      <div className="mx-auto max-w-7xl px-4 py-12 space-y-10">
        <FadeInSection>
          <div className="card-university">
            <h2 className="font-heading text-xl font-bold text-navy">Program Overview &amp; Outcomes</h2>
            <p className="mt-2 text-sm text-mutedtext">{data.program?.overview}</p>
            <div className="mt-6 grid gap-6 md:grid-cols-3">
              <div>
                <h4 className="font-heading text-sm font-bold text-navy">Program Educational Objectives (PEOs)</h4>
                <ul className="mt-2 list-disc pl-5 text-xs space-y-1 text-mutedtext">
                  {(data.program?.peos || []).map((x: string, i: number) => <li key={i}>{x}</li>)}
                </ul>
              </div>
              <div>
                <h4 className="font-heading text-sm font-bold text-navy">Program Outcomes (POs)</h4>
                <ul className="mt-2 list-disc pl-5 text-xs space-y-1 text-mutedtext">
                  {(data.program?.pos || []).map((x: string, i: number) => <li key={i}>{x}</li>)}
                </ul>
              </div>
              <div>
                <h4 className="font-heading text-sm font-bold text-navy">Program Specific Outcomes (PSOs)</h4>
                <ul className="mt-2 list-disc pl-5 text-xs space-y-1 text-mutedtext">
                  {(data.program?.psos || []).map((x: string, i: number) => <li key={i}>{x}</li>)}
                </ul>
              </div>
            </div>
          </div>
        </FadeInSection>

        <FadeInSection delay={0.08}>
          <div className="card-university">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <h2 className="font-heading text-xl font-bold text-navy">Academic Documents &amp; Downloads (PDF)</h2>
              <div className="flex flex-wrap gap-2">
                <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20">
                  <option value="">All Categories</option>
                  {["Syllabus", "Curriculum", "Academic Regulations", "Academic Calendar", "Timetable", "Course Material", "Lab Manual", "Question Paper", "Study Material"].map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
                <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search subject or title..." className="rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
                <button onClick={loadDocs} className="btn-primary !py-2">Filter</button>
              </div>
            </div>
            <div className="mt-6 divide-y divide-slate-100">
              {data.documents.length === 0 ? (
                <p className="py-6 text-sm text-mutedtext">No academic PDFs published in this category yet. Faculty and admins can upload documents from the portal.</p>
              ) : (
                data.documents.map((doc: any, index: number) => (
                  <motion.div
                    key={doc.id}
                    initial={{ opacity: 0, x: -12 }}
                    whileInView={{ opacity: 1, x: 0 }}
                    viewport={{ once: true, amount: 0.4 }}
                    transition={{ duration: 0.35, delay: Math.min(index * 0.04, 0.24) }}
                    className="flex flex-wrap items-center justify-between gap-4 py-4 transition-colors hover:bg-lightblue/40"
                  >
                    <div className="flex items-start gap-3">
                      <FileText className="mt-0.5 h-5 w-5 text-royal" />
                      <div>
                        <div className="font-semibold text-darktext">{doc.title}</div>
                        <div className="text-xs text-mutedtext">{doc.category} {doc.subject_code ? `• ${doc.subject_code}` : ""} {doc.semester_number ? `• Sem ${doc.semester_number}` : ""}</div>
                      </div>
                    </div>
                    <a href={`${API_BASE}/public/documents/${doc.id}/download`} className="btn-outline !py-1.5 !px-3 !text-xs">
                      <Download className="h-4 w-4" /> Download PDF
                    </a>
                  </motion.div>
                ))
              )}
            </div>
          </div>
        </FadeInSection>
      </div>
    </div>
  );
};

export const FacultyPage: React.FC = () => {
  const [faculty, setFaculty] = useState<any[]>([]);
  useEffect(() => {
    apiRequest("/public/faculty").then((d) => setFaculty(d.faculty || [])).catch(() => {});
  }, []);
  return (
    <div>
      <PageHeader eyebrow="Faculty Directory" title="Meet Our AI&ML Faculty" subtitle="Dedicated educators and researchers guiding students at VEMU Institute of Technology." />
      <StaggerGrid className="mx-auto max-w-7xl px-4 py-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {faculty.length === 0 ? (
          <StaggerItem className="sm:col-span-2 lg:col-span-3">
            <div className="card-university text-sm text-mutedtext">
              Verified faculty profiles added by the Super Admin will be listed here.
            </div>
          </StaggerItem>
        ) : (
          faculty.map((f) => (
            <StaggerItem key={f.id}>
              <Link to={`/faculty/${f.id}`} className="card-university group block h-full">
                <div className="flex items-center gap-4">
                  <div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-full bg-lightblue font-heading text-xl font-bold text-navy ring-2 ring-transparent transition-all duration-300 group-hover:ring-royal/30">
                    {f.photo_url ? <img src={assetUrl(f.photo_url)} alt={f.name} className="h-16 w-16 rounded-full object-cover transition duration-500 group-hover:scale-105" /> : f.name.slice(0, 2).toUpperCase()}
                  </div>
                  <div>
                    <h3 className="font-heading text-base font-bold text-navy group-hover:text-royal">{f.name}</h3>
                    <div className="text-xs font-semibold text-royal">{f.designation}</div>
                    <div className="text-xs text-mutedtext">{f.qualifications}</div>
                  </div>
                </div>
                <p className="mt-4 text-xs text-mutedtext">Specialization: {f.specialization || "AI & Machine Learning"}</p>
                {f.is_placeholder === 1 && <span className="mt-3 inline-block rounded bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">Editable Admin Placeholder</span>}
              </Link>
            </StaggerItem>
          ))
        )}
      </StaggerGrid>
    </div>
  );
};

export const FacultyProfilePage: React.FC = () => {
  const { id } = useParams();
  const [profile, setProfile] = useState<any>(null);
  useEffect(() => {
    if (id) apiRequest(`/public/faculty/${id}`).then(setProfile).catch(() => {});
  }, [id]);
  usePageMeta({
    title: profile ? `${profile.name} — Faculty, VEMU AI&ML` : "Faculty Profile — VEMU AI&ML",
    description: profile
      ? `${profile.name}, ${profile.designation} in the Department of AI&ML at VEMU Institute of Technology.`
      : "Faculty profile at the Department of AI&ML, VEMU Institute of Technology."
  });
  if (!profile) return <div className="mx-auto max-w-4xl px-4 py-16 text-sm text-mutedtext">Loading faculty profile...</div>;
  return (
    <div>
      <PageHeader eyebrow="Faculty Profile" title={profile.name} subtitle={`${profile.designation} • ${profile.qualifications}`} />
      <StaggerGrid className="mx-auto max-w-5xl px-4 py-12 grid gap-6 md:grid-cols-3">
        <StaggerItem>
          <div className="card-university space-y-2 text-sm">
            <div><span className="font-semibold text-navy">Email:</span> {profile.email}</div>
            <div><span className="font-semibold text-navy">Specialization:</span> {profile.specialization}</div>
            <div><span className="font-semibold text-navy">Experience:</span> {profile.experience_years} years</div>
            <div><span className="font-semibold text-navy">Research Interests:</span> {profile.research_interests || "—"}</div>
          </div>
        </StaggerItem>
        <StaggerItem className="md:col-span-2">
          <div className="card-university space-y-5">
            <div>
              <h3 className="font-heading text-base font-bold text-navy">Publications</h3>
              <ul className="mt-2 list-disc pl-5 text-sm text-mutedtext">
                {(profile.publications || []).length === 0 ? <li>No publications listed yet.</li> : profile.publications.map((p: string, i: number) => <li key={i}>{p}</li>)}
              </ul>
            </div>
            <div>
              <h3 className="font-heading text-base font-bold text-navy">Certifications &amp; Achievements</h3>
              <ul className="mt-2 list-disc pl-5 text-sm text-mutedtext">
                {[...(profile.certifications || []), ...(profile.achievements || [])].length === 0
                  ? <li>No entries listed yet.</li>
                  : [...(profile.certifications || []), ...(profile.achievements || [])].map((x: string, i: number) => <li key={i}>{x}</li>)}
              </ul>
            </div>
          </div>
        </StaggerItem>
      </StaggerGrid>
    </div>
  );
};

export const LaboratoriesPage: React.FC = () => {
  const [labs, setLabs] = useState<any[]>([]);
  useEffect(() => { apiRequest("/public/laboratories").then((d) => setLabs(d.laboratories || [])).catch(() => {}); }, []);
  return (
    <div>
      <PageHeader eyebrow="Infrastructure" title="Department Laboratories" subtitle="Specialized computing laboratories supporting practical AI, ML, Deep Learning, Computer Vision, and Data Science." />
      <div className="mx-auto max-w-7xl px-4 py-12">
        <FadeInSection>
          <div className="mb-6 rounded-2xl border border-line bg-lightblue/60 px-5 py-4 text-sm leading-6 text-darktext">
            Laboratory details are maintained by the department. Facilities, software licences, and equipment are
            published only after verification by authorized administrators.
          </div>
        </FadeInSection>
        <StaggerGrid className="grid gap-6 md:grid-cols-2">
          {labs.map((lab) => (
            <StaggerItem key={lab.id}>
              <Link
                to={`/laboratories/${lab.slug}`}
                className="card-university group flex h-full flex-col overflow-hidden !p-0"
              >
                <div className="h-44 w-full overflow-hidden bg-bggray">
                  {lab.photo_url ? (
                    <img
                      src={assetUrl(lab.photo_url)}
                      alt={lab.name}
                      loading="lazy"
                      className="h-full w-full object-cover transition duration-500 group-hover:scale-[1.06]"
                    />
                  ) : (
                    <div className="flex h-full flex-col items-center justify-center px-6 text-center">
                      <FlaskConical className="h-8 w-8 text-royal/60 transition-transform duration-500 group-hover:rotate-6 group-hover:scale-110" />
                      <div className="mt-2 text-xs font-semibold text-navy">Official laboratory photograph</div>
                      <div className="text-[11px] text-mutedtext">To be uploaded by an authorized administrator</div>
                    </div>
                  )}
                </div>
                <div className="flex flex-1 flex-col p-6">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-royal">
                    <FlaskConical className="h-4 w-4" /> Laboratory
                  </div>
                  <h3 className="mt-2 font-heading text-lg font-bold text-navy group-hover:text-royal">{lab.name}</h3>
                  <p className="mt-2 line-clamp-3 text-sm leading-6 text-mutedtext">{lab.introduction}</p>
                  <div className="mt-4 flex flex-wrap gap-1.5">
                    {(lab.software || []).slice(0, 3).map((s: string) => (
                      <span key={s} className="rounded-full bg-lightblue px-2.5 py-1 text-[11px] font-medium text-royal">
                        {s}
                      </span>
                    ))}
                  </div>
                  <span className="mt-5 inline-flex items-center gap-1.5 text-xs font-semibold text-royal">
                    View laboratory details <ExternalLink className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                  </span>
                </div>
              </Link>
            </StaggerItem>
          ))}
        </StaggerGrid>
      </div>
    </div>
  );
};

export const LaboratoryDetailPage: React.FC = () => {
  const { slug } = useParams();
  const [lab, setLab] = useState<any>(null);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    if (!slug) return;
    apiRequest(`/public/laboratories/${slug}`)
      .then(setLab)
      .catch(() => setNotFound(true));
  }, [slug]);

  usePageMeta({
    title: lab ? `${lab.name} — VEMU AI&ML Laboratories` : "Laboratory — VEMU AI&ML",
    description: lab?.introduction || "Laboratory facilities at the Department of AI&ML, VEMU Institute of Technology."
  });

  if (notFound) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-20 text-center">
        <h1 className="font-heading text-2xl font-bold text-navy">Laboratory not found</h1>
        <p className="mt-2 text-sm text-mutedtext">The laboratory record may have been moved or is not yet published.</p>
        <Link to="/laboratories" className="btn-primary mt-6">Back to Laboratories</Link>
      </div>
    );
  }

  if (!lab) {
    return <div className="mx-auto max-w-7xl px-4 py-16 text-sm text-mutedtext">Loading laboratory details...</div>;
  }

  const lists = [
    { title: "Equipment", items: lab.equipment || [] },
    { title: "Available Software & Toolchains", items: lab.software || [] },
    { title: "Practical Experiments", items: lab.experiments || [] },
    { title: "Learning Outcomes", items: lab.outcomes || [], check: true }
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Laboratory Facilities"
        title={lab.name}
        subtitle="Practical learning environment for AI&ML students and faculty."
      />
      <div className="mx-auto max-w-7xl px-4 py-10">
        <Link to="/laboratories" className="inline-flex items-center gap-2 text-xs font-semibold text-royal hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to all laboratories
        </Link>

        <div className="mt-6 grid gap-8 lg:grid-cols-12">
          <FadeInSection className="lg:col-span-7">
            <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
              <div className="overflow-hidden">
                {lab.photo_url ? (
                  <img src={assetUrl(lab.photo_url)} alt={lab.name} className="h-72 w-full object-cover transition duration-700 hover:scale-105 sm:h-96" />
                ) : (
                  <div className="flex h-72 flex-col items-center justify-center bg-bggray px-6 text-center sm:h-96">
                    <FlaskConical className="h-10 w-10 text-royal/50 animate-float" />
                    <p className="mt-3 text-sm font-semibold text-navy">Official laboratory photograph</p>
                    <p className="mt-1 text-xs text-mutedtext">An authorized administrator can upload a verified photograph.</p>
                  </div>
                )}
              </div>
            </div>
            <div className="mt-6 rounded-2xl border border-line bg-white p-6">
              <h2 className="font-heading text-xl font-bold text-navy">About the Laboratory</h2>
              <p className="mt-3 text-sm leading-7 text-mutedtext">{lab.introduction}</p>
              {lab.is_placeholder === 1 && (
                <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
                  This laboratory record is an editable placeholder. Equipment, software, and experiments should be
                  verified and updated by the department before publication.
                </div>
              )}
            </div>
          </FadeInSection>

          <StaggerGrid className="space-y-5 lg:col-span-5">
            {lists.map((list) => (
              <StaggerItem key={list.title}>
                <section className="rounded-2xl border border-line bg-white p-6 transition-all duration-300 hover:-translate-y-0.5 hover:shadow-university">
                  <h2 className="font-heading text-base font-bold text-navy">{list.title}</h2>
                  {list.items.length === 0 ? (
                    <p className="mt-2 text-xs text-mutedtext">To be published by the department.</p>
                  ) : (
                    <ul className="mt-3 space-y-2.5 text-sm text-mutedtext">
                      {list.items.map((item: string, idx: number) => (
                        <li key={`${item}-${idx}`} className="flex items-start gap-2.5">
                          {list.check ? (
                            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-royal" />
                          ) : (
                            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-royal" />
                          )}
                          <span className="leading-6">{item}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </StaggerItem>
            ))}
            <StaggerItem>
              <Link to="/contact" className="btn-primary w-full !text-xs">Ask About Laboratory Facilities</Link>
            </StaggerItem>
          </StaggerGrid>
        </div>
      </div>
    </div>
  );
};

export const ResearchPage: React.FC = () => {
  const [data, setData] = useState<any>({ domains: [], publications: [] });
  const [domain, setDomain] = useState("");
  useEffect(() => {
    const q = domain ? `?domain=${encodeURIComponent(domain)}` : "";
    apiRequest(`/public/research${q}`).then(setData).catch(() => {});
  }, [domain]);
  return (
    <div>
      <PageHeader eyebrow="Research & Innovation" title="AI&ML Research Focus Areas" subtitle="Faculty publications, student research, patents, and collaborative innovation." />
      <div className="mx-auto max-w-7xl px-4 py-12 space-y-8">
        <FadeInSection>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => setDomain("")} className={`rounded-full px-4 py-1.5 text-xs font-semibold transition-all duration-200 hover:-translate-y-0.5 ${!domain ? "bg-navy text-white shadow" : "bg-white border border-slate-200 text-darktext hover:border-royal/40"}`}>All Domains</button>
            {data.domains.map((d: string) => (
              <button key={d} onClick={() => setDomain(d)} className={`rounded-full px-4 py-1.5 text-xs font-semibold transition-all duration-200 hover:-translate-y-0.5 ${domain === d ? "bg-royal text-white shadow" : "bg-white border border-slate-200 text-darktext hover:border-royal/40"}`}>{d}</button>
            ))}
          </div>
        </FadeInSection>
        <FadeInSection delay={0.08}>
          <div className="card-university">
            <h2 className="font-heading text-lg font-bold text-navy">Publications &amp; Patents</h2>
            {data.publications.length === 0 ? (
              <p className="mt-3 text-sm text-mutedtext">Verified faculty and student research publications added via the Admin Portal will appear here.</p>
            ) : (
              <div className="mt-4 divide-y divide-slate-100">
                {data.publications.map((p: any, index: number) => (
                  <motion.div
                    key={p.id}
                    initial={{ opacity: 0, y: 8 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true, amount: 0.5 }}
                    transition={{ duration: 0.3, delay: Math.min(index * 0.04, 0.2) }}
                    className="py-3 transition-colors hover:bg-lightblue/30"
                  >
                    <div className="font-semibold text-darktext">{p.title}</div>
                    <div className="text-xs text-mutedtext">{p.authors} • {p.venue} ({p.year}) • {p.domain}</div>
                  </motion.div>
                ))}
              </div>
            )}
          </div>
        </FadeInSection>
      </div>
    </div>
  );
};

export const StudentActivitiesPage: React.FC = () => {
  const [projects, setProjects] = useState<any[]>([]);
  useEffect(() => { apiRequest("/public/projects").then((d) => setProjects(d.projects || [])).catch(() => {}); }, []);
  return (
    <div>
      <PageHeader eyebrow="Student Life" title="Student Activities, Clubs & Project Showcase" subtitle="Technical clubs, hackathons, coding competitions, internships, and student-built AI/ML projects." />
      <div className="mx-auto max-w-7xl px-4 py-12 space-y-8">
        <StaggerGrid className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {["Technical Clubs", "Hackathons", "Coding Competitions", "Industrial Visits", "Internships & Certifications"].map((item) => (
            <StaggerItem key={item}>
              <div className="card-university h-full text-center font-heading text-sm font-bold text-navy">{item}</div>
            </StaggerItem>
          ))}
        </StaggerGrid>
        <FadeInSection delay={0.06}>
          <h2 className="font-heading text-xl font-bold text-navy">Student Project Showcase</h2>
          <StaggerGrid className="mt-4 grid gap-6 md:grid-cols-3">
            {projects.length === 0 ? (
              <StaggerItem className="md:col-span-3">
                <div className="card-university text-sm text-mutedtext">Student AI&ML projects published by faculty/admins will be showcased here with GitHub and live demo links.</div>
              </StaggerItem>
            ) : (
              projects.map((p) => (
                <StaggerItem key={p.id}>
                  <div className="card-university h-full">
                    <h3 className="font-heading text-base font-bold text-navy">{p.title}</h3>
                    <p className="mt-2 text-sm text-mutedtext">{p.description}</p>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {(p.technologies || []).map((t: string) => <span key={t} className="rounded bg-lightblue px-2 py-0.5 text-xs font-medium text-royal">{t}</span>)}
                    </div>
                    <div className="mt-4 flex gap-3 text-xs font-semibold text-royal">
                      {p.github_url && <a href={p.github_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">GitHub <ExternalLink className="h-3 w-3" /></a>}
                      {p.live_demo_url && <a href={p.live_demo_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">Live Demo <ExternalLink className="h-3 w-3" /></a>}
                    </div>
                  </div>
                </StaggerItem>
              ))
            )}
          </StaggerGrid>
        </FadeInSection>
      </div>
    </div>
  );
};

export const PlacementsPage: React.FC = () => {
  const [data, setData] = useState<any>({ records: [], training_tracks: [] });
  useEffect(() => { apiRequest("/public/placements").then(setData).catch(() => {}); }, []);
  return (
    <div>
      <PageHeader eyebrow="Career Development" title="Placements & Placement Preparation" subtitle="Structured aptitude, technical, and coding training alongside verified placement records." />
      <div className="mx-auto max-w-7xl px-4 py-12 space-y-8">
        <StaggerGrid className="grid gap-4 md:grid-cols-5">
          {(data.training_tracks || []).map((t: string) => (
            <StaggerItem key={t}>
              <div className="card-university h-full text-sm font-semibold text-navy">{t}</div>
            </StaggerItem>
          ))}
        </StaggerGrid>
        <FadeInSection delay={0.06}>
          <div className="card-university">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <h2 className="font-heading text-xl font-bold text-navy">Verified Recruitment &amp; Internship Records</h2>
              <Link to="/student/login" className="btn-primary !text-xs">Launch Student Placement Tests</Link>
            </div>
            {data.records.length === 0 ? (
              <p className="mt-4 text-sm text-mutedtext">Official placement statistics and company recruitment records will be published here by the Placement Coordinator and Super Admin.</p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-bggray text-xs uppercase text-mutedtext">
                    <tr><th className="p-3">Year</th><th className="p-3">Company</th><th className="p-3">Role</th><th className="p-3">Students</th><th className="p-3">Type</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.records.map((r: any, index: number) => (
                      <motion.tr
                        key={r.id}
                        initial={{ opacity: 0, y: 6 }}
                        whileInView={{ opacity: 1, y: 0 }}
                        viewport={{ once: true, amount: 0.6 }}
                        transition={{ duration: 0.3, delay: Math.min(index * 0.04, 0.2) }}
                        className="transition-colors hover:bg-lightblue/40"
                      >
                        <td className="p-3">{r.academic_year}</td><td className="p-3 font-semibold">{r.company_name}</td><td className="p-3">{r.role_title}</td><td className="p-3">{r.students_placed}</td><td className="p-3">{r.record_type}</td>
                      </motion.tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </FadeInSection>
      </div>
    </div>
  );
};

export const EventsPage: React.FC = () => {
  const [data, setData] = useState<any>({ events: [], announcements: [] });
  useEffect(() => { apiRequest("/public/events").then(setData).catch(() => {}); }, []);
  const upcoming = (data.events || []).filter((e: any) => e.status !== "COMPLETED");
  const previous = (data.events || []).filter((e: any) => e.status === "COMPLETED");
  return (
    <div>
      <PageHeader eyebrow="Department Calendar" title="Events, Workshops & Announcements" subtitle="Upcoming and past workshops, hackathons, FDPs, guest lectures, and technical competitions." />
      <div className="mx-auto max-w-7xl px-4 py-12 space-y-10">
        <div>
          <FadeInSection>
            <h2 className="font-heading text-xl font-bold text-navy">Upcoming Events ({upcoming.length})</h2>
          </FadeInSection>
          <StaggerGrid className="mt-4 grid gap-6 md:grid-cols-3">
            {upcoming.length === 0 ? <StaggerItem className="md:col-span-3"><div className="card-university text-sm text-mutedtext">No upcoming events scheduled yet.</div></StaggerItem> : upcoming.map((ev: any) => (
              <StaggerItem key={ev.id}>
                <div className="card-university h-full">
                  <span className="rounded-full bg-lightblue px-2.5 py-0.5 text-xs font-semibold text-royal">{ev.category}</span>
                  <h3 className="mt-2 font-heading text-base font-bold text-navy">{ev.title}</h3>
                  <p className="mt-1 text-xs text-mutedtext">{ev.event_date} • {ev.venue}</p>
                  <p className="mt-2 text-sm text-mutedtext">{ev.description}</p>
                </div>
              </StaggerItem>
            ))}
          </StaggerGrid>
        </div>
        <div>
          <FadeInSection>
            <h2 className="font-heading text-xl font-bold text-navy">Previous Events ({previous.length})</h2>
          </FadeInSection>
          <StaggerGrid className="mt-4 grid gap-6 md:grid-cols-3">
            {previous.length === 0 ? <StaggerItem className="md:col-span-3"><div className="card-university text-sm text-mutedtext">Completed department events will be archived here.</div></StaggerItem> : previous.map((ev: any) => (
              <StaggerItem key={ev.id}>
                <div className="card-university h-full opacity-90">
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-mutedtext">{ev.category}</span>
                  <h3 className="mt-2 font-heading text-base font-bold text-navy">{ev.title}</h3>
                  <p className="mt-1 text-xs text-mutedtext">{ev.event_date}</p>
                </div>
              </StaggerItem>
            ))}
          </StaggerGrid>
        </div>
      </div>
    </div>
  );
};

export const GalleryPage: React.FC = () => {
  const [items, setItems] = useState<any[]>([]);
  const [cat, setCat] = useState("");
  const [activeTab, setActiveTab] = useState<"ALL" | "IMAGE" | "VIDEO">("ALL");
  const [lightbox, setLightbox] = useState<any>(null);
  const [zoomed, setZoomed] = useState(false);
  const categories = ["Campus", "Faculty", "Workshops", "Hackathons", "Laboratories", "Student Activities", "Industrial Visits", "Department Celebrations"];

  useEffect(() => {
    const params = new URLSearchParams();
    if (cat) params.set("category", cat);
    const qs = params.toString() ? `?${params.toString()}` : "";
    apiRequest(`/public/gallery${qs}`).then((d) => setItems(d.items || [])).catch(() => {});
  }, [cat]);

  const photos = items.filter((it) => it.media_type === "IMAGE");
  const videos = items.filter((it) => it.media_type === "VIDEO");
  const showPhotos = activeTab === "ALL" || activeTab === "IMAGE";
  const showVideos = activeTab === "ALL" || activeTab === "VIDEO";

  return (
    <div>
      <PageHeader eyebrow="Media Archive" title="Photos & Video Gallery" subtitle="Explore official campus photography, laboratory highlights, workshops, hackathons, and department videos." />
      <div className="mx-auto max-w-7xl px-4 py-12 space-y-10">
        {/* Media Type Tabs + Category Filters */}
        <FadeInSection>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1">
              <button onClick={() => setActiveTab("ALL")} className={`rounded-md px-4 py-1.5 text-xs font-semibold transition-all ${activeTab === "ALL" ? "bg-navy text-white shadow" : "text-darktext hover:bg-lightblue"}`}>All Media ({items.length})</button>
              <button onClick={() => setActiveTab("IMAGE")} className={`rounded-md px-4 py-1.5 text-xs font-semibold transition-all ${activeTab === "IMAGE" ? "bg-royal text-white shadow" : "text-darktext hover:bg-lightblue"}`}>Photos ({photos.length})</button>
              <button onClick={() => setActiveTab("VIDEO")} className={`rounded-md px-4 py-1.5 text-xs font-semibold transition-all ${activeTab === "VIDEO" ? "bg-royal text-white shadow" : "text-darktext hover:bg-lightblue"}`}>Videos ({videos.length})</button>
            </div>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => setCat("")} className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all hover:-translate-y-0.5 ${!cat ? "bg-navy text-white shadow" : "bg-white border border-slate-200 hover:border-royal/40"}`}>All Categories</button>
              {categories.map((c) => (
                <button key={c} onClick={() => setCat(c)} className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all hover:-translate-y-0.5 ${cat === c ? "bg-royal text-white shadow" : "bg-white border border-slate-200 hover:border-royal/40"}`}>{c}</button>
              ))}
            </div>
          </div>
        </FadeInSection>

        {/* PHOTOS SECTION */}
        {showPhotos && (
          <section className="space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2">
              <h2 className="font-heading text-xl font-bold text-navy">Photo Gallery</h2>
              <span className="text-xs font-medium text-mutedtext">{photos.length} photo(s)</span>
            </div>
            {photos.length === 0 ? (
              <FadeInSection>
                <div className="overflow-hidden rounded-2xl border border-line bg-white">
                  <div className="relative">
                    <img
                      src={campusPhotoUrl}
                      alt="VEMU Institute of Technology campus"
                      loading="lazy"
                      className="h-60 w-full object-cover sm:h-72"
                    />
                    <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-navy/95 via-navy/70 to-navy/20" aria-hidden="true" />
                    <motion.div
                      initial={{ opacity: 0, y: 14 }}
                      whileInView={{ opacity: 1, y: 0 }}
                      viewport={{ once: true }}
                      transition={{ duration: 0.5, delay: 0.15 }}
                      className="absolute inset-0 flex flex-col justify-center p-6 text-white sm:p-10"
                    >
                      <div className="text-[10px] font-bold uppercase tracking-[0.22em] text-blue-200">VEMU Campus</div>
                      <div className="mt-1 font-heading text-xl font-bold sm:text-2xl">Official campus photography</div>
                      <p className="mt-2 max-w-lg text-xs leading-5 text-blue-100 sm:text-sm">
                        No photographs have been uploaded in this category yet. Administrators can publish official
                        campus, laboratory, and event photos from the Admin Portal.
                      </p>
                    </motion.div>
                  </div>
                </div>
              </FadeInSection>
            ) : (
              <StaggerGrid className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                {photos.map((it) => (
                  <StaggerItem key={it.id}>
                    <button onClick={() => { setLightbox(it); setZoomed(false); }} className="card-university !p-0 overflow-hidden text-left group h-full w-full">
                      <div className="overflow-hidden">
                        <img src={assetUrl(it.media_url)} alt={it.title} loading="lazy" className="h-52 w-full object-cover transition duration-500 group-hover:scale-105" />
                      </div>
                      <div className="p-4">
                        <div className="text-xs font-semibold text-royal">{it.category}</div>
                        <div className="font-heading text-sm font-bold text-navy">{it.title}</div>
                        {it.caption && <p className="mt-1 text-xs text-mutedtext line-clamp-2">{it.caption}</p>}
                      </div>
                    </button>
                  </StaggerItem>
                ))}
              </StaggerGrid>
            )}
          </section>
        )}

        {/* VIDEOS SECTION */}
        {showVideos && (
          <section className="space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2">
              <h2 className="font-heading text-xl font-bold text-navy">Video Gallery</h2>
              <span className="text-xs font-medium text-mutedtext">{videos.length} video(s)</span>
            </div>
            {videos.length === 0 ? (
              <FadeInSection>
                <div className="card-university text-sm text-mutedtext">
                  No videos published in this category yet. Administrators can upload MP4/WebM clips or add video links from the Admin Portal.
                </div>
              </FadeInSection>
            ) : (
              <StaggerGrid className="grid gap-6 md:grid-cols-2">
                {videos.map((vid) => (
                  <StaggerItem key={vid.id}>
                    <div className="card-university !p-0 overflow-hidden h-full">
                      <video src={assetUrl(vid.media_url)} controls preload="metadata" className="h-64 w-full bg-black object-cover" />
                      <div className="p-4 flex items-center justify-between gap-2">
                        <div>
                          <div className="text-xs font-semibold text-royal">{vid.category}</div>
                          <div className="font-heading text-sm font-bold text-navy">{vid.title}</div>
                          {vid.caption && <p className="mt-1 text-xs text-mutedtext">{vid.caption}</p>}
                        </div>
                        <button onClick={() => { setLightbox(vid); setZoomed(false); }} className="btn-outline !py-1.5 !px-3 !text-xs">Full Screen</button>
                      </div>
                    </div>
                  </StaggerItem>
                ))}
              </StaggerGrid>
            )}
          </section>
        )}

        {/* LIGHTBOX / FULL-SCREEN PREVIEW */}
        <AnimatePresence>
          {lightbox && (
            <motion.div
              className="fixed inset-0 z-50 flex items-center justify-center bg-navy/90 p-4 backdrop-blur-sm"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.22 }}
              onClick={() => setLightbox(null)}
            >
              <motion.div
                className="relative max-w-5xl w-full rounded-xl bg-white p-4 shadow-2xl"
                initial={{ opacity: 0, scale: 0.94, y: 18 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.96, y: 10 }}
                transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
                onClick={(e) => e.stopPropagation()}
              >
              <div className="flex items-center justify-between pb-3">
                <div>
                  <span className="text-xs font-semibold text-royal">{lightbox.category} • {lightbox.media_type}</span>
                  <h3 className="font-heading text-base font-bold text-navy">{lightbox.title}</h3>
                </div>
                <div className="flex items-center gap-2">
                  {lightbox.media_type === "IMAGE" && (
                    <button onClick={() => setZoomed(!zoomed)} className="btn-outline !py-1 !px-3 !text-xs">
                      {zoomed ? "Reset Zoom" : "Zoom In"}
                    </button>
                  )}
                  <button onClick={() => setLightbox(null)} className="rounded-full bg-slate-100 p-1.5 hover:bg-slate-200"><X className="h-5 w-5" /></button>
                </div>
              </div>
              <div className="max-h-[75vh] overflow-auto flex justify-center bg-slate-950 rounded-lg">
                {lightbox.media_type === "VIDEO" ? (
                  <video src={assetUrl(lightbox.media_url)} controls autoPlay className="max-h-[72vh] w-full" />
                ) : (
                  <img
                    src={assetUrl(lightbox.media_url)}
                    alt={lightbox.title}
                    onClick={() => setZoomed(!zoomed)}
                    className={`cursor-zoom-in transition-transform duration-200 ${zoomed ? "scale-150" : "max-h-[72vh] object-contain"}`}
                  />
                )}
              </div>
              {lightbox.caption && <p className="mt-3 text-xs text-mutedtext">{lightbox.caption}</p>}
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
};

export const ContactPage: React.FC = () => {
  const [form, setForm] = useState({ name: "", email: "", phone: "", subject: "", message: "" });
  const [status, setStatus] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatus("Sending...");
    try {
      const res = await apiRequest("/public/contact", { method: "POST", body: JSON.stringify(form) });
      setStatus(res.message);
      setForm({ name: "", email: "", phone: "", subject: "", message: "" });
    } catch (err: any) {
      setStatus(`Error: ${err.message}`);
    }
  };
  return (
    <div>
      <PageHeader eyebrow="Get in Touch" title="Contact Department of AI&ML" subtitle="Reach VEMU Institute of Technology — Department of Artificial Intelligence & Machine Learning." />
      <StaggerGrid className="mx-auto max-w-7xl px-4 py-12 grid gap-8 md:grid-cols-3">
        <StaggerItem>
          <div className="card-university h-full space-y-4 text-sm">
            <div className="-mx-6 -mt-6 mb-1 overflow-hidden rounded-t-2xl border-b border-line">
              <img
                src={campusPhotoUrl}
                alt="VEMU Institute of Technology campus"
                loading="lazy"
                className="h-40 w-full object-cover transition duration-700 hover:scale-105"
              />
            </div>
            <h2 className="font-heading text-lg font-bold text-navy">Department Office</h2>
            <div className="flex gap-3"><MapPin className="h-5 w-5 shrink-0 text-royal" /><span>VEMU Institute of Technology, Dept. of AI&ML (Update official campus address in Admin CMS)</span></div>
            <div className="flex gap-3"><Mail className="h-5 w-5 shrink-0 text-royal" /><span>aiml-dept@example.edu</span></div>
            <div className="flex gap-3"><Phone className="h-5 w-5 shrink-0 text-royal" /><span>+91-XXXXXXXXXX</span></div>
          </div>
        </StaggerItem>
        <StaggerItem className="md:col-span-2">
          <form onSubmit={submit} className="card-university h-full space-y-4">
            <h2 className="font-heading text-lg font-bold text-navy">Send an Enquiry</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Full Name" className="rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
              <input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="Email Address" className="rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="Phone Number (Optional)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
              <input required value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} placeholder="Subject" className="rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
            </div>
            <textarea required rows={4} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} placeholder="Your message..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm transition focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20" />
            <div className="flex items-center gap-4">
              <button type="submit" className="btn-primary">Submit Enquiry</button>
              <AnimatePresence>
                {status && (
                  <motion.span
                    initial={{ opacity: 0, x: -8 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0 }}
                    className="text-sm font-medium text-royal"
                  >
                    {status}
                  </motion.span>
                )}
              </AnimatePresence>
            </div>
          </form>
        </StaggerItem>
      </StaggerGrid>
    </div>
  );
};
