import Link from "next/link";

type LogoProps = {
  compact?: boolean;
};

export function Logo({ compact = false }: LogoProps) {
  return (
    <Link
      href="/"
      aria-label="TerraTrace AI home"
      className="inline-flex items-center gap-3 text-[#12372a]"
    >
      <span className="grid h-9 w-9 place-items-center rounded-lg bg-[#12372a] text-sm font-semibold text-white">
        TT
      </span>
      {!compact && (
        <span className="flex flex-col leading-none">
          <span className="text-sm font-semibold tracking-[0.16em]">
            TERRATRACE
          </span>
          <span className="mt-1 text-[10px] font-medium tracking-[0.24em] text-[#517166]">
            AI
          </span>
        </span>
      )}
    </Link>
  );
}
