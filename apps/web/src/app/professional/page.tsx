"use client";

import { Building2, CalendarRange, CircleDollarSign, Layers3, UsersRound, Warehouse } from "lucide-react";
import { useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Organization = { id: string; name: string; legal_name: string | null; state: string; my_role: string };
type Dashboard = { organization_id: string; property_count: number; active_inventory_units: number; future_confirmed_bookings: number; open_external_calendar_sources: number; imported_future_blocks: number; gross_booking_value_by_currency: Record<string, number>; supplier_net_by_currency: Record<string, number> };
type BillingProfile = { id: string; organization_id: string | null; state: string; price_minor: number; currency: string; next_invoice_at: string | null };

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
      const [orgs, profiles] = await Promise.all([api<Organization[]>("/v1/me/professional/organizations", {}, subject), api<BillingProfile[]>("/v1/me/billing/profiles", {}, subject)]);
      setOrganizations(orgs); setBilling(profiles.filter((item) => item.organization_id));
      const id = selected || orgs[0]?.id;
      if (id) { setSelected(id); setDashboard(await api<Dashboard>(`/v1/me/professional/organizations/${id}/dashboard`, {}, subject)); } else setDashboard(null);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Professional-host data unavailable."); }
  }

  async function loadSelected(id: string) {
    setSelected(id); setError(null);
    try { setDashboard(await api<Dashboard>(`/v1/me/professional/organizations/${id}/dashboard`, {}, subject)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Organization dashboard unavailable."); }
  }

  return (
    <div className="min-h-screen"><ScaleNav /><main id="main" className="ng-shell pb-24 pt-10 sm:pt-14">
      <section className="relative overflow-hidden rounded-[2.1rem] border border-[var(--ng-border)] bg-white/70 p-7 shadow-[var(--ng-shadow-sm)] backdrop-blur-xl sm:p-10"><div className="ng-ambient-blob -right-10 -top-16 h-64 w-64 bg-[rgba(24,127,145,.2)]" /><div className="relative grid gap-8 lg:grid-cols-[1fr_.6fr] lg:items-end"><div><span className="ng-kicker">Professional hosts</span><h1 className="ng-display mt-5 max-w-[15ch] text-4xl leading-[.95] sm:text-6xl">Run the operation without losing ownership truth.</h1><p className="mt-5 max-w-2xl leading-7 text-[var(--ng-muted)]">Teams, inventory, calendars and finance live inside one organization boundary while property ownership, supplier identity and payment truth remain authoritative.</p></div><div className="grid grid-cols-2 gap-3"><Mini icon={<Building2 />} text="Properties" /><Mini icon={<UsersRound />} text="Roles" /><Mini icon={<CalendarRange />} text="Calendars" /><Mini icon={<CircleDollarSign />} text="Finance" /></div></div></section>

      {devAuth ? <section className="ng-panel mt-6 flex flex-wrap items-end gap-4 p-5"><label className="min-w-64 flex-1 text-sm font-semibold">Host subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label><button className="ng-button" onClick={() => void load()}>Load workspace</button></section> : null}

      <section className="mt-8 grid gap-5 lg:grid-cols-[.65fr_1.35fr]">
        <aside className="ng-panel p-5"><div className="flex items-center justify-between"><h2 className="text-xl font-black">Organizations</h2><span className="ng-chip">{organizations.length}</span></div><div className="mt-4 grid gap-2">{organizations.map((item) => <button key={item.id} onClick={() => void loadSelected(item.id)} className={`rounded-[1.1rem] border p-4 text-left transition-all ${selected === item.id ? "border-[var(--ng-forest)] bg-[rgba(20,100,81,.07)] shadow-sm" : "border-[var(--ng-border)] bg-white/50 hover:-translate-y-0.5 hover:shadow-sm"}`}><div className="flex items-center justify-between gap-3"><strong>{item.name}</strong><span className="ng-chip">{item.state}</span></div><p className="mt-1 text-xs text-[var(--ng-muted)]">{item.my_role}{item.legal_name ? ` · ${item.legal_name}` : ""}</p></button>)}{!organizations.length ? <p className="rounded-[1rem] border border-dashed border-[var(--ng-border)] p-5 text-sm text-[var(--ng-muted)]">No organization loaded.</p> : null}</div></aside>

        <section className="ng-panel p-5 sm:p-6"><div className="flex items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Operating dashboard</span><h2 className="mt-1 text-2xl font-black tracking-[-.04em]">Current organization</h2></div><Layers3 className="text-[var(--ng-forest)]" /></div>{dashboard ? <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-3"><Metric icon={<Building2 />} label="Properties" value={dashboard.property_count} /><Metric icon={<Warehouse />} label="Active inventory" value={dashboard.active_inventory_units} /><Metric icon={<CalendarRange />} label="Future bookings" value={dashboard.future_confirmed_bookings} /><Metric icon={<CalendarRange />} label="Calendar sources" value={dashboard.open_external_calendar_sources} /><Metric icon={<Layers3 />} label="Imported blocks" value={dashboard.imported_future_blocks} /><Metric icon={<CircleDollarSign />} label="Currencies" value={Object.keys(dashboard.gross_booking_value_by_currency).length} /></div> : <div className="grid min-h-64 place-items-center text-center text-sm text-[var(--ng-muted)]">Select an organization to inspect operations.</div>}</section>
      </section>

      <section className="ng-dark-panel mt-8 rounded-[1.8rem] p-6 sm:p-8"><div className="grid gap-6 lg:grid-cols-[.55fr_1.45fr]"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-white/40">Subscription billing</span><h2 className="ng-display mt-2 text-3xl">Professional plan truth.</h2><p className="mt-3 text-sm leading-6 text-white/50">Billing is visible without mixing subscription state into marketplace settlement truth.</p></div><div className="grid gap-3">{billing.filter((item) => !selected || item.organization_id === selected).map((item) => <article key={item.id} className="rounded-[1.1rem] border border-white/10 bg-white/[.055] p-4"><div className="flex flex-wrap justify-between gap-3"><strong>{item.currency} {(item.price_minor / 100).toFixed(2)}</strong><span className="ng-chip ng-chip--dark">{item.state}</span></div><p className="mt-2 text-xs text-white/45">Next invoice {item.next_invoice_at ? new Date(item.next_invoice_at).toLocaleDateString() : "not scheduled"}</p></article>)}{!billing.length ? <p className="text-sm text-white/45">No professional billing profile loaded.</p> : null}</div></div></section>
      {error ? <p role="alert" className="mt-5 rounded-[1rem] border border-[var(--ng-danger)]/20 bg-white/80 p-4 font-semibold">{error}</p> : null}
    </main></div>
  );
}

function Mini({ icon, text }: { icon: React.ReactNode; text: string }) { return <div className="rounded-[1.1rem] border border-[var(--ng-border)] bg-white/55 p-4 shadow-sm backdrop-blur-xl"><span className="text-[var(--ng-forest)]">{icon}</span><p className="mt-2 text-xs font-extrabold">{text}</p></div>; }
function Metric({ icon, label, value }: { icon: React.ReactNode; label: string; value: number }) { return <div className="ng-metric-card"><span className="text-[var(--ng-forest)]">{icon}</span><strong>{value}</strong><span className="text-[10px] font-black uppercase tracking-[.12em] text-[var(--ng-subtle)]">{label}</span></div>; }
