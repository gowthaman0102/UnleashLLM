"use client";

import { useHealth } from "@/hooks/use-health";

export function HealthStatus() {
  const { live, database, loading, error } = useHealth();
  if (loading) {
    return (
      <div className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-4 text-sm text-[#517166]">
        Checking backend and database health…
      </div>
    );
  }
  if (error) {
    return (
      <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]">
        Backend health unavailable: {error}
      </div>
    );
  }
  const databaseHealthy = database?.database.status === "healthy";
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[#517166]">
          Application
        </p>
        <p className="mt-2 text-sm font-semibold text-[#12372a]">
          {live?.status === "ok" ? "Live" : "Unavailable"}
        </p>
      </div>
      <div className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[#517166]">
          PostgreSQL
        </p>
        <p
          className={`mt-2 text-sm font-semibold ${databaseHealthy ? "text-[#0f766e]" : "text-[#9a3f28]"}`}
        >
          {databaseHealthy ? "Connected" : "Unavailable"}
        </p>
      </div>
    </div>
  );
}
