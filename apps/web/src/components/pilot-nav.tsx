"use client";

import { ArrowLeft, CircleDollarSign, Gauge, Map, RadioTower, Warehouse } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Brand } from "./brand";

const links = [
  ["Journeys", "/pilot/trips", Map],
  ["Onboarding", "/pilot/onboarding", RadioTower],
  ["Supply", "/pilot/supply", Warehouse],
  ["Operations", "/pilot/ops", Gauge],
  ["Economics", "/pilot/economics", CircleDollarSign],
] as const;

export function PilotNav() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-[rgba(4,31,26,.9)] text-white backdrop-blur-2xl">
      <nav className="ng-shell flex min-h-[4.8rem] items-center gap-5" aria-label="Pilot workspace navigation">
        <div className="shrink-0"><Brand inverse /></div>
        <div className="ng-workspace-strip flex-1">
          {links.map(([label, href, Icon]) => (
            <Link
              key={href}
              href={href}
              data-active={pathname === href}
              className="ng-workspace-link !text-white/64 data-[active=true]:!bg-white data-[active=true]:!text-[var(--ng-forest-deep)] hover:!bg-white/8 hover:!text-white"
            >
              <Icon size={14} /> {label}
            </Link>
          ))}
        </div>
        <Link href="/" className="inline-flex min-h-10 shrink-0 items-center gap-2 rounded-full border border-white/15 px-3 text-xs font-bold text-white/72 transition-colors hover:bg-white/10 hover:text-white"><ArrowLeft size={14} /> <span className="hidden xl:inline">Public site</span></Link>
      </nav>
    </header>
  );
}
