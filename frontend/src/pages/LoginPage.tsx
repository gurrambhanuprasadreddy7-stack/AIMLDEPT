import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { Loader2, Lock, ShieldCheck } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import type { AuthUser } from "../hooks/useAuth";
import { VemuLogo } from "../components/VemuLogo";

export const LoginPage: React.FC<{ studentOnly?: boolean }> = ({ studentOnly = false }) => {
  const { login, changePassword, logout } = useAuth();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [pendingUser, setPendingUser] = useState<AuthUser | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const routeForRole = (role: AuthUser["role"]) => {
    if (role === "STUDENT") navigate("/student");
    else if (role === "FACULTY") navigate("/faculty-portal");
    else if (role === "HOD") navigate("/hod");
    else if (role === "PLACEMENT_COORDINATOR") navigate("/placement-coordinator");
    else navigate("/admin");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const user = await login(identifier, password);
      if (user.must_change_password) {
        // Keep the temporary password in state only long enough to submit the
        // mandatory change; it is never written to storage or the URL.
        setPendingUser(user);
        setNewPassword("");
        setConfirmPassword("");
        return;
      }
      routeForRole(user.role);
    } catch (err: any) {
      setError(err.message || "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      setError("The new password and confirmation do not match.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      const role = pendingUser?.role;
      await changePassword(password, newPassword);
      setPendingUser(null);
      setPassword("");
      setNewPassword("");
      setConfirmPassword("");
      if (role) routeForRole(role);
    } catch (err: any) {
      setError(err.message || "The password could not be changed.");
    } finally {
      setLoading(false);
    }
  };

  const cancelForcedChange = () => {
    void logout();
    setPendingUser(null);
    setPassword("");
    setNewPassword("");
    setConfirmPassword("");
    setError("");
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-navy px-4 py-10">
      <div
        className="pointer-events-none absolute inset-0"
        aria-hidden="true"
        style={{
          backgroundImage:
            "radial-gradient(circle at 18% 20%, rgba(22,119,255,0.35) 0%, rgba(22,119,255,0) 42%), radial-gradient(circle at 85% 80%, rgba(22,119,255,0.22) 0%, rgba(22,119,255,0) 45%)"
        }}
      />

      <div className="aurora-blob -left-24 top-10 h-72 w-72 bg-royal/40" aria-hidden="true" />
      <div
        className="aurora-blob -right-20 bottom-0 h-80 w-80 bg-sky-500/30"
        aria-hidden="true"
        style={{ animationDelay: "-9s" }}
      />
      <div className="hero-grid pointer-events-none absolute inset-0 opacity-30" aria-hidden="true" />

      <motion.div
        initial={{ opacity: 0, y: 26, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
        className="relative grid w-full max-w-4xl overflow-hidden rounded-2xl bg-white shadow-2xl md:grid-cols-5"
      >
        <div className="relative hidden flex-col justify-between bg-navy p-8 text-white md:col-span-2 md:flex">
          <div
            className="pointer-events-none absolute inset-0 opacity-60"
            aria-hidden="true"
            style={{ backgroundImage: "linear-gradient(160deg, rgba(22,119,255,0.22) 0%, rgba(7,26,53,0) 55%)" }}
          />
          <div className="relative">
            <div className="flex items-center gap-3">
              <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-white p-1.5 shadow-lg ring-1 ring-white/40">
                <VemuLogo className="h-full w-full" />
              </span>
              <div>
                <div className="font-heading text-xl font-extrabold leading-none tracking-tight">VEMU</div>
                <div className="mt-1.5 text-[9px] font-semibold uppercase tracking-[0.2em] text-blue-200">
                  Institute of Technology
                </div>
              </div>
            </div>

            <div className="mt-9 text-[10px] font-semibold uppercase tracking-[0.24em] text-blue-200">Department of</div>
            <h1 className="mt-1 font-heading text-2xl font-bold leading-tight">
              Artificial Intelligence &amp; Machine Learning
            </h1>
            <p className="mt-3 text-[11px] italic leading-5 text-[#9CC7FF]">
              &ldquo;Empowering Future Innovators Through Artificial Intelligence and Machine Learning.&rdquo;
            </p>
          </div>

          <div className="relative mt-8 space-y-3 text-xs text-blue-100">
            {[
              "Secure, role-based access for students, faculty, HOD, placement and admin teams.",
              "Attendance, MCQ and coding examinations, study materials and placement preparation.",
              "All academic data is served by the department platform over an authenticated API."
            ].map((text, index) => (
              <motion.div
                key={text}
                initial={{ opacity: 0, x: -14 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.45, delay: 0.35 + index * 0.1, ease: [0.22, 1, 0.36, 1] }}
                className="flex items-start gap-2.5"
              >
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#9CC7FF]" />
                <span>{text}</span>
              </motion.div>
            ))}
          </div>
        </div>

        <div className="p-6 sm:p-8 md:col-span-3">
          <div className="flex items-center gap-3 md:hidden">
            <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-white p-1 shadow ring-1 ring-line">
              <VemuLogo className="h-full w-full" />
            </span>
            <div>
              <div className="font-heading text-sm font-bold text-navy">VEMU INSTITUTE OF TECHNOLOGY</div>
              <div className="text-[10px] font-semibold uppercase tracking-wide text-royal">Department of AI&amp;ML</div>
            </div>
          </div>

          <div className="mt-6 md:mt-0">
            <div className="text-[10px] font-bold uppercase tracking-[0.2em] text-royal">
              {pendingUser ? "First Login" : studentOnly ? "Student Portal" : "Academic Portal"}
            </div>
            <h2 className="mt-1 font-heading text-xl font-bold text-navy">
              {pendingUser
                ? "Set a New Password"
                : studentOnly
                  ? "Student Sign In"
                  : "Staff, HOD & Admin Sign In"}
            </h2>
            <p className="mt-1 text-xs leading-5 text-mutedtext">
              {pendingUser
                ? `Welcome, ${pendingUser.full_name}. Your account is using a temporary password. Choose a new password to continue.`
                : studentOnly
                  ? "Sign in with your roll number or institutional email to access attendance, exams, results and placement preparation."
                  : "Sign in with your institutional email or student roll number."}
            </p>
          </div>

          <AnimatePresence>
            {error && (
              <motion.div
                initial={{ opacity: 0, y: -6, height: 0 }}
                animate={{ opacity: 1, y: 0, height: "auto" }}
                exit={{ opacity: 0, y: -6, height: 0 }}
                className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
              >
                {error}
              </motion.div>
            )}
          </AnimatePresence>

          {pendingUser ? (
            <form onSubmit={handlePasswordChange} className="mt-6 space-y-4">
              <div>
                <label htmlFor="new-password" className="block text-xs font-semibold text-navy">New Password</label>
                <input
                  id="new-password"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 characters"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20"
                />
                <p className="mt-1 text-[11px] leading-4 text-mutedtext">
                  Use at least 8 characters with uppercase, lowercase, and a digit.
                </p>
              </div>
              <div>
                <label htmlFor="confirm-password" className="block text-xs font-semibold text-navy">Confirm New Password</label>
                <input
                  id="confirm-password"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter the new password"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20"
                />
              </div>
              <button type="submit" disabled={loading} className="btn-primary w-full !py-3">
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
                {loading ? "Updating..." : "Update Password & Continue"}
              </button>
              <button
                type="button"
                onClick={cancelForcedChange}
                className="w-full text-xs font-medium text-mutedtext hover:text-navy hover:underline"
              >
                Cancel and sign out
              </button>
            </form>
          ) : (
            <>
              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
                <div>
                  <label htmlFor="login-identifier" className="block text-xs font-semibold text-navy">Email or Roll Number</label>
                  <input
                    id="login-identifier"
                    type="text"
                    required
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder={studentOnly ? "25aiml101" : "name@vemu.org or 25aiml101"}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20"
                  />
                </div>
                <div>
                  <label htmlFor="login-password" className="block text-xs font-semibold text-navy">Password</label>
                  <input
                    id="login-password"
                    type="password"
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-royal focus:outline-none focus:ring-2 focus:ring-royal/20"
                  />
                </div>
                <button type="submit" disabled={loading} className="btn-primary w-full !py-3">
                  {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Lock className="h-4 w-4" />}
                  {loading ? "Signing in..." : "Sign In Securely"}
                </button>
              </form>

              <div className="mt-6 flex items-center justify-between text-xs text-mutedtext">
                <Link to="/" className="font-medium text-royal hover:underline">← Back to Website</Link>
                {studentOnly ? (
                  <Link to="/login" className="hover:text-navy hover:underline">Staff / Admin Login</Link>
                ) : (
                  <Link to="/student/login" className="hover:text-navy hover:underline">Student Login</Link>
                )}
              </div>
            </>
          )}
        </div>
      </motion.div>
    </div>
  );
};
