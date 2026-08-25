import { ArrowLeft, Gauge, Map, RadioTower, Warehouse } from "lucide-react";
import Link from "next/link";

import { Brand } from "./brand";

const links = [
  ["Journeys", "/pilot/trips", Map],
  ["Onboarding", "/pilot/onboarding", RadioTower],
  ["Supply", "/pilot/supply", Warehouse],
  ["Operations", "/pilot/ops", Gauge],
] as const;

export function PilotNav() {
  return (
    <header className="relative z-40 border-b border-white/10 bg-[var(--ng-forest-deep)] text-white">
      <nav className="ng-shell flex min-h-[4.8rem] items-center justify-between gap-4" aria-label="Pilot workspace navigation">
        <Brand inverse />
        <div className="hidden items-center gap-1 lg:flex">{links.map(([label, href, Icon]) => <Link key={href} href={href} className="inline-flex items-center gap-2 rounded-full px-3 py-2 text-xs font-bold text-white/64 transition-colors hover:bg-white/8 hover:text-white"><Icon size={14} /> {label}</Link>)}</div>
        <Link href="/" className="inline-flex items-center gap-2 rounded-full border border-white/15 px-3 py-2 text-xs font-bold text-white/72 transition-colors hover:bg-white/10 hover:text-white"><ArrowLeft size={14} /> <span className="hidden sm:inline">Public site</span></Link>
      </nav>
    </header>
  );
}
