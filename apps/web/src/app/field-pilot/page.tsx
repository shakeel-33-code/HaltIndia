"use client";

import { FormEvent, useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Plan = {
  id: string;
  corridor_id: string;
  version: number;
  state: string;
  primary_resource_type: string;
  primary_persona: string;
  acquisition_channel: string;
  required_zones: string[];
};

type Readiness = {
  plan_id: string;
  state: string;
  host_interviews: number;
  traveller_interviews: number;
  verified_supply: number;
  zones_meeting_supply: number;
  zones_meeting_fallback: number;
  required_zone_count: number;
  active_participants: number;
  completed_concierge_sessions: number;
  completed_bookings: number;
  readiness_met: boolean;
  blockers: string[];
};

export default function FieldPilotPage() {
  const [subject, setSubject] = useState("pilot-admin");
  const [corridorId, setCorridorId] = useState("");
  const [plans, setPlans] = useState<Plan[]>([]);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  async function load(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const result = await api<Plan[]>(
        `/v1/admin/field-pilot/corridors/${corridorId}/plans`,
        {},
        subject,
      );
      setPlans(result);
      if (result[0]) {
        const status = await api<Readiness>(
          `/v1/admin/field-pilot/plans/${result[0].id}/readiness`,
          {},
          subject,
        );
        setReadiness(status);
      } else {
        setReadiness(null);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Field pilot data unavailable.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen">
      <ScaleNav />
      <main className="ng-shell py-12 sm:py-16">
        <p className="ng-kicker">Field validation</p>
        <h1 className="ng-display mt-4 max-w-[18ch] text-4xl leading-none sm:text-6xl">
          Operate the corridor as an experiment, not a launch claim.
        </h1>
        <p className="mt-5 max-w-3xl leading-7 text-[var(--ng-muted)]">
          Track interviews, verified anchor supply, fallback coverage, recruited travellers,
          supervised concierge sessions and completed bookings. This workspace records real
          field evidence; it does not create proof automatically.
        </p>

        {!devAuth ? (
          <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">
            Production use requires managed authentication and an administrator role.
          </p>
        ) : null}

        <form onSubmit={load} className="ng-panel mt-10 grid gap-4 p-5 md:grid-cols-[1fr_2fr_auto] md:items-end">
          <label className="text-sm font-semibold">
            Admin subject
            <input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} />
          </label>
          <label className="text-sm font-semibold">
            Corridor ID
            <input className="ng-field mt-2 font-normal" value={corridorId} onChange={(event) => setCorridorId(event.target.value)} placeholder="UUID" />
          </label>
          <button className="ng-button" disabled={loading || !corridorId || !devAuth}>
            {loading ? "Loading…" : "Load field pilot"}
          </button>
        </form>

        {readiness ? (
          <>
            <section className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Field pilot readiness">
              <Metric label="Host interviews" value={readiness.host_interviews} />
              <Metric label="Traveller interviews" value={readiness.traveller_interviews} />
              <Metric label="Verified supply" value={readiness.verified_supply} />
              <Metric label="Active participants" value={readiness.active_participants} />
              <Metric label="Zones with supply" value={`${readiness.zones_meeting_supply}/${readiness.required_zone_count}`} />
              <Metric label="Zones with fallback" value={`${readiness.zones_meeting_fallback}/${readiness.required_zone_count}`} />
              <Metric label="Concierge completions" value={readiness.completed_concierge_sessions} />
              <Metric label="Completed bookings" value={readiness.completed_bookings} />
            </section>
            <section className="ng-panel mt-6 p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-xl font-black">Evidence gate</h2>
                <span className="ng-status">{readiness.readiness_met ? "ready" : "blocked"}</span>
              </div>
              {readiness.blockers.length ? (
                <ul className="mt-4 grid gap-2 text-sm text-[var(--ng-muted)]">
                  {readiness.blockers.map((blocker) => <li key={blocker}>{blocker.replaceAll("_", " ")}</li>)}
                </ul>
              ) : (
                <p className="mt-4 text-sm text-[var(--ng-muted)]">All configured field-pilot targets are met.</p>
              )}
            </section>
          </>
        ) : null}

        <section className="ng-panel mt-8 p-6">
          <h2 className="text-xl font-black">Plans</h2>
          <div className="mt-4 grid gap-3">
            {plans.map((plan) => (
              <article key={plan.id} className="rounded-xl border border-[var(--ng-border)] p-4">
                <p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">
                  v{plan.version} · {plan.state} · {plan.primary_resource_type}
                </p>
                <h3 className="mt-2 font-bold">{plan.primary_persona}</h3>
                <p className="mt-1 text-sm text-[var(--ng-muted)]">{plan.acquisition_channel} · {plan.required_zones.join(", ")}</p>
              </article>
            ))}
            {!plans.length ? <p className="text-sm text-[var(--ng-muted)]">No plan loaded.</p> : null}
          </div>
        </section>
        {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <article className="ng-panel p-5">
      <p className="text-[10px] font-extrabold uppercase tracking-[.12em] text-[var(--ng-muted)]">{label}</p>
      <p className="mt-4 text-3xl font-bold tracking-[-.05em]">{value}</p>
    </article>
  );
}
