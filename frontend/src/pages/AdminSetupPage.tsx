import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { KeyRound, Loader2, Lock, ShieldCheck } from "lucide-react";
import { apiRequest } from "../services/api";
import { usePageMeta } from "../hooks/usePageMeta";
import { VemuLogo } from "../components/VemuLogo";

export const AdminSetupPage: React.FC = () => {
  usePageMeta({
    title: "First Administrator Setup — VEMU AI&ML",
    description: "Secure one-time Super Admin, HOD, and Faculty account bootstrap for the VEMU AI&ML departmental platform.",
    noIndex: true
  });

  const navigate = useNavigate();
  const [form, setForm] = useState({
    setup_token: "",
    full_name: "",
    email: "",
    password: "",
    confirm_password: "",
    hod_full_name: "",
    hod_email: "",
    hod_password: "",
    faculty_full_name: "",
    faculty_email: "",
    faculty_password: ""
  });
  const [status, setStatus] = useState("");
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatus("");
    if (form.password !== form.confirm_password) {
      setStatus("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiRequest<{ message?: string }>("/auth/setup-admin", {
        method: "POST",
        body: JSON.stringify({
          setup_token: form.setup_token,
          full_name: form.full_name,
          email: form.email,
          password: form.password,
          hod: {
            full_name: form.hod_full_name,
            email: form.hod_email,
            password: form.hod_password
          },
          faculty: {
            full_name: form.faculty_full_name,
            email: form.faculty_email,
            password: form.faculty_password
          }
        })
      });
      setSuccess(true);
      setStatus(
        res?.message ||
          "Super Admin, HOD, and Faculty accounts created successfully. You can now sign in with the new credentials."
      );
    } catch (err: any) {
      setStatus(`Setup failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const inputClass =
    "mt-1 w-full rounded-lg border border-line px-3 py-2.5 text-sm focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20";

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-navy px-4 py-12">
      <div className="aurora-blob -left-24 top-10 h-72 w-72 bg-royal/40" aria-hidden="true" />
      <div className="aurora-blob -right-20 bottom-0 h-80 w-80 bg-sky-400/25" aria-hidden="true" style={{ animationDelay: "-8s" }} />
      <div className="pointer-events-none absolute inset-0 hero-grid opacity-[0.12]" aria-hidden="true" />
      <motion.div
        initial={{ opacity: 0, y: 22, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
        className="relative w-full max-w-2xl rounded-2xl bg-white p-8 shadow-2xl"
      >
        <div className="flex items-center gap-3">
          <VemuLogo className="h-12 w-auto" />
          <div>
            <div className="font-heading text-sm font-bold text-navy">VEMU INSTITUTE OF TECHNOLOGY</div>
            <div className="text-xs text-mutedtext">Department of AI&amp;Machine Learning</div>
          </div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
          className="mt-6 flex items-start gap-3 rounded-xl border border-line bg-bggray p-4"
        >
          <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-royal" />
          <p className="text-xs leading-5 text-mutedtext">
            This one-time setup creates the first Super Admin together with the HOD and Faculty accounts. It requires
            the private{" "}
            <code className="rounded bg-white px-1 py-0.5 font-mono text-[11px]">ADMIN_SETUP_TOKEN</code> configured on
            the backend. Public administrator registration is disabled, and setup is rejected if a Super Admin already
            exists.
          </p>
        </motion.div>

        {success ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
            className="mt-6 space-y-4"
          >
            <div className="rounded-lg bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">{status}</div>
            <button onClick={() => navigate("/login")} className="btn-primary w-full !py-3">
              Go to Login
            </button>
          </motion.div>
        ) : (
          <form onSubmit={submit} className="mt-6 space-y-5">
            <div>
              <label className="block text-xs font-semibold text-navy">Setup Token</label>
              <div className="relative mt-1">
                <KeyRound className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-mutedtext" />
                <input
                  required
                  type="password"
                  value={form.setup_token}
                  onChange={(e) => setForm({ ...form, setup_token: e.target.value })}
                  placeholder="Private server-side setup token"
                  className="w-full rounded-lg border border-line py-2.5 pl-10 pr-3 text-sm focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20"
                />
              </div>
            </div>

            <fieldset className="space-y-3 rounded-xl border border-line p-4">
              <legend className="px-1 font-heading text-sm font-bold text-navy">Super Admin Account</legend>
              <div>
                <label className="block text-xs font-semibold text-navy">Full Name</label>
                <input
                  required
                  value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  placeholder="Administrator name"
                  className={inputClass}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-navy">Institutional Email</label>
                <input
                  required
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  placeholder="admin@vemu.org"
                  className={inputClass}
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-navy">Password</label>
                  <input
                    required
                    type="password"
                    minLength={10}
                    value={form.password}
                    onChange={(e) => setForm({ ...form, password: e.target.value })}
                    placeholder="At least 10 characters"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-navy">Confirm Password</label>
                  <input
                    required
                    type="password"
                    minLength={10}
                    value={form.confirm_password}
                    onChange={(e) => setForm({ ...form, confirm_password: e.target.value })}
                    placeholder="Repeat password"
                    className={inputClass}
                  />
                </div>
              </div>
            </fieldset>

            <div className="grid gap-4 md:grid-cols-2">
              <fieldset className="space-y-3 rounded-xl border border-line p-4">
                <legend className="px-1 font-heading text-sm font-bold text-navy">HOD Account</legend>
                <div>
                  <label className="block text-xs font-semibold text-navy">Full Name</label>
                  <input
                    required
                    value={form.hod_full_name}
                    onChange={(e) => setForm({ ...form, hod_full_name: e.target.value })}
                    placeholder="Head of Department name"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-navy">Email</label>
                  <input
                    required
                    type="email"
                    value={form.hod_email}
                    onChange={(e) => setForm({ ...form, hod_email: e.target.value })}
                    placeholder="hod@vemu.org"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-navy">Password</label>
                  <input
                    required
                    type="password"
                    minLength={10}
                    value={form.hod_password}
                    onChange={(e) => setForm({ ...form, hod_password: e.target.value })}
                    placeholder="At least 10 characters"
                    className={inputClass}
                  />
                </div>
              </fieldset>

              <fieldset className="space-y-3 rounded-xl border border-line p-4">
                <legend className="px-1 font-heading text-sm font-bold text-navy">Faculty Account</legend>
                <div>
                  <label className="block text-xs font-semibold text-navy">Full Name</label>
                  <input
                    required
                    value={form.faculty_full_name}
                    onChange={(e) => setForm({ ...form, faculty_full_name: e.target.value })}
                    placeholder="Faculty member name"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-navy">Email</label>
                  <input
                    required
                    type="email"
                    value={form.faculty_email}
                    onChange={(e) => setForm({ ...form, faculty_email: e.target.value })}
                    placeholder="faculty@vemu.org"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-navy">Password</label>
                  <input
                    required
                    type="password"
                    minLength={10}
                    value={form.faculty_password}
                    onChange={(e) => setForm({ ...form, faculty_password: e.target.value })}
                    placeholder="At least 10 characters"
                    className={inputClass}
                  />
                </div>
              </fieldset>
            </div>

            <p className="text-[11px] leading-4 text-mutedtext">
              Each account must use a unique email address and a strong password (at least 10 characters with upper
              case, lower case, and a digit).
            </p>

            <AnimatePresence>
              {status && (
                <motion.div
                  initial={{ opacity: 0, y: -6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0 }}
                  className="rounded-lg bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
                >
                  {status}
                </motion.div>
              )}
            </AnimatePresence>
            <button type="submit" disabled={loading} className="btn-primary w-full !py-3">
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Lock className="h-4 w-4" />}{" "}
              {loading ? "Creating accounts..." : "Create Super Admin, HOD & Faculty Accounts"}
            </button>
          </form>
        )}

        <div className="mt-6 flex items-center justify-between text-xs text-mutedtext">
          <Link to="/" className="text-royal hover:underline">← Back to Website</Link>
          <Link to="/login" className="hover:underline">Administrator Login</Link>
        </div>
      </motion.div>
    </div>
  );
};
