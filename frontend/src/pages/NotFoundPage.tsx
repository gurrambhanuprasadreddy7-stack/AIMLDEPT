import React from "react";
import { Link } from "react-router-dom";
import { Compass, Home, LogIn } from "lucide-react";
import { usePageMeta } from "../hooks/usePageMeta";
import { FadeInSection } from "../components/MotionWrappers";

export const NotFoundPage: React.FC = () => {
  usePageMeta({
    title: "Page not found — VEMU Institute of Technology",
    description: "The page you requested could not be found.",
    noIndex: true
  });

  return (
    <section className="relative overflow-hidden bg-bggray py-20">
      <div className="pointer-events-none absolute -right-24 top-0 h-72 w-72 rounded-full bg-royal/10 blur-3xl" />
      <div className="relative mx-auto max-w-3xl px-4 text-center">
        <FadeInSection>
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-navy text-blue-200 shadow-lg">
            <Compass className="h-8 w-8" />
          </div>
          <p className="mt-6 text-xs font-bold uppercase tracking-[0.25em] text-royal">Error 404</p>
          <h1 className="mt-3 font-heading text-3xl font-bold text-navy sm:text-4xl">
            This page could not be found
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-sm leading-6 text-mutedtext">
            The address may be mistyped, or the page may have moved. Use one of the links
            below to continue to the department website or a portal.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link to="/" className="btn-primary">
              <Home className="h-4 w-4" /> Back to home
            </Link>
            <Link to="/login" className="btn-navy">
              <LogIn className="h-4 w-4" /> Portal sign in
            </Link>
          </div>
        </FadeInSection>
      </div>
    </section>
  );
};
