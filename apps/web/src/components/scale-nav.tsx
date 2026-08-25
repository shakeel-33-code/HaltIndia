"use client";

import { Activity, BriefcaseBusiness, Compass, FlaskConical, Gauge, HeartHandshake, Rocket, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Brand } from "./brand";

const links = [
  ["Launch", "/launch", Rocket],
  ["Production", "/production-readiness", Activity],
  ["Field pilot", "/field-pilot", FlaskConical],
  ["Membership", "/membership", Sparkles],
  ["Professional", "/professional", BriefcaseBusiness],
  ["Safety", "/safety", ShieldCheck],
  ["Operations", "/operations", Gauge],
  ["Pilot", "/pilot", Compass],
] as const;

export function ScaleNav() {
  const pathname = usePathname();
  return (
    <header className="ng-workspace-header">
      <nav className="ng-shell flex min-h-[4.8rem] items-center gap-5" aria-label="Scale platform">
        <div className="shrink-0"><Brand /></div>
        <div className="ng-workspace-strip flex-1">
          {links.map(([label, href, Icon]) => (
            <Link key={href} href={href} className="ng-workspace-link" data-active={pathname === href || (href === "/pilot" && pathname.startsWith("/pilot/"))}>
              <Icon size={14} aria-hidden="true" /> {label}
            </Link>
          ))}
        </div>
        <Link href="/" className="ng-button-secondary hidden !min-h-10 !px-3 xl:inline-flex"><HeartHandshake size={14} /> Public experience</Link>
      </nav>
    </header>
  );
}
