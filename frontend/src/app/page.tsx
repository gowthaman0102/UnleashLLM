import Link from "next/link";

import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

const capabilities = [
  {
    title: "Trace commitments",
    description:
      "Connect environmental promises to source documents, responsible entities, deadlines, locations, and evidence expectations.",
  },
  {
    title: "Compare reports",
    description:
      "Review later reports against original commitments without treating every change as an automatic violation.",
  },
  {
    title: "Assess evidence",
    description:
      "Distinguish activity evidence, output evidence, outcome evidence, and long-term impact evidence.",
  },
  {
    title: "Require human review",
    description:
      "Keep uncertain, contradictory, and high-impact findings visible to authorized reviewers.",
  },
];

export default function Home() {
  return (
    <div className="min-h-screen bg-[#f7faf8]">
      <SiteHeader />
      <main>
        <section className="mx-auto grid max-w-7xl gap-12 px-5 py-20 sm:px-8 lg:grid-cols-[1.15fr_.85fr] lg:items-center lg:py-28">
          <div>
            <Badge tone="teal">Climate & environment accountability</Badge>
            <h1 className="mt-6 max-w-3xl text-4xl font-semibold leading-tight tracking-tight text-[#12372a] sm:text-6xl">
              Tracking Promises.
              <span className="block text-[#0f766e]">Verifying Impact.</span>
            </h1>
            <p className="mt-6 max-w-2xl text-lg leading-8 text-[#517166]">
              TerraTrace AI connects environmental commitments, later reports,
              source evidence, and human review so accountability decisions
              remain explainable and traceable.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link
                href="/dashboard"
                className="inline-flex min-h-12 items-center justify-center rounded-lg bg-[#12372a] px-6 text-sm font-semibold text-white hover:bg-[#0b2a20]"
              >
                Open dashboard
              </Link>
              <Link
                href="#platform"
                className="inline-flex min-h-12 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-6 text-sm font-semibold text-[#12372a] hover:bg-[#edf4f1]"
              >
                Explore platform
              </Link>
            </div>
          </div>
          <div className="rounded-2xl border border-[#cbdad5] bg-[#edf4f1] p-8">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#517166]">
              Accountability chain
            </p>
            <div className="mt-6 space-y-4">
              {[
                "Original commitment",
                "Later report",
                "Supporting evidence",
                "Explainable assessment",
                "Human review",
              ].map((item, index) => (
                <div
                  key={item}
                  className="flex items-center gap-4 rounded-lg border border-[#d8e3df] bg-white p-4"
                >
                  <span className="grid h-8 w-8 place-items-center rounded-full bg-[#12372a] text-xs font-semibold text-white">
                    {index + 1}
                  </span>
                  <span className="text-sm font-semibold text-[#12372a]">
                    {item}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="platform" className="border-y border-[#d8e3df] bg-white">
          <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
            <Badge tone="green">Platform foundation</Badge>
            <h2 className="mt-5 max-w-2xl text-3xl font-semibold tracking-tight text-[#12372a] sm:text-4xl">
              Evidence-first environmental accountability
            </h2>
            <div className="mt-10 grid gap-5 md:grid-cols-2">
              {capabilities.map((item) => (
                <Card key={item.title}>
                  <h3 className="text-lg font-semibold text-[#12372a]">
                    {item.title}
                  </h3>
                  <p className="mt-3 text-sm leading-6 text-[#517166]">
                    {item.description}
                  </p>
                </Card>
              ))}
            </div>
          </div>
        </section>

        <section id="principles" className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <div className="rounded-2xl bg-[#12372a] px-6 py-10 text-white sm:px-10">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#9bd8ce]">
              Core principle
            </p>
            <h2 className="mt-4 max-w-3xl text-3xl font-semibold tracking-tight">
              No claim becomes a verified judgment without source traceability
              and human review.
            </h2>
            <p className="mt-5 max-w-2xl text-sm leading-7 text-[#d5e7e2]">
              TerraTrace AI distinguishes confirmed information, inferred
              information, unresolved information, and missing evidence.
            </p>
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}
