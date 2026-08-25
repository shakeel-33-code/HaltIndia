"use client";

import { useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Corridor = {
  id: string;
  code: string;
  version: number;
  name: string;
  acquisition_cohort: string;
  activated_at: string | null;
};

type WorkItem = {
  id: string;
  corridor_id: string;
  category: string;
  severity: string;
  title: string;
  state: string;
  due_at: string | null;
  assigned_user_id: string | null;
};

export default function OperationsPage() {
  const [subject, setSubject] = useState("platform-admin");
  const [corridors, setCorridors] = useState<Corridor[]>([]);
  const [items, setItems] = useState<WorkItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const devAuth = isPilotDevAuthEnabled();

  async function load() {
    setError(null);
    try {
      const [active, queue] = await Promise.all([
        api<Corridor[]>("/v1/operations/active-corridors"),
        api<WorkItem[]>("/v1/admin/operations/work-items", {}, subject),
      ]);
      setCorridors(active);
      setItems(queue);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Operations data unavailable.");
    }
  }

  async function resolve(itemId: string) {
    setError(null);
    try {
      await api(`/v1/admin/operations/work-items/${itemId}`, { method: "PATCH", body: JSON.stringify({ state: "resolved" }) }, subject);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Work item update failed.");
    }
  }

  return (
    <div className="min-h-screen">
      <ScaleNav />
      <main className="ng-shell py-10 sm:py-14">
        <p className="ng-kicker">Multi-corridor operations</p>
        <h1 className="ng-display mt-4 max-w-[16ch] text-4xl leading-none sm:text-6xl">Scale markets through owned queues, not invisible automation.</h1>
        <p className="mt-5 max-w-3xl leading-7 text-[var(--ng-muted)]">Operational scans surface activation, support, trust, finance, supply, compliance and calendar work. Queue actions never replace authoritative domain workflows.</p>

        <section className="ng-panel mt-8 flex flex-wrap items-end gap-4 p-5">
          <label className="min-w-64 flex-1 text-sm font-semibold">Administrator subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label>
          <button className="ng-button" disabled={!devAuth} onClick={() => void load()}>Load operations</button>
        </section>

        <section className="mt-8 grid gap-4 md:grid-cols-3">
          {corridors.map((item) => <article key={item.id} className="ng-panel p-5"><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{item.code} v{item.version}</p><h2 className="mt-2 text-xl font-black">{item.name}</h2><p className="mt-2 text-sm text-[var(--ng-muted)]">{item.acquisition_cohort}</p></article>)}
          {!corridors.length ? <p className="text-sm text-[var(--ng-muted)]">No active corridors loaded.</p> : null}
        </section>

        <section className="ng-panel mt-8 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4"><h2 className="text-xl font-black">Operations queue</h2><span className="text-sm text-[var(--ng-muted)]">{items.length} items</span></div>
          <div className="mt-4 grid gap-3">
            {items.map((item) => <article key={item.id} className="rounded-xl border border-[var(--ng-border)] p-4"><div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{item.severity} · {item.category} · {item.state}</p><h3 className="mt-1 font-bold">{item.title}</h3></div>{item.state !== "resolved" && item.state !== "dismissed" ? <button className="text-sm font-bold underline" onClick={() => void resolve(item.id)}>Resolve</button> : null}</div></article>)}
            {!items.length ? <p className="text-sm text-[var(--ng-muted)]">No operational work items loaded.</p> : null}
          </div>
        </section>
        {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}
