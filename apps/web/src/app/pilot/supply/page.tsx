"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { api, isPilotDevAuthEnabled, recordPilotEvent } from "@/lib/pilot-api";

const subjectKey = "nomadgrid-pilot-subject";

type Property = { id: string; name: string; city: string; region: string };
type Listing = { id: string; title: string; state: string; verification_state: string };

export default function PilotSupplyPage() {
  const [subject, setSubject] = useState("pilot-host");
  const [propertyName, setPropertyName] = useState("Pilot anchor supply");
  const [address, setAddress] = useState("Pilot corridor address");
  const [city, setCity] = useState("Pilot city");
  const [region, setRegion] = useState("Pilot region");
  const [latitude, setLatitude] = useState("12.9716");
  const [longitude, setLongitude] = useState("77.5946");
  const [title, setTitle] = useState("Verified pilot parking");
  const [property, setProperty] = useState<Property | null>(null);
  const [listing, setListing] = useState<Listing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  useEffect(() => {
    const saved = window.localStorage.getItem(subjectKey);
    if (saved) setSubject(saved);
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    setStatus(null);
    try {
      if (!devAuth) throw new Error("Managed sign-in is required for production supply onboarding.");
      window.localStorage.setItem(subjectKey, subject);
      await api("/v1/me/bootstrap", { method: "POST" }, subject);
      await api(
        "/v1/me/roles",
        { method: "POST", body: JSON.stringify({ role: "host" }) },
        subject,
      );
      const createdProperty = await api<Property>(
        "/v1/me/properties",
        {
          method: "POST",
          body: JSON.stringify({
            name: propertyName,
            property_type: "parking_facility",
            address_line1: address,
            city,
            region,
            country_code: "IN",
            latitude: Number(latitude),
            longitude: Number(longitude),
            timezone: "Asia/Kolkata",
          }),
        },
        subject,
      );
      setProperty(createdProperty);
      const createdListing = await api<Listing>(
        `/v1/me/properties/${createdProperty.id}/listings`,
        {
          method: "POST",
          body: JSON.stringify({
            title,
            description: "Concierge-onboarded anchor parking supply for corridor validation.",
            parking_type: "open_lot",
            paved: true,
            lighting: true,
            access_24h: true,
          }),
        },
        subject,
      );
      setListing(createdListing);
      await api(`/v1/me/listings/${createdListing.id}/submit`, { method: "POST" }, subject);
      setStatus("Anchor supply submitted for reviewer verification. It is not public until approved and published.");
      await recordPilotEvent("onboarding_completed", "success", "pilot_supply");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Supply onboarding failed.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Link href="/pilot" className="text-sm font-semibold underline">Back to pilot</Link>
        <Link href="/pilot/ops" className="text-sm font-semibold underline">Concierge operations</Link>
      </div>
      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">ANCHOR SUPPLY</p>
      <h1 className="mt-3 text-4xl font-black tracking-tight">Manually onboard verified supply before chasing geography.</h1>
      <p className="mt-4 max-w-3xl leading-7 text-[var(--ng-muted)]">
        This pilot form creates a host property and a draft parking listing, then submits it into the existing verification workflow. It deliberately does not bypass trust review or auto-publish inventory.
      </p>

      {!devAuth ? <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">Production supply onboarding requires managed authentication.</p> : null}

      <form onSubmit={submit} className="mt-8 grid gap-5 rounded-2xl border border-[var(--ng-border)] bg-white p-6 sm:grid-cols-2">
        <label className="text-sm font-semibold">Host pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <label className="text-sm font-semibold">Property name<input value={propertyName} onChange={(event) => setPropertyName(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <label className="sm:col-span-2 text-sm font-semibold">Address<input value={address} onChange={(event) => setAddress(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <label className="text-sm font-semibold">City<input value={city} onChange={(event) => setCity(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <label className="text-sm font-semibold">Region<input value={region} onChange={(event) => setRegion(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <label className="text-sm font-semibold">Latitude<input value={latitude} onChange={(event) => setLatitude(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <label className="text-sm font-semibold">Longitude<input value={longitude} onChange={(event) => setLongitude(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <label className="sm:col-span-2 text-sm font-semibold">Parking listing title<input value={title} onChange={(event) => setTitle(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" required /></label>
        <div className="sm:col-span-2"><button disabled={saving || !devAuth} className="rounded-lg bg-black px-5 py-3 text-sm font-bold text-white disabled:opacity-50">{saving ? "Submitting…" : "Create and submit anchor supply"}</button></div>
      </form>
      {property ? <p className="mt-5 text-sm">Property created: <strong>{property.name}</strong> · {property.city}, {property.region}</p> : null}
      {listing ? <p className="mt-2 text-sm">Listing: <strong>{listing.title}</strong> · {listing.state} / {listing.verification_state}</p> : null}
      {status ? <p role="status" className="mt-5 font-semibold text-[var(--ng-accent-strong)]">{status}</p> : null}
      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
    </main>
  );
}
