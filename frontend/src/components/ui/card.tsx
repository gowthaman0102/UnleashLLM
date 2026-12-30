import type { ReactNode } from "react";

type CardProps = {
  children: ReactNode;
  className?: string;
};

export function Card({ children, className = "" }: CardProps) {
  return (
    <section
      className={`rounded-xl border border-[#d8e3df] bg-white p-6 shadow-[0_8px_24px_rgba(18,55,42,0.06)] ${className}`}
    >
      {children}
    </section>
  );
}
