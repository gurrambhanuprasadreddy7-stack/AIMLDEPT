import React, { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { LogOut, Menu, X } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { VemuLogo } from "../components/VemuLogo";
import { usePageMeta } from "../hooks/usePageMeta";
import { PageTransition, ScrollToTop } from "../components/PageTransition";
import { ScrollProgress } from "../components/ScrollProgress";

export interface NavEntry {
  to: string;
  label: string;
  icon?: React.ReactNode;
}

export const PortalLayout: React.FC<{ title: string; navItems: NavEntry[] }> = ({ title, navItems }) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  usePageMeta({ title: `${title} — VEMU AI&ML`, description: "Secure VEMU AI&ML academic portal.", noIndex: true });

  const handleLogout = () => {
    void logout();
    navigate("/");
  };

  const initials = (user?.full_name || "User")
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
  const roleLabel = (user?.role || "").replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());

  return (
    <div className="flex min-h-screen bg-bggray text-darktext">
      <ScrollProgress />
      <ScrollToTop />
      {open && (
        <button
          type="button"
          aria-label="Close sidebar"
          className="fixed inset-0 z-30 bg-navy/60 lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 transform flex-col bg-navy text-white transition-transform lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <Link to="/" className="group flex min-w-0 items-center gap-2.5">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-white p-1 shadow ring-1 ring-white/40 transition-transform duration-500 group-hover:rotate-3 group-hover:scale-105">
              <VemuLogo className="h-full w-full" />
            </span>
            <div className="min-w-0">
              <div className="truncate font-heading text-sm font-extrabold tracking-wide">VEMU</div>
              <div className="truncate text-[10px] uppercase tracking-[0.14em] text-blue-300">{title}</div>
            </div>
          </Link>
          <button onClick={() => setOpen(false)} className="rounded p-1 hover:bg-white/10 lg:hidden" aria-label="Close sidebar">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="border-b border-slate-800 px-5 py-3">
          <div className="text-[9px] font-semibold uppercase tracking-[0.2em] text-slate-500">Department of</div>
          <div className="text-[11px] font-semibold leading-4 text-slate-300">Artificial Intelligence &amp; Machine Learning</div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Portal navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `relative flex items-center gap-2.5 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-all duration-200 before:absolute before:left-0 before:top-1/2 before:h-5 before:w-1 before:-translate-y-1/2 before:rounded-r-full before:bg-white before:transition-opacity before:content-[''] ${
                  isActive
                    ? "bg-royal text-white shadow-sm before:opacity-100"
                    : "text-slate-300 before:opacity-0 hover:translate-x-0.5 hover:bg-slate-800 hover:text-white"
                }`
              }
            >
              {item.icon && <span className="flex h-4 w-4 shrink-0 items-center justify-center opacity-80">{item.icon}</span>}
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <div className="truncate text-xs font-semibold text-white">{user?.full_name}</div>
          <div className="truncate text-[11px] text-slate-400">
            {user?.email} • {user?.role}
          </div>
          <button
            onClick={handleLogout}
            className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-white transition hover:bg-red-600"
          >
            <LogOut className="h-4 w-4" /> Logout
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-line bg-white px-4 py-3 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setOpen(true)}
              className="rounded-lg border border-line p-2 lg:hidden"
              aria-label="Open sidebar"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate font-heading text-lg font-bold text-navy">{title}</h1>
              <p className="hidden text-[11px] text-mutedtext sm:block">
                VEMU Institute of Technology • Department of AI&amp;ML
              </p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-3">
            <Link to="/" className="hidden text-xs font-semibold text-royal hover:underline sm:inline">
              ← Public Website
            </Link>
            <span className="hidden h-8 w-px bg-line sm:block" aria-hidden="true" />
            <div className="flex items-center gap-2.5 rounded-full border border-line bg-bggray/60 py-1 pl-1 pr-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-navy text-[11px] font-bold text-white">
                {initials || "VU"}
              </span>
              <span className="hidden text-left sm:block">
                <span className="block max-w-[160px] truncate text-xs font-semibold leading-4 text-navy">{user?.full_name}</span>
                <span className="block text-[10px] leading-3 text-mutedtext">{roleLabel}</span>
              </span>
            </div>
          </div>
        </header>
        <main className="relative flex-1 overflow-x-hidden p-4 lg:p-8">
          <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
            <div className="aurora-blob -right-24 top-10 h-64 w-64 bg-royal/10" />
            <div className="aurora-blob -left-20 bottom-0 h-56 w-56 bg-sky-400/10" style={{ animationDelay: "-7s" }} />
          </div>
          <div className="relative">
            <PageTransition>
              <Outlet />
            </PageTransition>
          </div>
        </main>
      </div>
    </div>
  );
};
