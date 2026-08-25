"use client";

import { FormEvent, useState } from "react";
import { HeartHandshake, MapPinCheck, PhoneCall, ShieldCheck, UserRoundPlus } from "lucide-react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type TrustedContact = { id: string; name: string; email: string | null; phone: string | null };
type EmergencyContact = { id: string; country_code: string; region: string | null; service: string; contact_value: string; source_ref: string };

export default function SafetyPage() {
  const [subject, setSubject] = useState("traveller");
  const [contacts, setContacts] = useState<TrustedContact[]>([]);
  const [emergency, setEmergency] = useState<EmergencyContact[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const devAuth = isPilotDevAuthEnabled();

  async function load() {
    setError(null);
    try {
      const [trusted, directory] = await Promise.all([api<TrustedContact[]>("/v1/me/safety/trusted-contacts", {}, subject), api<EmergencyContact[]>("/v1/safety/emergency-contacts?country_code=IN")]);
      setContacts(trusted); setEmergency(directory);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Safety data unavailable."); }
  }

  async function addContact(event: FormEvent) {
    event.preventDefault(); setError(null);
    try { await api("/v1/me/safety/trusted-contacts", { method: "POST", body: JSON.stringify({ name, email: email || null }) }, subject); setName(""); setEmail(""); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Trusted contact could not be saved."); }
  }

  return (
    <div className="min-h-screen"><ScaleNav /><main id="main" className="ng-shell pb-24 pt-10 sm:pt-14">
      <section className="ng-dark-panel relative overflow-hidden rounded-[2.15rem] p-7 sm:p-10"><div className="ng-orbit-grid absolute inset-0 opacity-55" /><div className="relative grid gap-9 lg:grid-cols-[1fr_.75fr] lg:items-end"><div><span className="ng-kicker !text-[#ff9b72]">Traveller safety</span><h1 className="ng-display mt-5 max-w-[14ch] text-4xl leading-[.94] sm:text-6xl">Safety context without covert tracking.</h1><p className="mt-5 max-w-2xl leading-7 text-white/58">Trusted contacts, explicit location sharing, check-ins and reviewed emergency context are visible and revocable. NomadGrid supports escalation; it does not impersonate emergency dispatch.</p></div><div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-1 xl:grid-cols-3"><SafetyPill icon={<HeartHandshake />} label="Trusted people" /><SafetyPill icon={<MapPinCheck />} label="Explicit sharing" /><SafetyPill icon={<PhoneCall />} label="Reviewed directory" /></div></div></section>

      {devAuth ? <section className="ng-panel mt-6 flex flex-wrap items-end gap-4 p-5"><label className="min-w-64 flex-1 text-sm font-semibold">Traveller subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label><button className="ng-button" onClick={() => void load()}>Load safety context</button></section> : null}

      <div className="mt-8 grid gap-6 lg:grid-cols-[.92fr_1.08fr]">
        <section className="ng-panel overflow-hidden p-6"><div className="flex items-start justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Your circle</span><h2 className="mt-1 text-2xl font-black tracking-[-.04em]">Trusted contacts</h2></div><span className="grid h-11 w-11 place-items-center rounded-2xl bg-[rgba(20,100,81,.08)] text-[var(--ng-forest)]"><UserRoundPlus size={19} /></span></div><form className="mt-6 grid gap-3" onSubmit={addContact}><label className="ng-label">Contact name<input className="ng-field" placeholder="Name" value={name} onChange={(event) => setName(event.target.value)} /></label><label className="ng-label">Email<input className="ng-field" type="email" placeholder="name@example.com" value={email} onChange={(event) => setEmail(event.target.value)} /></label><button className="ng-button mt-1" disabled={!devAuth || !name || !email}>Add trusted contact</button></form><div className="mt-6 grid gap-2">{contacts.map((item) => <article key={item.id} className="group rounded-[1.1rem] border border-[var(--ng-border)] bg-white/55 p-4 transition-transform hover:-translate-y-0.5"><div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-full bg-[var(--ng-forest-deep)] text-xs font-black text-white">{item.name.slice(0, 1).toUpperCase()}</span><div><strong>{item.name}</strong><p className="mt-0.5 text-xs text-[var(--ng-muted)]">{item.email ?? item.phone}</p></div></div></article>)}{!contacts.length ? <p className="rounded-[1rem] border border-dashed border-[var(--ng-border)] p-5 text-sm text-[var(--ng-muted)]">No trusted contacts loaded.</p> : null}</div></section>

        <section className="ng-panel p-6"><div className="flex items-start justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">External authorities</span><h2 className="mt-1 text-2xl font-black tracking-[-.04em]">Reviewed emergency directory</h2></div><ShieldCheck className="text-[var(--ng-forest)]" /></div><p className="mt-3 max-w-xl text-sm leading-6 text-[var(--ng-muted)]">These are reviewed external authority/service contacts. They are not NomadGrid support and are intentionally presented separately.</p><div className="mt-6 grid gap-3">{emergency.map((item) => <article key={item.id} className="rounded-[1.15rem] border border-[var(--ng-border)] bg-white/55 p-4"><div className="flex items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.12em] text-[var(--ng-subtle)]">{item.region ?? item.country_code}</span><strong className="mt-1 block">{item.service}</strong></div><span className="rounded-full bg-[var(--ng-forest-deep)] px-4 py-2 text-sm font-black text-white">{item.contact_value}</span></div><p className="mt-3 text-[10px] text-[var(--ng-muted)]">Reviewed source reference recorded</p></article>)}{!emergency.length ? <p className="rounded-[1rem] border border-dashed border-[var(--ng-border)] p-5 text-sm text-[var(--ng-muted)]">No current reviewed contacts loaded.</p> : null}</div></section>
      </div>
      {error ? <p role="alert" className="mt-5 rounded-[1rem] border border-[var(--ng-danger)]/20 bg-white/80 p-4 font-semibold">{error}</p> : null}
    </main></div>
  );
}

function SafetyPill({ icon, label }: { icon: React.ReactNode; label: string }) { return <div className="rounded-[1.1rem] border border-white/10 bg-white/[.055] p-4 backdrop-blur-xl"><span className="text-[#ff9b72]">{icon}</span><p className="mt-2 text-xs font-extrabold text-white/70">{label}</p></div>; }
