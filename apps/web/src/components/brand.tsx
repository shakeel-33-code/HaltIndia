import Link from "next/link";

export function Brand({ inverse = false }: { inverse?: boolean }) {
  return (
    <Link href="/" className="inline-flex items-center gap-2.5" aria-label="NomadGrid home">
      <span
        className={`relative grid h-9 w-9 place-items-center overflow-hidden rounded-xl ${inverse ? "bg-white text-[var(--ng-forest-deep)]" : "bg-[var(--ng-forest-deep)] text-white"}`}
        aria-hidden="true"
      >
        <span className="absolute h-5 w-5 rotate-45 rounded-[4px] border border-current opacity-45" />
        <span className="relative text-[10px] font-black tracking-[-0.08em]">NG</span>
      </span>
      <span className={`text-[15px] font-extrabold tracking-[-0.04em] ${inverse ? "text-white" : "text-[var(--ng-ink)]"}`}>
        NOMAD<span className={inverse ? "text-[#ff9a6f]" : "text-[var(--ng-accent-strong)]"}>GRID</span>
      </span>
    </Link>
  );
}
