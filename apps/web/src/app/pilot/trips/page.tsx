"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, CarFront, CheckCircle2, Compass, MapPin, Navigation, Route, ShieldCheck, Sparkles, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useState } from "react";

import { journeyPlaces } from "@/components/journey-composer";
import { SiteHeader } from "@/components/site-header";
import { TiltCard } from "@/components/tilt-card";
import { api, CorridorItem, isPilotDevAuthEnabled, recordPilotEvent, Trip, Vehicle } from "@/lib/pilot-api";

const subjectKey = "nomadgrid-pilot-subject";

export default function PilotTripsPage() {
  return <Suspense fallback={<div className="ng-page-skeleton min-h-screen" />}><PilotTripsContent /></Suspense>;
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
    if (kind === "origin") { setOriginPlace(key); setOriginLat(String(place.lat)); setOriginLon(String(place.lon)); }
    else { setDestinationPlace(key); setDestinationLat(String(place.lat)); setDestinationLon(String(place.lon)); }
  }

  async function loadVehicles() {
    setError(null);
    try {
      const result = await api<Vehicle[]>("/v1/me/vehicles", {}, subject);
      setVehicles(result);
      if (result[0]) setVehicleId(result[0].id);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to load vehicles."); }
  }

  async function createTrip(event: FormEvent) {
    event.preventDefault();
    if (originLat === destinationLat && originLon === destinationLon) { setError("Choose a destination different from your starting point."); return; }
    setLoading(true); setError(null);
    try {
      window.localStorage.setItem(subjectKey, subject);
      const created = await api<Trip>("/v1/me/journeys/trips", { method: "POST", body: JSON.stringify({ name, origin: { latitude: Number(originLat), longitude: Number(originLon) }, destination: { latitude: Number(destinationLat), longitude: Number(destinationLon) }, vehicle_id: vehicleId || null }) }, subject);
      setTrip(created); setItems([]);
      await recordPilotEvent("trip_created", "success", "pilot_trips");
    } catch (reason) {
      await recordPilotEvent("trip_created", "error", "pilot_trips");
      setError(reason instanceof Error ? reason.message : "Trip creation failed.");
    } finally { setLoading(false); }
  }

  async function searchCorridor() {
    if (!trip) return;
    setLoading(true); setError(null);
    const started = performance.now();
    try {
      const response = await api<{ items: CorridorItem[] }>(`/v1/me/journeys/trips/${trip.id}/corridor?max_detour_m=5000`, {}, subject);
      setItems(response.items);
      await recordPilotEvent("corridor_search_completed", response.items.length ? "results" : "zero_results", "pilot_trips", Math.round(performance.now() - started));
    } catch (reason) {
      await recordPilotEvent("corridor_search_completed", "error", "pilot_trips", Math.round(performance.now() - started));
      setError(reason instanceof Error ? reason.message : "Corridor search failed.");
    } finally { setLoading(false); }
  }

  async function openSearchGapCase() {
    if (!trip) return;
    setError(null);
    try {
      await api("/v1/me/pilot/cases", { method: "POST", body: JSON.stringify({ case_type: "search_gap", severity: "medium", resource_type: "journey_trip", resource_id: trip.id, summary: "Pilot traveller could not find sufficient useful supply within the 5 km route corridor." }) }, subject);
      await recordPilotEvent("support_opened", "success", "pilot_trips");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not open concierge case."); }
  }

  return (
    <div className="min-h-screen"><SiteHeader /><main id="main" className="ng-shell pb-24 pt-9 sm:pt-12">
      <section className="grid gap-8 lg:grid-cols-[.78fr_1.22fr] lg:items-end"><div><span className="ng-kicker">Journey planner</span><h1 className="ng-display mt-5 max-w-[12ch] text-5xl leading-[.9] sm:text-7xl">Build around the route, not a random pin.</h1></div><p className="max-w-2xl text-base leading-8 text-[var(--ng-muted)] lg:justify-self-end">Choose where you are going, apply your measured vehicle when available, then reveal useful supply by actual route context and detour—not generic map proximity.</p></section>

      {!devAuth ? <p role="alert" className="mt-6 rounded-[1.2rem] border border-[var(--ng-gold)]/35 bg-white/80 p-4 font-semibold">Managed sign-in must be configured for production use.</p> : null}

      <section className="mt-9 grid gap-6 xl:grid-cols-[.72fr_1.28fr]">
        <form onSubmit={createTrip} className="ng-panel relative overflow-hidden p-5 shadow-[var(--ng-shadow-md)] sm:p-6">
          <div className="ng-ambient-blob -right-20 -top-20 h-56 w-56 bg-[rgba(24,127,145,.16)]" />
          <div className="relative"><div className="flex items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Step 01</span><h2 className="mt-1 text-2xl font-black tracking-[-.04em]">Shape the journey</h2></div><span className="grid h-11 w-11 place-items-center rounded-2xl bg-[var(--ng-forest-deep)] text-white"><Compass size={19} /></span></div>

          <div className="mt-6 grid gap-4 sm:grid-cols-2"><label className="ng-label">Starting point<span className="relative"><MapPin className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ng-forest)]" size={16} /><select value={originPlace} onChange={(event) => selectPlace("origin", event.target.value)} className="ng-field !pl-9">{Object.entries(journeyPlaces).map(([key, place]) => <option key={key} value={key}>{place.label}</option>)}</select></span></label><label className="ng-label">Destination<span className="relative"><Route className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ng-accent-strong)]" size={16} /><select value={destinationPlace} onChange={(event) => selectPlace("destination", event.target.value)} className="ng-field !pl-9">{Object.entries(journeyPlaces).map(([key, place]) => <option key={key} value={key}>{place.label}</option>)}</select></span></label></div>

          <label className="ng-label mt-4">Journey name<input value={name} onChange={(event) => setName(event.target.value)} className="ng-field" /></label>

          <div className="mt-5 rounded-[1.2rem] border border-[var(--ng-border)] bg-white/55 p-4"><div className="flex flex-wrap items-center justify-between gap-3"><div><span className="text-xs font-extrabold">Your vehicle</span><p className="mt-1 text-[11px] text-[var(--ng-muted)]">Measured dimensions improve compatibility decisions.</p></div><button type="button" onClick={() => void loadVehicles()} className="ng-button-secondary !min-h-10 !px-3"><CarFront size={15} /> Load vehicles</button></div><select value={vehicleId} onChange={(event) => setVehicleId(event.target.value)} className="ng-field mt-3"><option value="">Continue without a saved vehicle</option>{vehicles.map((vehicle) => <option key={vehicle.id} value={vehicle.id}>{vehicle.nickname ?? vehicle.kind}</option>)}</select></div>

          {devAuth ? <details className="mt-5 rounded-[1.1rem] border border-[var(--ng-border)] bg-[var(--ng-canvas)]/55 p-4 text-xs"><summary className="cursor-pointer font-extrabold text-[var(--ng-muted)]">Developer / advanced pilot settings</summary><label className="mt-4 block font-semibold">Development identity<input value={subject} onChange={(event) => setSubject(event.target.value)} className="ng-field mt-2 !min-h-10 font-normal" /></label><div className="mt-4 grid grid-cols-2 gap-3"><label>Origin latitude<input value={originLat} onChange={(event) => setOriginLat(event.target.value)} className="ng-field mt-2 !min-h-10" /></label><label>Origin longitude<input value={originLon} onChange={(event) => setOriginLon(event.target.value)} className="ng-field mt-2 !min-h-10" /></label></div><div className="mt-3 grid grid-cols-2 gap-3"><label>Destination latitude<input value={destinationLat} onChange={(event) => setDestinationLat(event.target.value)} className="ng-field mt-2 !min-h-10" /></label><label>Destination longitude<input value={destinationLon} onChange={(event) => setDestinationLon(event.target.value)} className="ng-field mt-2 !min-h-10" /></label></div></details> : null}

          <button disabled={loading || !devAuth} className="ng-button mt-6 w-full !min-h-14">{loading ? "Calculating…" : <>Calculate my journey <ArrowRight size={17} /></>}</button></div>
        </form>

        <div className="space-y-6">
          <TiltCard className="group rounded-[1.9rem]" intensity={4}>
            <section className="ng-dark-panel relative min-h-[27rem] overflow-hidden rounded-[1.9rem] p-5 sm:p-6" aria-label="Current journey"><div className="ng-orbit-grid absolute inset-0 opacity-70" /><div className="relative"><div className="flex items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-white/40">Step 02</span><h2 className="mt-1 text-2xl font-black">Route intelligence</h2></div><span className="ng-chip ng-chip--dark"><Navigation size={13} /> 5 km corridor</span></div>
              {trip ? <><div className="ng-topographic relative mt-6 h-56 overflow-hidden rounded-[1.4rem] border border-white/10 bg-[#174a3e] [transform:translateZ(22px)]"><div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_10%,rgba(255,112,64,.14),transparent_32%)]" /><svg className="ng-route-glow absolute inset-0 h-full w-full" viewBox="0 0 600 220" fill="none" aria-hidden="true"><path d="M25 170 C155 148 120 52 260 88 C405 120 440 30 575 58" stroke="#ff7438" strokeOpacity=".18" strokeWidth="22"/><path className="ng-route-line" d="M25 170 C155 148 120 52 260 88 C405 120 440 30 575 58" stroke="#ff9b72" strokeWidth="6" strokeLinecap="round"/><circle cx="25" cy="170" r="8" fill="white" stroke="#ff7438" strokeWidth="4"/><circle cx="575" cy="58" r="8" fill="white" stroke="#ff7438" strokeWidth="4"/></svg><span className="absolute bottom-4 left-4 ng-chip ng-chip--dark">{name}</span></div><dl className="mt-5 grid gap-3 sm:grid-cols-3"><RouteFact label="Distance" value={`${(trip.route_distance_m / 1000).toFixed(1)} km`} /><RouteFact label="Travel time" value={`${Math.round(trip.route_duration_s / 60)} min`} /><RouteFact label="Route revision" value={String(trip.route_revision)} /></dl><button type="button" onClick={() => void searchCorridor()} disabled={loading} className="mt-5 inline-flex min-h-12 items-center gap-2 rounded-full bg-[var(--ng-accent)] px-5 text-sm font-black text-white shadow-lg transition-transform hover:-translate-y-1 disabled:opacity-50"><Sparkles size={16} /> Find useful stops</button></> : <div className="grid min-h-72 place-items-center text-center"><div><span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-white/10 bg-white/8 text-[#ff9b72]"><Route /></span><p className="mt-4 text-sm text-white/50">Set your journey on the left to create a route.</p></div></div>}
            </div></section>
          </TiltCard>

          <section aria-live="polite" aria-label="Corridor results" className="ng-panel p-5 sm:p-6"><div className="flex items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Step 03</span><h2 className="mt-1 text-2xl font-black tracking-[-.04em]">Along your route</h2></div><span className="ng-chip">{items.length} results</span></div>
            <AnimatePresence mode="popLayout">{items.length ? <motion.div className="mt-5 grid gap-3" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>{items.map((item, index) => <motion.article key={`${item.resource_type}-${item.resource_id}`} layout initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index * .04, .2) }} className="group rounded-[1.15rem] border border-[var(--ng-border)] bg-white/55 p-4 transition-all hover:-translate-y-0.5 hover:shadow-sm"><div className="flex items-start justify-between gap-4"><div><div className="flex flex-wrap gap-2"><span className="ng-chip">{item.resource_type.replaceAll("_", " ")}</span><span className="ng-chip">{item.category}</span></div><h3 className="mt-3 text-lg font-black tracking-[-.035em]">{item.title}</h3></div><strong className="text-sm text-[var(--ng-forest)]">{Math.round(item.route_distance_m)} m</strong></div><p className="mt-2 text-sm leading-6 text-[var(--ng-muted)]">{item.explanation.join(" · ")}</p><span className="mt-3 flex items-center gap-2 text-[11px] font-bold text-[var(--ng-success)]"><ShieldCheck size={13} /> Why this belongs on your route is shown above</span></motion.article>)}</motion.div> : null}</AnimatePresence>
            {!items.length ? <div className="mt-5 rounded-[1.1rem] border border-dashed border-[var(--ng-border)] p-6 text-center"><p className="text-sm text-[var(--ng-muted)]">{trip ? "Search the corridor to reveal relevant stops." : "Route results will appear here."}</p>{trip ? <button type="button" onClick={() => void openSearchGapCase()} className="mt-4 inline-flex items-center gap-2 text-sm font-extrabold text-[var(--ng-accent-strong)]"><TriangleAlert size={15} /> Report a search gap</button> : null}</div> : null}
          </section>
        </div>
      </section>
      {error ? <p role="alert" className="mt-5 rounded-[1rem] border border-[var(--ng-danger)]/20 bg-white/80 p-4 font-semibold">{error}</p> : null}
      <div className="mt-8 flex flex-wrap items-center justify-between gap-4 text-xs text-[var(--ng-muted)]"><span className="flex items-center gap-2"><CheckCircle2 size={14} className="text-[var(--ng-success)]" /> Route results stay explainable.</span><Link href="/bookings" className="font-extrabold text-[var(--ng-forest)]">Open my bookings →</Link></div>
    </main></div>
  );
}

function RouteFact({ label, value }: { label: string; value: string }) { return <div className="rounded-[1rem] border border-white/10 bg-white/[.055] p-4"><dt className="text-[10px] font-black uppercase tracking-[.12em] text-white/35">{label}</dt><dd className="mt-1 font-extrabold text-white">{value}</dd></div>; }
