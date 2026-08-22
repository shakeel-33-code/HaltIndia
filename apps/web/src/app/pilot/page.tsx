"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api, PilotConfig, recordPilotEvent } from "@/lib/pilot-api";

const steps = [
  ["1", "Complete traveller profile", "Use a concise identity and add a measured vehicle when relevant."],
  ["2", "Create a journey", "Set origin, destination and optional vehicle to calculate a route snapshot."],
  ["3", "Search the corridor", "See verified parking, stays, services, alerts and programs close to the route."],
  ["4", "Escalate failures", "Open a concierge case when supply, trust, routing or support does not work."],
] as const;

export default function PilotPage() {
  const [config, setConfig] = useState<PilotConfig | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void recordPilotEvent("landing_view", "success", "pilot_home");
    void api<PilotConfig>("/v1/pilot/config")
      .then(setConfig)
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Pilot config unavailable."));
  }, []);

  return (
    <main className="mx-auto max-w-7xl px-6 py-10 lg:px-8">
      <nav className="flex flex-wrap items-center justify-between gap-4">
        <Link href="/" className="text-xl font-black tracking-tight">
          NOMAD<span className="text-[var(--ng-accent-strong)]">GRID</span>
        </Link>
        <span className="rounded-full border border-[var(--ng-border)] bg-white px-3 py-1 text-xs font-bold">
          M15 PILOT READINESS
        </span>
      </nav>

      <section className="mt-16 grid gap-10 lg:grid-cols-[1.3fr_0.7fr] lg:items-end">
        <div>
          <p className="text-sm font-bold tracking-[0.2em] text-[var(--ng-accent-strong)]">
            CORRIDOR-FIRST LAUNCH
          </p>
          <h1 className="mt-4 max-w-4xl text-5xl font-black leading-[1.03] tracking-tight sm:text-7xl">
            Plan, verify and supervise the first real journeys.
          </h1>
          <p className="mt-6 max-w-3xl text-lg leading-8 text-[var(--ng-muted)]">
            This pilot console connects the journey, trust and marketplace foundations into one supervised flow. It deliberately measures failures before NomadGrid expands geography.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/pilot/onboarding" className="rounded-lg bg-black px-5 py-3 text-sm font-bold text-white">
              Start pilot onboarding
            </Link>
            <Link href="/pilot/trips" className="rounded-lg border border-[var(--ng-border)] bg-white px-5 py-3 text-sm font-bold">
              Open journey console
            </Link>
          </div>
        </div>

        <aside className="rounded-2xl border border-[var(--ng-border)] bg-white p-6" aria-label="Pilot corridor status">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-[var(--ng-muted)]">Pilot status</p>
          {error ? <p className="mt-4 font-semibold" role="alert">{error}</p> : null}
          {!config && !error ? <p className="mt-4 text-[var(--ng-muted)]">Loading launch configuration…</p> : null}
          {config ? (
            <dl className="mt-4 grid gap-4 text-sm">
              <div>
                <dt className="font-semibold">Stage</dt>
                <dd className="text-[var(--ng-muted)]">{config.stage}</dd>
              </div>
              <div>
                <dt className="font-semibold">Corridor</dt>
                <dd className="text-[var(--ng-muted)]">{config.corridor_name ?? "Not selected yet"}</dd>
              </div>
              <div>
                <dt className="font-semibold">Support model</dt>
                <dd className="text-[var(--ng-muted)]">{config.support_mode}</dd>
              </div>
              <div>
                <dt className="font-semibold">Launch gate</dt>
                <dd className="text-[var(--ng-muted)]">
                  {config.enabled && config.configured ? "Enabled for configured corridor" : "Fail-closed until corridor configuration is approved"}
                </dd>
              </div>
            </dl>
          ) : null}
        </aside>
      </section>

      <section aria-label="Pilot workflow" className="mt-16 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {steps.map(([number, title, description]) => (
          <article key={number} className="rounded-2xl border border-[var(--ng-border)] bg-white p-5">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[var(--ng-surface)] text-sm font-black">{number}</span>
            <h2 className="mt-4 text-lg font-black">{title}</h2>
            <p className="mt-2 text-sm leading-6 text-[var(--ng-muted)]">{description}</p>
          </article>
        ))}
      </section>

      <section className="mt-10 flex flex-wrap gap-4 border-t border-[var(--ng-border)] pt-8 text-sm font-semibold">
        <Link href="/stays" className="underline underline-offset-4">Browse inclusive stays</Link>
        <Link href="/pilot/ops" className="underline underline-offset-4">Open concierge operations</Link>
      </section>
    </main>
  );
}
