"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import {
  api,
  CorridorItem,
  isPilotDevAuthEnabled,
  recordPilotEvent,
  Trip,
  Vehicle,
} from "@/lib/pilot-api";

const subjectKey = "nomadgrid-pilot-subject";

export default function PilotTripsPage() {
  const [subject, setSubject] = useState("pilot-traveller");
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [vehicleId, setVehicleId] = useState("");
  const [name, setName] = useState("Pilot corridor journey");
  const [originLat, setOriginLat] = useState("12.9716");
  const [originLon, setOriginLon] = useState("77.5946");
  const [destinationLat, setDestinationLat] = useState("13.0827");
  const [destinationLon, setDestinationLon] = useState("77.5890");
  const [trip, setTrip] = useState<Trip | null>(null);
  const [items, setItems] = useState<CorridorItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  useEffect(() => {
    const saved = window.localStorage.getItem(subjectKey);
    if (saved) setSubject(saved);
  }, []);

  async function loadVehicles() {
    setError(null);
    try {
      const result = await api<Vehicle[]>("/v1/me/vehicles", {}, subject);
      setVehicles(result);
      if (result[0]) setVehicleId(result[0].id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load vehicles.");
    }
  }

  async function createTrip(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      window.localStorage.setItem(subjectKey, subject);
      const created = await api<Trip>(
        "/v1/me/journeys/trips",
        {
          method: "POST",
          body: JSON.stringify({
            name,
            origin: { latitude: Number(originLat), longitude: Number(originLon) },
            destination: { latitude: Number(destinationLat), longitude: Number(destinationLon) },
            vehicle_id: vehicleId || null,
          }),
        },
        subject,
      );
      setTrip(created);
      setItems([]);
      await recordPilotEvent("trip_created", "success", "pilot_trips");
    } catch (reason) {
      await recordPilotEvent("trip_created", "error", "pilot_trips");
      setError(reason instanceof Error ? reason.message : "Trip creation failed.");
    } finally {
      setLoading(false);
    }
  }

  async function searchCorridor() {
    if (!trip) return;
    setLoading(true);
    setError(null);
    const started = performance.now();
    try {
      const response = await api<{ items: CorridorItem[] }>(
        `/v1/me/journeys/trips/${trip.id}/corridor?max_detour_m=5000`,
        {},
        subject,
      );
      setItems(response.items);
      await recordPilotEvent(
        "corridor_search_completed",
        response.items.length ? "results" : "zero_results",
        "pilot_trips",
        Math.round(performance.now() - started),
      );
    } catch (reason) {
      await recordPilotEvent(
        "corridor_search_completed",
        "error",
        "pilot_trips",
        Math.round(performance.now() - started),
      );
      setError(reason instanceof Error ? reason.message : "Corridor search failed.");
    } finally {
      setLoading(false);
    }
  }

  async function openSearchGapCase() {
    if (!trip) return;
    setError(null);
    try {
      await api(
        "/v1/me/pilot/cases",
        {
          method: "POST",
          body: JSON.stringify({
            case_type: "search_gap",
            severity: "medium",
            resource_type: "journey_trip",
            resource_id: trip.id,
            summary: "Pilot traveller could not find sufficient useful supply within the 5 km route corridor.",
          }),
        },
        subject,
      );
      await recordPilotEvent("support_opened", "success", "pilot_trips");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not open concierge case.");
    }
  }

  return (
    <main className="mx-auto max-w-7xl px-6 py-10 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Link href="/pilot" className="text-sm font-semibold underline">Back to pilot</Link>
        <Link href="/pilot/ops" className="text-sm font-semibold underline">Concierge operations</Link>
      </div>
      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">JOURNEY CONSOLE</p>
      <h1 className="mt-3 max-w-4xl text-4xl font-black tracking-tight">Search useful supply along the route, not around a random pin.</h1>

      {!devAuth ? <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">Managed sign-in must be configured for production use.</p> : null}

      <section className="mt-8 grid gap-6 lg:grid-cols-[0.8fr_1.2fr]">
        <form onSubmit={createTrip} className="rounded-2xl border border-[var(--ng-border)] bg-white p-6">
          <h2 className="text-xl font-black">Create journey</h2>
          <label className="mt-5 block text-sm font-semibold">Pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
          <button type="button" onClick={() => void loadVehicles()} className="mt-3 text-sm font-bold underline">Load measured vehicles</button>
          <label className="mt-5 block text-sm font-semibold">Vehicle<select value={vehicleId} onChange={(event) => setVehicleId(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal"><option value="">No vehicle</option>{vehicles.map((vehicle) => <option key={vehicle.id} value={vehicle.id}>{vehicle.nickname ?? vehicle.kind}</option>)}</select></label>
          <label className="mt-5 block text-sm font-semibold">Trip name<input value={name} onChange={(event) => setName(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
          <div className="mt-5 grid grid-cols-2 gap-3"><label className="text-sm font-semibold">Origin latitude<input value={originLat} onChange={(event) => setOriginLat(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label><label className="text-sm font-semibold">Origin longitude<input value={originLon} onChange={(event) => setOriginLon(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label></div>
          <div className="mt-3 grid grid-cols-2 gap-3"><label className="text-sm font-semibold">Destination latitude<input value={destinationLat} onChange={(event) => setDestinationLat(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label><label className="text-sm font-semibold">Destination longitude<input value={destinationLon} onChange={(event) => setDestinationLon(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label></div>
          <button disabled={loading || !devAuth} className="mt-6 rounded-lg bg-black px-5 py-3 text-sm font-bold text-white disabled:opacity-50">{loading ? "Working…" : "Calculate pilot journey"}</button>
        </form>

        <div className="space-y-6">
          <section className="rounded-2xl border border-[var(--ng-border)] bg-white p-6" aria-label="Current journey">
            <h2 className="text-xl font-black">Current route snapshot</h2>
            {trip ? <><dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3"><div><dt className="font-semibold">Distance</dt><dd>{(trip.route_distance_m / 1000).toFixed(1)} km</dd></div><div><dt className="font-semibold">Duration</dt><dd>{Math.round(trip.route_duration_s / 60)} min</dd></div><div><dt className="font-semibold">Revision</dt><dd>{trip.route_revision}</dd></div></dl><button type="button" onClick={() => void searchCorridor()} className="mt-5 rounded-lg bg-[var(--ng-accent-strong)] px-5 py-3 text-sm font-bold text-white">Search within 5 km of route</button></> : <p className="mt-4 text-[var(--ng-muted)]">Create a journey to start corridor discovery.</p>}
          </section>

          <section aria-live="polite" aria-label="Corridor results" className="rounded-2xl border border-[var(--ng-border)] bg-white p-6">
            <div className="flex items-center justify-between gap-4"><h2 className="text-xl font-black">Route corridor</h2><span className="text-sm text-[var(--ng-muted)]">{items.length} results</span></div>
            {items.length ? <div className="mt-4 grid gap-3">{items.map((item) => <article key={`${item.resource_type}-${item.resource_id}`} className="rounded-xl border border-[var(--ng-border)] p-4"><div className="flex items-start justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{item.resource_type.replaceAll("_", " ")} · {item.category}</p><h3 className="mt-1 font-black">{item.title}</h3></div><strong>{Math.round(item.route_distance_m)} m</strong></div><p className="mt-2 text-sm text-[var(--ng-muted)]">{item.explanation.join(" · ")}</p></article>)}</div> : <p className="mt-4 text-sm text-[var(--ng-muted)]">No route results loaded yet. Zero-result searches are recorded as a pilot stage-gate signal.</p>}
            {trip && items.length === 0 ? <button type="button" onClick={() => void openSearchGapCase()} className="mt-5 text-sm font-bold underline">Open a concierge search-gap case</button> : null}
          </section>
        </div>
      </section>
      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
    </main>
  );
}
