import Link from "next/link";

import { DomainCard } from "@/components/domain-card";

const domains = [
  ["PARK", "Vehicle-compatible parking with explicit access constraints."],
  ["STAY", "Verified household, remote-host and managed stays with transparent quality."],
  ["REFILL", "Freshness-labelled water, sanitation and essential traveller utilities."],
  ["REPAIR", "Reviewed roadside mechanics, fuel and emergency-service information."],
  ["CONNECT", "Booking messaging, community, notifications and transaction-backed reviews."],
  ["EXPLORE", "Route-corridor discovery across parking, stays, services, safety and programs."],
] as const;

export default function HomePage() {
  return (
    <main>
      <header className="border-b border-[var(--ng-border)] bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5 lg:px-8">
          <a href="#main" className="text-xl font-black tracking-tight" aria-label="NomadGrid home">
            NOMAD<span className="text-[var(--ng-accent-strong)]">GRID</span>
          </a>
          <div className="flex items-center gap-4">
            <Link href="/pilot" className="text-sm font-semibold underline-offset-4 hover:underline">
              Corridor pilot
            </Link>
            <span className="rounded-full border border-[var(--ng-border)] px-3 py-1 text-xs text-[var(--ng-muted)]">
              Milestone 15
            </span>
          </div>
        </div>
      </header>

      <section id="main" className="mx-auto max-w-7xl px-6 py-20 lg:px-8 lg:py-28">
        <p className="mb-5 text-sm font-bold tracking-[0.2em] text-[var(--ng-accent-strong)]">
          PARK · STAY · REFILL · REPAIR · CONNECT · EXPLORE
        </p>
        <h1 className="max-w-4xl text-5xl font-black leading-[1.04] tracking-tight sm:text-7xl">
          Trusted road travel, now connected by the journey.
        </h1>
        <p className="mt-7 max-w-3xl text-lg leading-8 text-[var(--ng-muted)]">
          NomadGrid combines verified parking, inclusive stays, traveller utilities, roadside
          services, safety intelligence, travel programs and route-aware discovery on one trust,
          booking and payment foundation. Milestone 15 turns those capabilities into a supervised
          corridor-pilot workflow before geographic expansion.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link href="/pilot" className="inline-flex rounded-lg bg-black px-5 py-3 text-sm font-bold text-white">
            Open corridor pilot
          </Link>
          <Link href="/stays" className="inline-flex rounded-lg border border-[var(--ng-border)] bg-white px-5 py-3 text-sm font-bold">
            Browse inclusive stays
          </Link>
        </div>
      </section>

      <section
        aria-label="NomadGrid product domains"
        className="mx-auto grid max-w-7xl gap-4 px-6 pb-20 sm:grid-cols-2 lg:grid-cols-3 lg:px-8"
      >
        {domains.map(([title, description]) => (
          <DomainCard key={title} title={title} description={description} />
        ))}
      </section>
    </main>
  );
}
