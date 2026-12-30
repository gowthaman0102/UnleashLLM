"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { fetchPortfolioAnalytics } from "@/lib/api";
import type { PortfolioAnalyticsResponse } from "@/types/analytics";

export function PortfolioOverviewWidget() {
  const [data, setData] = useState<PortfolioAnalyticsResponse | null>(null);

  useEffect(() => {
    let active = true;
    fetchPortfolioAnalytics()
      .then((res) => {
        if (active) setData(res);
      })
      .catch(() => {
        // Keep foundation empty activity fallback when backend is unreachable
      });
    return () => {
      active = false;
    };
  }, []);

  if (!data || data.summary.projects_count === 0) {
    return (
      <div className="mt-5 rounded-lg border border-dashed border-[#b8cbc5] bg-[#f7faf8] p-8 text-center">
        <p className="text-sm font-semibold text-[#12372a]">
          No activity to display
        </p>
        <p className="mt-2 text-sm text-[#517166]">
          Project and document processing activity will appear after project
          management data is recorded.
        </p>
        <div className="mt-4 flex flex-wrap justify-center gap-3 text-xs font-semibold">
          <Link href="/analytics" className="text-[#0f766e] hover:underline">
            Open analytics →
          </Link>
          <Link href="/geospatial" className="text-[#12372a] hover:underline">
            Open geospatial map →
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mt-5 space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3">
          <p className="text-xs text-[#517166]">Projects (mapped)</p>
          <p className="mt-1 text-lg font-semibold text-[#12372a]">
            {data.summary.projects_count}{" "}
            <span className="text-xs font-normal text-[#517166]">
              ({data.summary.mapped_projects_count} mapped)
            </span>
          </p>
        </div>
        <div className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3">
          <p className="text-xs text-[#517166]">Approved commitments</p>
          <p className="mt-1 text-lg font-semibold text-[#0f766e]">
            {data.summary.approved_commitments}{" "}
            <span className="text-xs font-normal text-[#517166]">
              ({data.summary.evidence_coverage_pct.toFixed(0)}% linked)
            </span>
          </p>
        </div>
        <div className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3">
          <p className="text-xs text-[#517166]">Confirmed / potential drift</p>
          <p className="mt-1 text-lg font-semibold text-[#9a3f28]">
            {data.summary.confirmed_discrepancies}{" "}
            <span className="text-xs font-normal text-[#9a5005]">
              / {data.summary.potential_discrepancies} potential
            </span>
          </p>
        </div>
      </div>
      <div className="flex flex-wrap gap-4 text-xs font-semibold">
        <Link href="/analytics" className="text-[#0f766e] hover:underline">
          Explore portfolio analytics →
        </Link>
        <Link href="/geospatial" className="text-[#12372a] hover:underline">
          Explore geospatial intelligence map →
        </Link>
        <Link href="/accountability" className="text-[#517166] hover:underline">
          Open accountability console →
        </Link>
        <Link href="/reports" className="text-[#0f766e] hover:underline">
          Generate stakeholder reports →
        </Link>
      </div>
    </div>
  );
}
