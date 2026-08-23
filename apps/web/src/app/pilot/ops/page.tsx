"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { api, isPilotDevAuthEnabled, PilotMetrics } from "@/lib/pilot-api";

type PilotCase = {
  id: string;
  case_type: string;
  severity: string;
  state: string;
  summary: string;
  resource_type: string | null;
  resolution_note: string | null;
  created_at: string;
};

const subjectKey = "nomadgrid-pilot-subject";

export default function PilotOpsPage() {
  const [subject, setSubject] = useState("pilot-moderator");
  const [metrics, setMetrics] = useState<PilotMetrics | null>(null);
  const [cases, setCases] = useState<PilotCase[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  async function load(event?: FormEvent) {
    event?.preventDefault();
    setLoading(true);
    setError(null);
    try {
      window.localStorage.setItem(subjectKey, subject);
      const [metricResult, caseResult] = await Promise.all([
        api<PilotMetrics>("/v1/admin/pilot/metrics?window_days=14", {}, subject),
        api<PilotCase[]>("/v1/admin/pilot/cases", {}, subject),
      ]);
      setMetrics(metricResult);
      setCases(caseResult);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Operations data unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function resolveCase(caseId: string) {
    setError(null);
    try {
      await api(
        `/v1/admin/pilot/cases/${caseId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            state: "resolved",
            resolution_note: "Resolved during supervised corridor pilot operations.",
          }),
        },
        subject,
      );
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Case update failed.");
    }
  }

  return (
    <main className="mx-auto max-w-7xl px-6 py-10 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Link href="/pilot" className="text-sm font-semibold underline">Back to pilot</Link>
        <div className="flex gap-4">
          <Link href="/pilot/economics" className="text-sm font-semibold underline">Unit economics</Link>
          <Link href="/pilot/trips" className="text-sm font-semibold underline">Journey console</Link>
        </div>
      </div>
      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">CONCIERGE OPERATIONS</p>
      <h1 className="mt-3 max-w-4xl text-4xl font-black tracking-tight">Turn every pilot failure into measurable operating evidence.</h1>
      <p className="mt-4 max-w-3xl leading-7 text-[var(--ng-muted)]">
        This surface is intentionally restricted to moderator/admin roles. It focuses on search success, open operational cases and critical incidents rather than vanity engagement metrics.
      </p>

      {!devAuth ? <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">Production operations require managed authentication and reviewer roles.</p> : null}

      <form onSubmit={load} className="mt-8 flex flex-wrap items-end gap-4 rounded-xl border border-[var(--ng-border)] bg-white p-5">
        <label className="min-w-64 flex-1 text-sm font-semibold">Reviewer pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
        <button disabled={loading || !devAuth} className="rounded-lg bg-black px-5 py-2.5 text-sm font-bold text-white disabled:opacity-50">{loading ? "Loading…" : "Load pilot evidence"}</button>
      </form>

      {metrics ? (
        <section aria-label="Pilot stage-gate metrics" className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <Metric label="Unique sessions" value={String(metrics.unique_sessions)} />
          <Metric label="Corridor searches" value={String(metrics.corridor_searches)} />
          <Metric label="Zero-result searches" value={String(metrics.corridor_zero_results)} />
          <Metric label="Search success" value={metrics.search_success_rate === null ? "—" : `${Math.round(metrics.search_success_rate * 100)}%`} />
          <Metric label="Open / critical cases" value={`${metrics.open_cases} / ${metrics.critical_open_cases}`} />
        </section>
      ) : null}

      <section aria-label="Pilot cases" className="mt-8 rounded-2xl border border-[var(--ng-border)] bg-white p-6">
        <div className="flex items-center justify-between gap-4"><h2 className="text-xl font-black">Operational cases</h2><span className="text-sm text-[var(--ng-muted)]">{cases.length} loaded</span></div>
        <div className="mt-4 grid gap-3">
          {cases.map((item) => (
            <article key={item.id} className="rounded-xl border border-[var(--ng-border)] p-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{item.severity} · {item.case_type.replaceAll("_", " ")} · {item.state}</p><h3 className="mt-1 font-bold">{item.summary}</h3></div>
                {item.state !== "resolved" && item.state !== "dismissed" ? <button onClick={() => void resolveCase(item.id)} className="text-sm font-bold underline">Mark resolved</button> : null}
              </div>
            </article>
          ))}
          {!cases.length ? <p className="text-sm text-[var(--ng-muted)]">No pilot cases loaded.</p> : null}
        </div>
      </section>
      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
    </main>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <article className="rounded-2xl border border-[var(--ng-border)] bg-white p-5"><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{label}</p><p className="mt-2 text-3xl font-black">{value}</p></article>;
}
