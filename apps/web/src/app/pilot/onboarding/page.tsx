"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { api, isPilotDevAuthEnabled, recordPilotEvent } from "@/lib/pilot-api";

const subjectKey = "nomadgrid-pilot-subject";

export default function PilotOnboardingPage() {
  const [subject, setSubject] = useState("pilot-traveller");
  const [displayName, setDisplayName] = useState("Pilot Traveller");
  const [vehicleKind, setVehicleKind] = useState("car");
  const [nickname, setNickname] = useState("Road vehicle");
  const [height, setHeight] = useState("170");
  const [width, setWidth] = useState("180");
  const [length, setLength] = useState("440");
  const [weight, setWeight] = useState("1400");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  useEffect(() => {
    const saved = window.localStorage.getItem(subjectKey);
    if (saved) setSubject(saved);
    void recordPilotEvent("onboarding_started", "success", "pilot_onboarding");
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    setStatus(null);
    try {
      if (!devAuth) throw new Error("Managed sign-in must be configured before authenticated pilot onboarding.");
      window.localStorage.setItem(subjectKey, subject);
      await api("/v1/me/bootstrap", { method: "POST" }, subject);
      await api(
        "/v1/me/profile",
        {
          method: "PATCH",
          body: JSON.stringify({ display_name: displayName, locale: "en-IN" }),
        },
        subject,
      );
      await api(
        "/v1/me/vehicles",
        {
          method: "POST",
          body: JSON.stringify({
            kind: vehicleKind,
            nickname,
            height_cm: Number(height),
            width_cm: Number(width),
            length_cm: Number(length),
            weight_kg: Number(weight),
            registration_country: "IN",
          }),
        },
        subject,
      );
      await recordPilotEvent("onboarding_completed", "success", "pilot_onboarding");
      await recordPilotEvent("vehicle_completed", "success", "pilot_onboarding");
      setStatus("Profile and measured vehicle are ready for the pilot journey flow.");
    } catch (reason) {
      await recordPilotEvent("onboarding_completed", "error", "pilot_onboarding");
      setError(reason instanceof Error ? reason.message : "Onboarding failed.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-6 py-10">
      <Link href="/pilot" className="text-sm font-semibold underline">Back to pilot</Link>
      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">TRAVELLER ONBOARDING</p>
      <h1 className="mt-3 text-4xl font-black tracking-tight">Create the minimum trusted trip profile.</h1>
      <p className="mt-4 max-w-2xl leading-7 text-[var(--ng-muted)]">
        Pilot onboarding keeps the form narrow: an identifiable display name and measured vehicle dimensions needed for compatibility decisions.
      </p>

      {!devAuth ? (
        <div className="mt-8 rounded-xl border border-[var(--ng-gold)] bg-white p-5">
          <strong>Managed authentication required.</strong>
          <p className="mt-2 text-sm text-[var(--ng-muted)]">
            Development identity headers are disabled. Configure the reviewed OIDC web login before using this screen against production.
          </p>
        </div>
      ) : null}

      <form onSubmit={submit} className="mt-8 grid gap-5 rounded-2xl border border-[var(--ng-border)] bg-white p-6 sm:grid-cols-2">
        <label className="text-sm font-semibold">Pilot subject
          <input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required />
        </label>
        <label className="text-sm font-semibold">Display name
          <input value={displayName} onChange={(event) => setDisplayName(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required />
        </label>
        <label className="text-sm font-semibold">Vehicle type
          <select value={vehicleKind} onChange={(event) => setVehicleKind(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal">
            <option value="motorcycle">Motorcycle</option><option value="car">Car</option><option value="suv">SUV</option><option value="van">Van</option><option value="campervan">Campervan</option><option value="motorhome">Motorhome</option>
          </select>
        </label>
        <label className="text-sm font-semibold">Vehicle nickname
          <input value={nickname} onChange={(event) => setNickname(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" />
        </label>
        <label className="text-sm font-semibold">Height (cm)<input type="number" min="50" max="600" value={height} onChange={(event) => setHeight(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
        <label className="text-sm font-semibold">Width (cm)<input type="number" min="50" max="400" value={width} onChange={(event) => setWidth(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
        <label className="text-sm font-semibold">Length (cm)<input type="number" min="100" max="3000" value={length} onChange={(event) => setLength(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
        <label className="text-sm font-semibold">Weight (kg)<input type="number" min="20" max="50000" value={weight} onChange={(event) => setWeight(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
        <div className="sm:col-span-2 flex flex-wrap items-center gap-4">
          <button disabled={saving || !devAuth} className="rounded-lg bg-black px-5 py-3 text-sm font-bold text-white disabled:opacity-50">{saving ? "Saving…" : "Save pilot profile"}</button>
          <Link href="/pilot/trips" className="text-sm font-bold underline">Continue to journey console</Link>
        </div>
      </form>
      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
      {status ? <p role="status" className="mt-5 font-semibold text-[var(--ng-accent-strong)]">{status}</p> : null}
    </main>
  );
}
