import React from "react";
import { motion } from "framer-motion";

const TONES = {
  royal: "#1677FF",
  navy: "#071A35",
  green: "#059669",
  amber: "#D97706",
  violet: "#7C3AED"
};

export const ProgressRing: React.FC<{
  value: number;
  size?: number;
  stroke?: number;
  tone?: keyof typeof TONES;
  label?: string;
  showValue?: boolean;
  variant?: "light" | "dark";
}> = ({ value, size = 72, stroke = 7, tone = "royal", label, showValue = true, variant = "light" }) => {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;
  const dark = variant === "dark";

  return (
    <div className="relative inline-flex shrink-0 items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={dark ? "rgba(255,255,255,0.18)" : "#E8EEF6"}
          strokeWidth={stroke}
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={TONES[tone]}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        {showValue && (
          <span
            className={`font-heading text-base font-extrabold leading-none ${dark ? "text-white" : "text-navy"}`}
          >
            {Math.round(clamped)}%
          </span>
        )}
        {label && (
          <span
            className={`mt-0.5 text-[8px] font-bold uppercase tracking-[0.08em] ${
              dark ? "text-blue-200" : "text-mutedtext"
            }`}
          >
            {label}
          </span>
        )}
      </div>
    </div>
  );
};
