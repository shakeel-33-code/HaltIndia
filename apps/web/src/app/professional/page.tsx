"use client";

import { useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Organization = {
  id: string;
  name: string;
  legal_name: string | null;
  state: string;
  my_role: string;
};

type Dashboard = {
  organization_id: string;
  property_count: number;
  active_inventory_units: number;
  future_confirmed_bookings: number;
  open_external_calendar_sources: number;
  imported_future_blocks: number;
  gross_booking_value_by_currency: Record<string, number>;
  supplier_net_by_currency: Record<string, number>;
};

type BillingProfile = {
  id: string;
  organization_id: string | null;
  state: string;
  price_minor: number;
  currency: string;
  next_invoice_at: string | null;
};

export default function ProfessionalPage() {
  const [subject, setSubject] = useState("professional-host");
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [selected, setSelected] = useState("");
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [billing, setBilling] = useState<BillingProfile[]>([]);
  const [error, setError] = useState<string | null>(null);
  const devAuth = isPilotDevAuthEnabled();

  async function load() {
    setError(null);
    try {
      const [orgs, profiles] = await Promise.all([
        api<Organization[]>("/v1/me/professional/organizations", {}, subject),
        api<BillingProfile[]>("/v1/me/billing/profiles", {}, subject),
      ]);
      setOrganizations(orgs);
      setBilling(profiles.filter((item) => item.organization_id));
      const id = selected || orgs[0]?.id;
      if (id) {
        setSelected(id);
        setDashboard(await api<Dashboard>(`/v1/me/professional/organizations/${id}/dashboard`, {}, subject));
      } else {
        setDashboard(null);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Professional-host data unavailable.");
    }
  }

  async function loadSelected(id: string) {
    setSelected(id);
    setError(null);
    try {
      setDashboard(await api<Dashboard>(`/v1/me/professional/organizations/${id}/dashboard`, {}, subject));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Organization dashboard unavailable.");
    }
  }

  return (
    <div className="min-h-screen">
      <ScaleNav />
      <main className="ng-shell py-10 sm:py-14">
        <p className="ng-kicker">Professional hosts</p>
        <h1 className="ng-display mt-4 max-w-[16ch] text-4xl leading-none sm:text-6xl">Operate teams, inventory, calendars and finance from one organization boundary.</h1>
        <p className="mt-5 max-w-3xl leading-7 text-[var(--ng-muted)]">Organization roles delegate operations without changing legal property ownership, supplier identity or payment truth.</p>

        <section className="ng-panel mt-8 flex flex-wrap items-end gap-4 p-5">
          <label className="min-w-64 flex-1 text-sm font-semibold">Host subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label>
          <button className="ng-button" disabled={!devAuth} onClick={() => void load()}>Load organizations</button>
        </section>

        <section className="mt-8 grid gap-4 lg:grid-cols-[.7fr_1.3fr]">
          <div className="ng-panel p-5">
            <h2 className="text-xl font-black">Organizations</h2>
            <div className="mt-4 grid gap-2">
              {organizations.map((item) => <button key={item.id} onClick={() => void loadSelected(item.id)} className="rounded-xl border border-[var(--ng-border)] p-4 text-left"><strong>{item.name}</strong><p className="mt-1 text-sm text-[var(--ng-muted)]">{item.my_role} · {item.state}</p></button>)}
              {!organizations.length ? <p className="text-sm text-[var(--ng-muted)]">No organization loaded.</p> : null}
            </div>
          </div>
          <div className="ng-panel p-5">
            <h2 className="text-xl font-black">Operating dashboard</h2>
            {dashboard ? <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3"><Metric label="Properties" value={dashboard.property_count} /><Metric label="Active inventory" value={dashboard.active_inventory_units} /><Metric label="Future bookings" value={dashboard.future_confirmed_bookings} /><Metric label="Calendar sources" value={dashboard.open_external_calendar_sources} /><Metric label="Imported blocks" value={dashboard.imported_future_blocks} /><Metric label="Currencies" value={Object.keys(dashboard.gross_booking_value_by_currency).length} /></div> : <p className="mt-4 text-sm text-[var(--ng-muted)]">Select an organization.</p>}
          </div>
        </section>

        <section className="ng-panel mt-8 p-6">
          <h2 className="text-xl font-black">Professional subscription billing</h2>
          <div className="mt-4 grid gap-3">
            {billing.filter((item) => !selected || item.organization_id === selected).map((item) => <article key={item.id} className="rounded-xl border border-[var(--ng-border)] p-4"><strong>{item.state}</strong><p className="mt-1 text-sm text-[var(--ng-muted)]">{item.currency} {(item.price_minor / 100).toFixed(2)} · next invoice {item.next_invoice_at ? new Date(item.next_invoice_at).toLocaleString() : "not scheduled"}</p></article>)}
            {!billing.length ? <p className="text-sm text-[var(--ng-muted)]">No professional billing profile loaded.</p> : null}
          </div>
        </section>
        {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return <div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{label}</p><p className="mt-1 text-2xl font-black">{value}</p></div>;
}
