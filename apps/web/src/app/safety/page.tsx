"use client";

import { FormEvent, useState } from "react";

import { ScaleNav } from "@/components/scale-nav";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type TrustedContact = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
};

type EmergencyContact = {
  id: string;
  country_code: string;
  region: string | null;
  service: string;
  contact_value: string;
  source_ref: string;
};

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
      const [trusted, directory] = await Promise.all([
        api<TrustedContact[]>("/v1/me/safety/trusted-contacts", {}, subject),
        api<EmergencyContact[]>("/v1/safety/emergency-contacts?country_code=IN"),
      ]);
      setContacts(trusted);
      setEmergency(directory);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Safety data unavailable.");
    }
  }

  async function addContact(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await api("/v1/me/safety/trusted-contacts", { method: "POST", body: JSON.stringify({ name, email: email || null }) }, subject);
      setName("");
      setEmail("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Trusted contact could not be saved.");
    }
  }

  return (
    <div className="min-h-screen">
      <ScaleNav />
      <main className="ng-shell py-10 sm:py-14">
        <p className="ng-kicker">Traveller safety</p>
        <h1 className="ng-display mt-4 max-w-[16ch] text-4xl leading-none sm:text-6xl">Trusted contacts, check-ins and incident context without covert tracking.</h1>
        <p className="mt-5 max-w-3xl leading-7 text-[var(--ng-muted)]">Location sharing is explicit and revocable. NomadGrid safety workflows support escalation but do not represent the platform as an emergency-dispatch service.</p>

        <section className="ng-panel mt-8 flex flex-wrap items-end gap-4 p-5">
          <label className="min-w-64 flex-1 text-sm font-semibold">Traveller subject<input className="ng-field mt-2 font-normal" value={subject} onChange={(event) => setSubject(event.target.value)} /></label>
          <button className="ng-button" disabled={!devAuth} onClick={() => void load()}>Load safety context</button>
        </section>

        <div className="mt-8 grid gap-6 lg:grid-cols-2">
          <section className="ng-panel p-6">
            <h2 className="text-xl font-black">Trusted contacts</h2>
            <form className="mt-4 grid gap-3" onSubmit={addContact}>
              <input className="ng-field" placeholder="Contact name" value={name} onChange={(event) => setName(event.target.value)} />
              <input className="ng-field" type="email" placeholder="Email" value={email} onChange={(event) => setEmail(event.target.value)} />
              <button className="ng-button" disabled={!devAuth || !name || !email}>Add trusted contact</button>
            </form>
            <div className="mt-5 grid gap-2">
              {contacts.map((item) => <article key={item.id} className="rounded-xl border border-[var(--ng-border)] p-4"><strong>{item.name}</strong><p className="mt-1 text-sm text-[var(--ng-muted)]">{item.email ?? item.phone}</p></article>)}
              {!contacts.length ? <p className="text-sm text-[var(--ng-muted)]">No trusted contacts loaded.</p> : null}
            </div>
          </section>

          <section className="ng-panel p-6">
            <h2 className="text-xl font-black">Reviewed emergency directory</h2>
            <p className="mt-2 text-sm text-[var(--ng-muted)]">These are external authority/service contacts sourced through the reviewed directory, not NomadGrid support.</p>
            <div className="mt-5 grid gap-2">
              {emergency.map((item) => <article key={item.id} className="rounded-xl border border-[var(--ng-border)] p-4"><div className="flex justify-between gap-4"><strong>{item.service}</strong><span className="font-black">{item.contact_value}</span></div><p className="mt-1 text-xs text-[var(--ng-muted)]">{item.region ?? item.country_code} · reviewed source recorded</p></article>)}
              {!emergency.length ? <p className="text-sm text-[var(--ng-muted)]">No current reviewed contacts loaded.</p> : null}
            </div>
          </section>
        </div>
        {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}
