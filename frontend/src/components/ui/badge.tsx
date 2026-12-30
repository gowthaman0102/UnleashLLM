import type { ReactNode } from "react";

type BadgeProps = {
  children: ReactNode;
  tone?: "green" | "teal" | "neutral";
};

export function Badge({ children, tone = "neutral" }: BadgeProps) {
  const tones = {
    green: "bg-[#dcebe5] text-[#12372a]",
    teal: "bg-[#d8efec] text-[#0f766e]",
    neutral: "bg-[#eef2f0] text-[#517166]",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${tones[tone]}`}
    >
      {children}
    </span>
  );
}
