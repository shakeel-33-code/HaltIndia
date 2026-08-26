"use client";

import { CalendarClock, CheckCircle2, Crown, RefreshCw, Route, ShieldCheck, Sparkles } from "lucide-react";
import { useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { TiltCard } from "@/components/tilt-card";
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
      <main id="main" className="ng-shell pb-24 pt-10 sm:pt-14">
        <section className="ng-dark-panel relative overflow-hidden rounded-[2.2rem] p-7 sm:p-10 lg:p-12">
          <div className="ng-orbit-grid absolute inset-0 opacity-70" />
          <div className="absolute -right-20 -top-20 h-72 w-72 rounded-full bg-[rgba(255,112,64,.12)] blur-3xl" />
          <div className="relative grid gap-10 lg:grid-cols-[1fr_.72fr] lg:items-end">
            <div><span className="ng-kicker !text-[#ff9b72]">Traveller membership</span><h1 className="ng-display mt-5 max-w-[13ch] text-4xl leading-[.94] sm:text-6xl">More useful journeys, not another loyalty badge.</h1><p className="mt-5 max-w-2xl leading-7 text-white/58">Membership entitlements are explicit, snapshotted when sold and connected to the travel lifecycle. Renewal remains tied to verified payment truth.</p></div>
            <div className="grid grid-cols-2 gap-3"><Benefit icon={<Route size={17} />} title="Offline tools" /><Benefit icon={<ShieldCheck size={17} />} title="Protection access" /><Benefit icon={<Sparkles size={17} />} title="Premium utility" /><Benefit icon={<RefreshCw size={17} />} title="Renewal control" /></div>
          </div>
        </section>

        {devAuth ? <section className="ng-panel mt-6 flex flex-wrap items-end gap-4 p-5"><label className="min-w-64 flex-1 text-sm font-semibold">Traveller subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label><button className="ng-button" onClick={() => void load()}>Load membership</button></section> : null}

        <section className="mt-10">
          <div className="flex flex-wrap items-end justify-between gap-4"><div><span className="ng-kicker">Plans</span><h2 className="ng-display mt-3 text-3xl sm:text-4xl">Choose the utility you need.</h2></div><span className="ng-chip">{plans.length} active plans</span></div>
          <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {plans.map((plan, index) => (
              <TiltCard key={plan.id} className="group rounded-[1.7rem]" intensity={5}>
                <article className="ng-card-3d relative min-h-72 overflow-hidden rounded-[1.7rem] border border-[var(--ng-border)] bg-white/80 p-6 shadow-[var(--ng-shadow-sm)] backdrop-blur-xl">
                  <div className="absolute -right-16 -top-16 h-48 w-48 rounded-full bg-[rgba(255,112,64,.1)] blur-3xl" />
                  <div className="relative flex items-center justify-between [transform:translateZ(28px)]"><span className="grid h-11 w-11 place-items-center rounded-2xl bg-[var(--ng-forest-deep)] text-white"><Crown size={19} /></span><span className="ng-chip">{plan.period_days} days</span></div>
                  <div className="relative mt-10 [transform:translateZ(24px)]"><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Plan 0{index + 1}</span><h3 className="mt-2 text-2xl font-black tracking-[-.045em]">{plan.name}</h3><p className="mt-3 min-h-12 text-sm leading-6 text-[var(--ng-muted)]">{plan.description ?? "Traveller membership"}</p><p className="ng-display mt-7 text-3xl">{plan.currency} {(plan.price_minor / 100).toFixed(2)}</p></div>
                </article>
              </TiltCard>
            ))}
            {!plans.length ? <div className="ng-panel col-span-full grid min-h-52 place-items-center p-8 text-center"><div><Sparkles className="mx-auto text-[var(--ng-forest)]" /><p className="mt-3 text-sm text-[var(--ng-muted)]">Load membership data to see active plans.</p></div></div> : null}
          </div>
        </section>

        <section className="mt-10 grid gap-5 lg:grid-cols-[1.05fr_.95fr]">
          <article className="ng-panel p-6 sm:p-7"><div className="flex flex-wrap items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Current membership</span><h2 className="mt-2 text-2xl font-black tracking-[-.04em]">{membership ? membership.plan_name : "No active membership loaded"}</h2></div>{membership?.state === "active" && !profiles.some((item) => item.subject_type === "traveller_membership") ? <button className="ng-button" onClick={() => void enableRenewal()}>Enable renewal invoices</button> : null}</div>{membership ? <div className="mt-7 grid gap-3 sm:grid-cols-3"><Fact label="State" value={membership.state} icon={<CheckCircle2 size={16} />} /><Fact label="Period end" value={membership.current_period_end ? new Date(membership.current_period_end).toLocaleDateString() : "—"} icon={<CalendarClock size={16} />} /><Fact label="Entitlements" value={String(Object.keys(membership.entitlements).length)} icon={<Sparkles size={16} />} /></div> : <p className="mt-5 text-sm text-[var(--ng-muted)]">Load your membership to see current entitlements.</p>}</article>
          <article className="ng-panel p-6 sm:p-7"><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Billing truth</span><h2 className="mt-2 text-2xl font-black tracking-[-.04em]">Renewal profiles</h2><div className="mt-5 grid gap-3">{profiles.map((profile) => <div key={profile.id} className="rounded-[1.1rem] border border-[var(--ng-border)] bg-white/55 p-4"><div className="flex justify-between gap-3"><strong className="text-sm">{profile.subject_type.replaceAll("_", " ")}</strong><span className="ng-chip">{profile.state}</span></div><p className="mt-2 text-xs leading-5 text-[var(--ng-muted)]">{profile.currency} {(profile.price_minor / 100).toFixed(2)} · next invoice {profile.next_invoice_at ? new Date(profile.next_invoice_at).toLocaleDateString() : "not scheduled"}</p></div>)}{!profiles.length ? <p className="text-sm text-[var(--ng-muted)]">No recurring billing profile loaded.</p> : null}</div></article>
        </section>
        {error ? <p role="alert" className="mt-5 rounded-[1rem] border border-[var(--ng-danger)]/20 bg-white/80 p-4 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}

function Benefit({ icon, title }: { icon: React.ReactNode; title: string }) {
  return <div className="rounded-[1.2rem] border border-white/10 bg-white/[.055] p-4 backdrop-blur-xl"><span className="text-[#ff9b72]">{icon}</span><p className="mt-3 text-xs font-extrabold text-white/72">{title}</p></div>;
}

function Fact({ label, value, icon }: { label: string; value: string; icon: React.ReactNode }) {
  return <div className="ng-metric-card !min-h-28"><span className="text-[var(--ng-forest)]">{icon}</span><strong className="!text-lg">{value}</strong><span className="text-[10px] font-black uppercase tracking-[.12em] text-[var(--ng-subtle)]">{label}</span></div>;
}
