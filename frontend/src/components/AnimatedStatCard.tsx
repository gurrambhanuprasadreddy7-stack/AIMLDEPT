import React, { useEffect, useState } from "react";

const TONES = {
  blue: "bg-lightblue text-royal",
  green: "bg-emerald-50 text-emerald-700",
  amber: "bg-amber-50 text-amber-700",
  violet: "bg-violet-50 text-violet-700",
  navy: "bg-slate-100 text-navy"
};

export type StatTone = keyof typeof TONES;

export const AnimatedStatCard: React.FC<{
  label: string;
  value: number;
  isPlaceholder?: boolean;
  icon?: React.ReactNode;
  tone?: StatTone;
}> = ({ label, value, isPlaceholder, icon, tone = "blue" }) => {
  const [display, setDisplay] = useState(0);

  useEffect(() => {
    if (value <= 0) {
      setDisplay(0);
      return;
    }
    let frame = 0;
    const steps = 28;
    const timer = window.setInterval(() => {
      frame += 1;
      setDisplay(Math.round((value * frame) / steps));
      if (frame >= steps) window.clearInterval(timer);
    }, 24);
    return () => window.clearInterval(timer);
  }, [value]);

  return (
    <div className="group relative overflow-hidden rounded-2xl border border-line/80 bg-white p-5 text-left shadow-sm transition-all duration-300 hover:-translate-y-1 hover:border-[#BFD9FF] hover:shadow-university">
      <div className="flex items-start justify-between gap-2">
        <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${TONES[tone]}`}>
          {icon}
        </span>
        {isPlaceholder && (
          <span className="rounded-full bg-lightblue px-2 py-0.5 text-[10px] font-semibold text-royal">
            Admin Editable
          </span>
        )}
      </div>
      <div className="mt-4 font-heading text-3xl font-bold text-navy">{display.toLocaleString()}</div>
      <div className="mt-1 text-sm font-medium text-mutedtext">{label}</div>
    </div>
  );
};
