"use client";

import { useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Plan = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  price_minor: number;
  currency: string;
  period_days: number;
};

type Membership = {
  id: string;
  plan_code: string;
  plan_name: string;
  state: string;
  current_period_end: string | null;
  entitlements: Record<string, unknown>;
} | null;

type BillingProfile = {
  id: string;
  subject_type: string;
  state: string;
  price_minor: number;
  currency: string;
  current_period_end: string | null;
  next_invoice_at: string | null;
};

export default function MembershipPage() {
  const [subject, setSubject] = useState("traveller");
  const [plans, setPlans] = useState<Plan[]>([]);
  const [membership, setMembership] = useState<Membership>(null);
  const [profiles, setProfiles] = useState<BillingProfile[]>([]);
  const [error, setError] = useState<string | null>(null);
  const devAuth = isPilotDevAuthEnabled();

  async function load() {
    setError(null);
    try {
      const [planData, status, billing] = await Promise.all([
        api<Plan[]>("/v1/membership/plans"),
        api<Membership>("/v1/me/membership/status", {}, subject),
        api<BillingProfile[]>("/v1/me/billing/profiles", {}, subject),
      ]);
      setPlans(planData);
      setMembership(status);
      setProfiles(billing);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Membership data unavailable.");
    }
  }

  async function enableRenewal() {
    setError(null);
    try {
      await api("/v1/me/billing/membership/enable-renewal", { method: "POST" }, subject);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Renewal setup failed.");
    }
  }

  return (
    <div className="min-h-screen">
      <ScaleNav />
      <main className="ng-shell py-10 sm:py-14">
        <p className="ng-kicker">Traveller membership</p>
        <h1 className="ng-display mt-4 max-w-[15ch] text-4xl leading-none sm:text-6xl">Membership benefits with explicit billing truth.</h1>
        <p className="mt-5 max-w-3xl leading-7 text-[var(--ng-muted)]">Membership entitlements are snapshotted when sold. Renewal invoices require provider-verified captured payment; this UI does not imply automatic debits.</p>

        <section className="ng-panel mt-8 flex flex-wrap items-end gap-4 p-5">
          <label className="min-w-64 flex-1 text-sm font-semibold">Traveller subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label>
          <button className="ng-button" disabled={!devAuth} onClick={() => void load()}>Load membership</button>
        </section>

        <section className="mt-8 grid gap-4 md:grid-cols-3">
          {plans.map((plan) => (
            <article key={plan.id} className="ng-panel p-5">
              <p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{plan.period_days}-day plan</p>
              <h2 className="mt-2 text-xl font-black">{plan.name}</h2>
              <p className="mt-3 text-sm text-[var(--ng-muted)]">{plan.description ?? "Traveller membership"}</p>
              <p className="mt-5 text-2xl font-bold">{plan.currency} {(plan.price_minor / 100).toFixed(2)}</p>
            </article>
          ))}
          {!plans.length ? <p className="text-sm text-[var(--ng-muted)]">Load to see active plans.</p> : null}
        </section>

        <section className="ng-panel mt-8 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">Current membership</p><h2 className="mt-1 text-2xl font-black">{membership ? membership.plan_name : "No active membership loaded"}</h2></div>
            {membership?.state === "active" && !profiles.some((item) => item.subject_type === "traveller_membership") ? <button className="ng-button" onClick={() => void enableRenewal()}>Enable renewal invoices</button> : null}
          </div>
          {membership ? <div className="mt-5 grid gap-3 sm:grid-cols-3"><Fact label="State" value={membership.state} /><Fact label="Period end" value={membership.current_period_end ? new Date(membership.current_period_end).toLocaleString() : "—"} /><Fact label="Entitlements" value={String(Object.keys(membership.entitlements).length)} /></div> : null}
        </section>

        <section className="ng-panel mt-8 p-6">
          <h2 className="text-xl font-black">Billing profiles</h2>
          <div className="mt-4 grid gap-3">
            {profiles.map((profile) => <article key={profile.id} className="rounded-xl border border-[var(--ng-border)] p-4"><div className="flex flex-wrap justify-between gap-4"><strong>{profile.subject_type.replaceAll("_", " ")}</strong><span>{profile.state}</span></div><p className="mt-2 text-sm text-[var(--ng-muted)]">{profile.currency} {(profile.price_minor / 100).toFixed(2)} · next invoice {profile.next_invoice_at ? new Date(profile.next_invoice_at).toLocaleString() : "not scheduled"}</p></article>)}
            {!profiles.length ? <p className="text-sm text-[var(--ng-muted)]">No recurring billing profile loaded.</p> : null}
          </div>
        </section>
        {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return <div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{label}</p><p className="mt-1 font-semibold">{value}</p></div>;
}
