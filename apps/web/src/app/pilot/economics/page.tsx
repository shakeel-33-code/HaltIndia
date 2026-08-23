"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type ActivationStatus = {
  active: boolean;
  corridor: { id: string; code: string; name: string } | null;
};

type EconomicSnapshot = {
  id: string;
  resource_type: string;
  currency: string;
  booking_count: number;
  gross_booking_value_minor: number;
  realized_platform_revenue_minor: number;
  variable_cost_minor: number;
  contribution_margin_minor: number;
  contribution_margin_per_booking_minor: number | null;
  payment_cost_bps: number | null;
  support_minutes_per_booking: number | null;
  refund_rate: number | null;
  fee_observation_count: number;
  fee_acceptance_rate: number | null;
  cost_capture_complete: boolean;
  economics_ready: boolean;
  blockers: string[];
  evidence_sha256: string;
  created_at: string;
};

type FeeExperiment = {
  id: string;
  name: string;
  resource_type: string;
  method: string;
  state: string;
  target_persona: string;
};

const subjectKey = "nomadgrid-pilot-subject";

export default function PilotEconomicsPage() {
  const [subject, setSubject] = useState("pilot-admin");
  const [activation, setActivation] = useState<ActivationStatus | null>(null);
  const [snapshots, setSnapshots] = useState<EconomicSnapshot[]>([]);
  const [experiments, setExperiments] = useState<FeeExperiment[]>([]);
  const [resourceType, setResourceType] = useState("parking");
  const [currency, setCurrency] = useState("INR");
  const [costCaptureRef, setCostCaptureRef] = useState("");
  const [costType, setCostType] = useState("support");
  const [amountMinor, setAmountMinor] = useState("0");
  const [supportMinutes, setSupportMinutes] = useState("0");
  const [costEvidenceRef, setCostEvidenceRef] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  async function load(event?: FormEvent) {
    event?.preventDefault();
    setLoading(true);
    setError(null);
    try {
      window.localStorage.setItem(subjectKey, subject);
      const status = await api<ActivationStatus>("/v1/activation/status", {}, subject);
      setActivation(status);
      if (!status.active || !status.corridor) {
        setSnapshots([]);
        setExperiments([]);
        return;
      }
      const [snapshotRows, experimentRows] = await Promise.all([
        api<EconomicSnapshot[]>(
          `/v1/admin/economics/corridors/${status.corridor.id}/snapshots`,
          {},
          subject,
        ),
        api<FeeExperiment[]>(
          `/v1/admin/economics/corridors/${status.corridor.id}/experiments`,
          {},
          subject,
        ),
      ]);
      setSnapshots(snapshotRows);
      setExperiments(experimentRows);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unit economics data unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function recordCost(event: FormEvent) {
    event.preventDefault();
    if (!activation?.active || !activation.corridor) return;
    setError(null);
    try {
      await api(
        `/v1/admin/economics/corridors/${activation.corridor.id}/cost-events`,
        {
          method: "POST",
          headers: { "X-Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({
            resource_type: resourceType,
            cost_type: costType,
            currency,
            amount_minor: Number(amountMinor),
            support_minutes: costType === "support" ? Number(supportMinutes) : 0,
            evidence_ref: costEvidenceRef,
            occurred_at: new Date().toISOString(),
          }),
        },
        subject,
      );
      setCostEvidenceRef("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Cost event could not be recorded.");
    }
  }

  async function createSnapshot(event: FormEvent) {
    event.preventDefault();
    if (!activation?.active || !activation.corridor) return;
    setError(null);
    try {
      await api(
        `/v1/admin/economics/corridors/${activation.corridor.id}/snapshots`,
        {
          method: "POST",
          body: JSON.stringify({
            resource_type: resourceType,
            currency,
            window_days: 14,
            cost_capture_complete: Boolean(costCaptureRef),
            cost_capture_evidence_ref: costCaptureRef || null,
          }),
        },
        subject,
      );
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Economic snapshot could not be created.");
    }
  }

  const latest = snapshots.find(
    (item) => item.resource_type === resourceType && item.currency === currency,
  );

  return (
    <main className="mx-auto max-w-7xl px-6 py-10 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Link href="/pilot/ops" className="text-sm font-semibold underline">Back to pilot operations</Link>
        <Link href="/pilot/trips" className="text-sm font-semibold underline">Journey console</Link>
      </div>

      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">UNIT ECONOMICS</p>
      <h1 className="mt-3 max-w-4xl text-4xl font-black tracking-tight">Prove contribution margin before expansion.</h1>
      <p className="mt-4 max-w-3xl leading-7 text-[var(--ng-muted)]">
        Record observed variable costs, fee-test evidence and immutable 14-day economic snapshots. This console never changes booking totals or commercial policies automatically.
      </p>

      {!devAuth ? (
        <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">
          Production economics operations require managed authentication and an administrator role.
        </p>
      ) : null}

      <form onSubmit={load} className="mt-8 flex flex-wrap items-end gap-4 rounded-xl border border-[var(--ng-border)] bg-white p-5">
        <label className="min-w-64 flex-1 text-sm font-semibold">Administrator pilot subject
          <input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" />
        </label>
        <button disabled={loading || !devAuth} className="rounded-lg bg-black px-5 py-2.5 text-sm font-bold text-white disabled:opacity-50">
          {loading ? "Loading…" : "Load economics evidence"}
        </button>
      </form>

      {activation ? (
        <p className="mt-5 text-sm font-semibold">
          {activation.active && activation.corridor
            ? `Active corridor: ${activation.corridor.name} (${activation.corridor.code})`
            : "No active corridor. Cost and economic evidence cannot be attributed until one is activated."}
        </p>
      ) : null}

      <section className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Latest unit economics">
        <Metric label="Bookings" value={latest ? String(latest.booking_count) : "—"} />
        <Metric label="Platform revenue" value={latest ? money(latest.realized_platform_revenue_minor, latest.currency) : "—"} />
        <Metric label="Variable costs" value={latest ? money(latest.variable_cost_minor, latest.currency) : "—"} />
        <Metric label="Contribution margin" value={latest ? money(latest.contribution_margin_minor, latest.currency) : "—"} />
        <Metric label="Margin / booking" value={latest?.contribution_margin_per_booking_minor == null ? "—" : money(latest.contribution_margin_per_booking_minor, latest.currency)} />
        <Metric label="Payment cost" value={latest?.payment_cost_bps == null ? "—" : `${Math.round(latest.payment_cost_bps)} bps`} />
        <Metric label="Support / booking" value={latest?.support_minutes_per_booking == null ? "—" : `${latest.support_minutes_per_booking.toFixed(1)} min`} />
        <Metric label="Fee acceptance" value={latest?.fee_acceptance_rate == null ? "—" : `${Math.round(latest.fee_acceptance_rate * 100)}%`} />
      </section>

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <form onSubmit={recordCost} className="rounded-2xl border border-[var(--ng-border)] bg-white p-6">
          <h2 className="text-xl font-black">Record observed variable cost</h2>
          <p className="mt-2 text-sm text-[var(--ng-muted)]">Use evidence references, not payment credentials, private messages or secret material.</p>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <Select label="Resource" value={resourceType} onChange={setResourceType} options={["parking", "stay"]} />
            <Select label="Cost type" value={costType} onChange={setCostType} options={["payment_processing", "support", "verification", "host_acquisition", "traveller_acquisition", "refund_handling", "fraud", "chargeback", "other"]} />
            <Field label="Currency" value={currency} onChange={setCurrency} />
            <Field label="Amount (minor units)" value={amountMinor} onChange={setAmountMinor} />
            {costType === "support" ? <Field label="Support minutes" value={supportMinutes} onChange={setSupportMinutes} /> : null}
            <Field label="Evidence reference" value={costEvidenceRef} onChange={setCostEvidenceRef} />
          </div>
          <button disabled={!activation?.active || !devAuth || !costEvidenceRef} className="mt-5 rounded-lg bg-black px-5 py-2.5 text-sm font-bold text-white disabled:opacity-50">Record cost</button>
        </form>

        <form onSubmit={createSnapshot} className="rounded-2xl border border-[var(--ng-border)] bg-white p-6">
          <h2 className="text-xl font-black">Create immutable economic snapshot</h2>
          <p className="mt-2 text-sm text-[var(--ng-muted)]">Mark cost capture complete only after payment, support, verification, acquisition, refund, fraud and chargeback sources have been reviewed.</p>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <Select label="Resource" value={resourceType} onChange={setResourceType} options={["parking", "stay"]} />
            <Field label="Currency" value={currency} onChange={setCurrency} />
            <div className="sm:col-span-2"><Field label="Cost-capture review evidence" value={costCaptureRef} onChange={setCostCaptureRef} /></div>
          </div>
          <button disabled={!activation?.active || !devAuth} className="mt-5 rounded-lg bg-black px-5 py-2.5 text-sm font-bold text-white disabled:opacity-50">Create 14-day snapshot</button>
        </form>
      </div>

      {latest ? (
        <section className="mt-8 rounded-2xl border border-[var(--ng-border)] bg-white p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div><h2 className="text-xl font-black">Expansion economics gate</h2><p className="mt-1 text-sm text-[var(--ng-muted)]">Evidence digest {latest.evidence_sha256.slice(0, 12)}…</p></div>
            <span className="rounded-full border border-[var(--ng-border)] px-3 py-1 text-sm font-bold">{latest.economics_ready ? "PASS" : "BLOCKED"}</span>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {latest.blockers.map((blocker) => <span key={blocker} className="rounded-lg bg-[var(--ng-surface)] px-3 py-2 text-sm font-semibold">{blocker.replaceAll("_", " ")}</span>)}
            {!latest.blockers.length ? <span className="text-sm font-semibold">No economic blockers in this snapshot.</span> : null}
          </div>
        </section>
      ) : null}

      <section className="mt-8 rounded-2xl border border-[var(--ng-border)] bg-white p-6">
        <h2 className="text-xl font-black">Fee-validation experiments</h2>
        <p className="mt-2 text-sm text-[var(--ng-muted)]">Create and record observations through the economics API/runbook; experiments never rewrite commercial fee policy automatically.</p>
        <div className="mt-4 grid gap-3">
          {experiments.map((experiment) => (
            <article key={experiment.id} className="rounded-xl border border-[var(--ng-border)] p-4">
              <p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{experiment.resource_type} · {experiment.method} · {experiment.state}</p>
              <h3 className="mt-1 font-bold">{experiment.name}</h3>
              <p className="mt-1 text-sm text-[var(--ng-muted)]">{experiment.target_persona}</p>
            </article>
          ))}
          {!experiments.length ? <p className="text-sm text-[var(--ng-muted)]">No fee experiments loaded.</p> : null}
        </div>
      </section>

      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
    </main>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <article className="rounded-2xl border border-[var(--ng-border)] bg-white p-5"><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{label}</p><p className="mt-2 text-2xl font-black">{value}</p></article>;
}

function Field({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return <label className="text-sm font-semibold">{label}<input value={value} onChange={(event) => onChange(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>;
}

function Select({ label, value, onChange, options }: { label: string; value: string; onChange: (value: string) => void; options: string[] }) {
  return <label className="text-sm font-semibold">{label}<select value={value} onChange={(event) => onChange(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] bg-white px-3 py-2 font-normal">{options.map((option) => <option key={option}>{option}</option>)}</select></label>;
}

function money(value: number, currency: string) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency }).format(value / 100);
}
