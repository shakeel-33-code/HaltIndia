"use client";

import { useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Capabilities = {
  marketplace_domains: string[];
  operational_domains: string[];
  proof_required: string[];
};

type CorridorReadiness = {
  corridor_id: string;
  code: string;
  version: number;
  name: string;
  state: string;
  missing_attestations: number;
  operational_expansion_ready: boolean | null;
  economics_ready: boolean | null;
  health_state: string | null;
  open_operation_items: number;
  open_safety_incidents: number;
  latest_decision: string | null;
  technically_configured: boolean;
  field_validated_for_expansion: boolean;
  blockers: string[];
};

type Readiness = {
  corridors: CorridorReadiness[];
  technically_configured_corridors: number;
  field_validated_corridors: number;
};

export default function LaunchPage() {
  const [subject, setSubject] = useState("platform-admin");
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [error, setError] = useState<string | null>(null);
  const devAuth = isPilotDevAuthEnabled();

  async function load() {
    setError(null);
    try {
      const [capabilityData, readinessData] = await Promise.all([
        api<Capabilities>("/v1/launch/capabilities"),
        api<Readiness>("/v1/admin/launch/readiness", {}, subject),
      ]);
      setCapabilities(capabilityData);
      setReadiness(readinessData);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Launch readiness unavailable.");
    }
  }

  return (
    <div className="min-h-screen">
      <ScaleNav />
      <main className="ng-shell py-10 sm:py-14">
        <p className="ng-kicker">Launch control</p>
        <h1 className="ng-display mt-4 max-w-[16ch] text-4xl leading-none sm:text-6xl">Separate software readiness from real-market proof.</h1>
        <p className="mt-5 max-w-3xl leading-7 text-[var(--ng-muted)]">A corridor can be technically configured without being validated for expansion. This surface keeps activation, operational evidence, economics, safety and explicit launch decisions visible as separate gates.</p>

        <section className="ng-panel mt-8 flex flex-wrap items-end gap-4 p-5">
          <label className="min-w-64 flex-1 text-sm font-semibold">Administrator subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label>
          <button className="ng-button" disabled={!devAuth} onClick={() => void load()}>Load launch readiness</button>
        </section>

        {readiness ? <section className="mt-8 grid gap-4 sm:grid-cols-2"><Metric label="Technically configured corridors" value={readiness.technically_configured_corridors} /><Metric label="Field-validated corridors" value={readiness.field_validated_corridors} /></section> : null}

        <section className="mt-8 grid gap-5">
          {readiness?.corridors.map((item) => (
            <article key={item.corridor_id} className="ng-panel p-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{item.code} v{item.version} · {item.state}</p><h2 className="mt-2 text-2xl font-black">{item.name}</h2></div>
                <div className="flex gap-2 text-xs font-bold uppercase tracking-wider"><span className="rounded-full border border-[var(--ng-border)] px-3 py-2">Technical: {item.technically_configured ? "ready" : "blocked"}</span><span className="rounded-full border border-[var(--ng-border)] px-3 py-2">Field: {item.field_validated_for_expansion ? "validated" : "unproven"}</span></div>
              </div>
              <div className="mt-5 grid gap-3 sm:grid-cols-3 lg:grid-cols-6"><Fact label="Attestations missing" value={String(item.missing_attestations)} /><Fact label="Operational evidence" value={state(item.operational_expansion_ready)} /><Fact label="Economics" value={state(item.economics_ready)} /><Fact label="Health" value={item.health_state ?? "missing"} /><Fact label="Ops queue" value={String(item.open_operation_items)} /><Fact label="Safety incidents" value={String(item.open_safety_incidents)} /></div>
              <div className="mt-5"><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">Latest decision</p><p className="mt-1 font-semibold">{item.latest_decision ?? "No explicit decision yet"}</p></div>
              {item.blockers.length ? <div className="mt-5 flex flex-wrap gap-2">{item.blockers.map((blocker) => <span key={blocker} className="rounded-full border border-[var(--ng-border)] px-3 py-1 text-xs font-semibold">{blocker.replaceAll("_", " ")}</span>)}</div> : <p className="mt-5 font-semibold">No launch blockers in the aggregated evidence.</p>}
            </article>
          ))}
        </section>

        {capabilities ? <section className="mt-10 grid gap-6 lg:grid-cols-3"><Capability title="Marketplace domains" items={capabilities.marketplace_domains} /><Capability title="Operational domains" items={capabilities.operational_domains} /><Capability title="Still requires real proof" items={capabilities.proof_required} /></section> : null}
        {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}

function state(value: boolean | null) {
  if (value === null) return "missing";
  return value ? "pass" : "blocked";
}

function Metric({ label, value }: { label: string; value: number }) {
  return <article className="ng-panel p-6"><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{label}</p><p className="mt-3 text-4xl font-black">{value}</p></article>;
}

function Fact({ label, value }: { label: string; value: string }) {
  return <div><p className="text-[10px] font-bold uppercase tracking-wider text-[var(--ng-muted)]">{label}</p><p className="mt-1 font-semibold">{value}</p></div>;
}

function Capability({ title, items }: { title: string; items: string[] }) {
  return <article className="ng-panel p-6"><h2 className="text-xl font-black">{title}</h2><ul className="mt-4 grid gap-2 text-sm text-[var(--ng-muted)]">{items.map((item) => <li key={item}>• {item}</li>)}</ul></article>;
}
