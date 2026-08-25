import Link from "next/link";

export function Brand({ inverse = false }: { inverse?: boolean }) {
  return (
    <Link href="/" className="group inline-flex items-center gap-2.5" aria-label="NomadGrid home">
      <span
        className={`relative grid h-9 w-9 place-items-center overflow-hidden rounded-xl shadow-[0_8px_20px_rgba(4,31,26,.16)] transition-transform duration-300 [transform-style:preserve-3d] group-hover:-rotate-3 group-hover:scale-105 ${inverse ? "bg-white text-[var(--ng-forest-deep)]" : "bg-[linear-gradient(145deg,#155d4d,#062f28)] text-white"}`}
        aria-hidden="true"
      >
        <span className="absolute h-6 w-6 rotate-45 rounded-[5px] border border-current opacity-20 [transform:translateZ(2px)_rotate(45deg)]" />
        <span className="absolute h-4 w-4 rotate-45 rounded-[4px] border border-current opacity-45 [transform:translateZ(5px)_rotate(45deg)]" />
        <span className="relative text-[10px] font-black tracking-[-0.08em] [transform:translateZ(8px)]">NG</span>
        <span className="absolute inset-x-1 top-0 h-px bg-white/40" />
      </span>
      <span className={`text-[15px] font-extrabold tracking-[-0.04em] ${inverse ? "text-white" : "text-[var(--ng-ink)]"}`}>
        NOMAD<span className={inverse ? "text-[#ff9a6f]" : "text-[var(--ng-accent-strong)]"}>GRID</span>
      </span>
    </Link>
  );
}
