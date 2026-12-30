import { Logo } from "@/components/logo";

export function SiteFooter() {
  return (
    <footer className="border-t border-[#d8e3df] bg-[#eef4f1]">
      <div className="mx-auto flex max-w-7xl flex-col gap-6 px-5 py-8 sm:px-8 md:flex-row md:items-center md:justify-between">
        <Logo compact />
        <p className="max-w-xl text-sm leading-6 text-[#517166]">
          TerraTrace AI is an evidence-assessment tool, not an automated legal
          enforcement system. Findings require source traceability and human
          review.
        </p>
      </div>
    </footer>
  );
}
