"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useState } from "react";

import {
  api,
  CorridorItem,
  isPilotDevAuthEnabled,
  recordPilotEvent,
  Trip,
  Vehicle,
} from "@/lib/pilot-api";
import { PilotNav } from "@/components/pilot-nav";
import { journeyPlaces } from "@/components/journey-composer";

const subjectKey = "nomadgrid-pilot-subject";

export default function PilotTripsPage() {
  return <Suspense fallback={<div className="min-h-screen bg-[var(--ng-canvas)]" />}><PilotTripsContent /></Suspense>;
}

function PilotTripsContent() {
  const searchParams = useSearchParams();
  const initialOrigin = searchParams.get("from") ?? "bengaluru";
  const initialDestination = searchParams.get("to") ?? "goa";
  const [subject, setSubject] = useState("pilot-traveller");
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [vehicleId, setVehicleId] = useState("");
  const [name, setName] = useState(() => searchParams.get("name") ?? "Bengaluru to Goa");
  const [originPlace, setOriginPlace] = useState(initialOrigin);
  const [destinationPlace, setDestinationPlace] = useState(initialDestination);
  const [originLat, setOriginLat] = useState(() => searchParams.get("originLat") ?? "12.9716");
  const [originLon, setOriginLon] = useState(() => searchParams.get("originLon") ?? "77.5946");
  const [destinationLat, setDestinationLat] = useState(() => searchParams.get("destinationLat") ?? "15.4909");
  const [destinationLon, setDestinationLon] = useState(() => searchParams.get("destinationLon") ?? "73.8278");
  const [trip, setTrip] = useState<Trip | null>(null);
  const [items, setItems] = useState<CorridorItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  function selectPlace(kind: "origin" | "destination", key: string) {
    const place = journeyPlaces[key as keyof typeof journeyPlaces];
    if (!place) return;
    if (kind === "origin") {
      setOriginPlace(key);
      setOriginLat(String(place.lat));
      setOriginLon(String(place.lon));
    } else {
      setDestinationPlace(key);
      setDestinationLat(String(place.lat));
      setDestinationLon(String(place.lon));
    }
  }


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
    if (originLat === destinationLat && originLon === destinationLon) {
      setError("Choose a destination different from your starting point.");
      return;
    }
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
    <div className="min-h-screen">
    <PilotNav />
    <main id="main" className="ng-shell py-12 sm:py-16">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Link href="/pilot" className="text-sm font-semibold underline">Back to pilot</Link>
        <Link href="/pilot/ops" className="text-sm font-semibold underline">Concierge operations</Link>
      </div>
      <p className="ng-kicker mt-10">Journey console</p>
      <h1 className="ng-display mt-4 max-w-[17ch] text-4xl leading-none sm:text-6xl">Search useful supply along the route, not around a random pin.</h1>

      {!devAuth ? <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">Managed sign-in must be configured for production use.</p> : null}

      <section className="mt-8 grid gap-6 lg:grid-cols-[0.8fr_1.2fr]">
        <form onSubmit={createTrip} className="ng-panel p-6 shadow-[var(--ng-shadow-md)]">
          <h2 className="text-xl font-black">Create journey</h2>
          <button type="button" onClick={() => void loadVehicles()} className="ng-button-secondary mt-5 w-full">Use my measured vehicle</button>
          <label className="mt-5 block text-sm font-semibold">Vehicle<select value={vehicleId} onChange={(event) => setVehicleId(event.target.value)} className="ng-field mt-2 font-normal"><option value="">No vehicle</option>{vehicles.map((vehicle) => <option key={vehicle.id} value={vehicle.id}>{vehicle.nickname ?? vehicle.kind}</option>)}</select></label>
          <label className="mt-5 block text-sm font-semibold">Trip name<input value={name} onChange={(event) => setName(event.target.value)} className="ng-field mt-2 font-normal" /></label>
          <label className="mt-5 block text-sm font-semibold">Starting point<select value={originPlace} onChange={(event) => selectPlace("origin", event.target.value)} className="ng-field mt-2 font-normal">{Object.entries(journeyPlaces).map(([key, place]) => <option key={key} value={key}>{place.label}</option>)}</select></label>
          <label className="mt-5 block text-sm font-semibold">Destination<select value={destinationPlace} onChange={(event) => selectPlace("destination", event.target.value)} className="ng-field mt-2 font-normal">{Object.entries(journeyPlaces).map(([key, place]) => <option key={key} value={key}>{place.label}</option>)}</select></label>
          <details className="mt-5 rounded-xl border border-[var(--ng-border)] bg-[var(--ng-canvas)]/50 p-4 text-xs">
            <summary className="cursor-pointer font-extrabold text-[var(--ng-muted)]">Advanced pilot settings</summary>
            <label className="mt-4 block font-semibold">Development identity<input value={subject} onChange={(event) => setSubject(event.target.value)} className="ng-field mt-2 !min-h-10 font-normal" /></label>
            <div className="mt-4 grid grid-cols-2 gap-3"><label className="font-semibold">Origin latitude<input value={originLat} onChange={(event) => setOriginLat(event.target.value)} className="ng-field mt-2 !min-h-10 font-normal" /></label><label className="font-semibold">Origin longitude<input value={originLon} onChange={(event) => setOriginLon(event.target.value)} className="ng-field mt-2 !min-h-10 font-normal" /></label></div>
            <div className="mt-3 grid grid-cols-2 gap-3"><label className="font-semibold">Destination latitude<input value={destinationLat} onChange={(event) => setDestinationLat(event.target.value)} className="ng-field mt-2 !min-h-10 font-normal" /></label><label className="font-semibold">Destination longitude<input value={destinationLon} onChange={(event) => setDestinationLon(event.target.value)} className="ng-field mt-2 !min-h-10 font-normal" /></label></div>
          </details>
          <button disabled={loading || !devAuth} className="ng-button mt-6">{loading ? "Working…" : "Calculate pilot journey"}</button>
        </form>

        <div className="space-y-6">
          <section className="relative overflow-hidden rounded-[1.7rem] border border-white/10 bg-[var(--ng-forest-deep)] p-6 text-white shadow-[var(--ng-shadow-md)]" aria-label="Current journey">
            <h2 className="text-xl font-black">Current route snapshot</h2>
            {trip ? <><div className="ng-grid-pattern relative mt-5 h-48 overflow-hidden rounded-[1.2rem] bg-[#174a3e]"><svg className="absolute inset-0 h-full w-full" viewBox="0 0 600 180" fill="none" aria-hidden="true"><path d="M25 140 C155 120 120 45 260 75 C405 105 440 25 575 48" stroke="#ff7438" strokeOpacity=".18" strokeWidth="18"/><path className="ng-route-line" d="M25 140 C155 120 120 45 260 75 C405 105 440 25 575 48" stroke="#ff9b72" strokeWidth="5" strokeLinecap="round"/><circle cx="25" cy="140" r="7" fill="white"/><circle cx="575" cy="48" r="7" fill="white"/></svg></div><dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3"><div><dt className="text-xs text-white/45">Distance</dt><dd className="mt-1 font-bold">{(trip.route_distance_m / 1000).toFixed(1)} km</dd></div><div><dt className="text-xs text-white/45">Duration</dt><dd className="mt-1 font-bold">{Math.round(trip.route_duration_s / 60)} min</dd></div><div><dt className="text-xs text-white/45">Route revision</dt><dd className="mt-1 font-bold">{trip.route_revision}</dd></div></dl><button type="button" onClick={() => void searchCorridor()} className="mt-5 rounded-full bg-[var(--ng-accent)] px-5 py-3 text-sm font-bold text-white shadow-lg">Search within 5 km of route</button></> : <p className="mt-4 text-white/55">Create a journey to start corridor discovery.</p>}
          </section>

          <section aria-live="polite" aria-label="Corridor results" className="ng-panel p-6">
            <div className="flex items-center justify-between gap-4"><h2 className="text-xl font-black">Route corridor</h2><span className="text-sm text-[var(--ng-muted)]">{items.length} results</span></div>
            {items.length ? <div className="mt-4 grid gap-3">{items.map((item) => <article key={`${item.resource_type}-${item.resource_id}`} className="rounded-xl border border-[var(--ng-border)] p-4"><div className="flex items-start justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{item.resource_type.replaceAll("_", " ")} · {item.category}</p><h3 className="mt-1 font-black">{item.title}</h3></div><strong>{Math.round(item.route_distance_m)} m</strong></div><p className="mt-2 text-sm text-[var(--ng-muted)]">{item.explanation.join(" · ")}</p></article>)}</div> : <p className="mt-4 text-sm text-[var(--ng-muted)]">No route results loaded yet. Zero-result searches are recorded as a pilot stage-gate signal.</p>}
            {trip && items.length === 0 ? <button type="button" onClick={() => void openSearchGapCase()} className="mt-5 text-sm font-bold underline">Open a concierge search-gap case</button> : null}
          </section>
        </div>
      </section>
      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
    </main>
    </div>
  );
}
