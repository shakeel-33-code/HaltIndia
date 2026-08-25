/* Dynamic sanitized-media origins are controlled by the API and cannot be statically allow-listed. */
/* eslint-disable @next/next/no-img-element */
"use client";

import type { PublicStayMedia, StayPublicItem, StayQualityTier, StayType } from "@nomadgrid/api-client";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, ArrowUpRight, Bath, BedDouble, CheckCircle2, Clock3, LocateFixed, Map, MapPin, Search, ShieldCheck, SlidersHorizontal, Sparkles } from "lucide-react";
import Link from "next/link";
import { FormEvent, startTransition, useEffect, useState } from "react";

import { Brand } from "@/components/brand";
import { apiClient, getApiErrorMessage } from "@/lib/api-client";

const places = {
  pune: { label: "Pune, Maharashtra", lat: 18.5204, lon: 73.8567 },
  goa: { label: "Panaji, Goa", lat: 15.4909, lon: 73.8278 },
  jaipur: { label: "Jaipur, Rajasthan", lat: 26.9124, lon: 75.7873 },
  bengaluru: { label: "Bengaluru, Karnataka", lat: 12.9716, lon: 77.5946 },
} as const;

type PlaceKey = keyof typeof places;
type MediaMap = Record<string, PublicStayMedia | undefined>;

function money(currency: string, minor: number) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 0 }).format(minor / 100);
}

function words(value: string) {
  return value.replaceAll("_", " ");
}

export default function StaysPage() {
  const [place, setPlace] = useState<PlaceKey>("pune");
  const [radius, setRadius] = useState("50");
  const [qualityTier, setQualityTier] = useState<StayQualityTier | "">("");
  const [stayType, setStayType] = useState<StayType | "">("");
  const [items, setItems] = useState<StayPublicItem[]>([]);
  const [media, setMedia] = useState<MediaMap>({});
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [searched, setSearched] = useState(false);

  async function runSearch(signal?: AbortSignal) {
    setLoading(true);
    setError(null);
    const selected = places[place];
    try {
      const result = await apiClient.searchStaysNearby(
        selected.lat,
        selected.lon,
        Number(radius),
        24,
        null,
        qualityTier || null,
        stayType || null,
        { signal },
      );
      if (signal?.aborted) return;
      startTransition(() => {
        setItems(result.items);
        setSearched(true);
      });
      const mediaResults = await Promise.allSettled(
        result.items.slice(0, 12).map(async (stay) => ({
          stayId: stay.stay_id,
          items: await apiClient.listPublicStayMedia(stay.stay_id, { signal }),
        })),
      );
      if (signal?.aborted) return;
      const nextMedia: MediaMap = {};
      for (const resultItem of mediaResults) {
        if (resultItem.status === "fulfilled") nextMedia[resultItem.value.stayId] = resultItem.value.items[0];
      }
      setMedia(nextMedia);
    } catch (reason) {
      if (!signal?.aborted) setError(getApiErrorMessage(reason, "Stay search is temporarily unavailable."));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => void runSearch(controller.signal), 0);
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
    // Initial discovery intentionally uses the default Pune search.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function search(event: FormEvent) {
    event.preventDefault();
    void runSearch();
  }

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b border-[var(--ng-border)] bg-[rgba(241,239,232,.82)] backdrop-blur-2xl">
        <nav className="ng-shell flex h-[4.8rem] items-center justify-between" aria-label="Stays navigation">
          <Brand />
          <div className="flex items-center gap-2">
            <Link href="/" className="ng-button-quiet hidden sm:inline-flex"><ArrowLeft size={15} /> Home</Link>
            <Link href="/pilot/trips" className="ng-button">Plan a journey <ArrowUpRight size={15} /></Link>
          </div>
        </nav>
      </header>

      <main id="main">
        <section className="relative overflow-hidden border-b border-[var(--ng-border)] py-16 sm:py-24">
          <div className="absolute left-[58%] top-[-35%] h-[34rem] w-[34rem] rounded-full border-[100px] border-[var(--ng-forest)]/[.035]" />
          <div className="ng-shell relative grid gap-10 lg:grid-cols-[1fr_.55fr] lg:items-end">
            <div><span className="ng-kicker">Inclusive stays, disclosed clearly</span><h1 className="ng-display mt-6 max-w-[11ch] text-5xl leading-[.94] sm:text-7xl">Sleep well. Know what to expect.</h1></div>
            <p className="max-w-xl text-base leading-8 text-[var(--ng-muted)]">Discover verified homes, homestays, lodges and hotels with privacy, sanitation, climate comfort and booking terms visible before you decide.</p>
          </div>
        </section>

        <section className="ng-shell relative z-10 -mt-7">
          <form onSubmit={search} className="ng-glass grid gap-3 rounded-[1.6rem] p-3 md:grid-cols-2 lg:grid-cols-[1.25fr_.65fr_.8fr_.8fr_auto]">
            <label className="ng-label rounded-[1rem] px-3 py-2">Destination
              <span className="relative"><MapPin className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ng-forest)]" size={17} /><select className="ng-field !pl-10" value={place} onChange={(event) => setPlace(event.target.value as PlaceKey)}>{Object.entries(places).map(([key, item]) => <option key={key} value={key}>{item.label}</option>)}</select></span>
            </label>
            <label className="ng-label rounded-[1rem] px-3 py-2">Radius
              <select className="ng-field" value={radius} onChange={(event) => setRadius(event.target.value)}><option value="25">25 km</option><option value="50">50 km</option><option value="100">100 km</option><option value="250">250 km</option></select>
            </label>
            <label className="ng-label rounded-[1rem] px-3 py-2">Quality
              <select className="ng-field" value={qualityTier} onChange={(event) => setQualityTier(event.target.value as StayQualityTier | "")}><option value="">All tiers</option><option value="essential">Essential</option><option value="comfort">Comfort</option><option value="managed">Managed</option><option value="remote_host">Remote host</option></select>
            </label>
            <label className="ng-label rounded-[1rem] px-3 py-2">Stay type
              <select className="ng-field" value={stayType} onChange={(event) => setStayType(event.target.value as StayType | "")}><option value="">All stays</option><option value="private_room">Private room</option><option value="entire_home">Entire home</option><option value="homestay">Homestay</option><option value="remote_household">Remote household</option><option value="hotel_room">Hotel room</option><option value="lodge_room">Lodge room</option></select>
            </label>
            <button className="ng-button self-end !min-h-[3.15rem] !rounded-[.9rem] !px-6" disabled={loading}>{loading ? <span className="animate-pulse">Searching</span> : <><Search size={17} /> Search</>}</button>
          </form>
        </section>

        <section className="ng-shell py-10 sm:py-14" aria-live="polite" aria-label="Stay results">
          <div className="mb-7 flex flex-wrap items-center justify-between gap-4">
            <div><p className="text-xs font-extrabold uppercase tracking-[.14em] text-[var(--ng-subtle)]">Near {places[place].label}</p><h2 className="mt-1 text-2xl font-bold tracking-[-.04em]">{loading ? "Finding trusted stays" : `${items.length} stays found`}</h2></div>
            <div className="flex gap-2"><button className="ng-button-secondary !min-h-10 !px-3"><SlidersHorizontal size={15} /> Filters</button><button className="ng-button-secondary !min-h-10 !px-3"><Map size={15} /> Map</button></div>
          </div>

          {error ? <div role="alert" className="rounded-[1.4rem] border border-[var(--ng-danger)]/20 bg-white p-6"><strong>We couldn&apos;t load stays.</strong><p className="mt-2 text-sm text-[var(--ng-muted)]">{error}</p><button className="ng-button-secondary mt-5" onClick={() => void runSearch()}>Try again</button></div> : null}

          {loading ? <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }).map((_, index) => <div key={index} className="h-[28rem] animate-pulse rounded-[1.7rem] border border-white/70 bg-white/45" />)}</div> : null}

          <AnimatePresence mode="popLayout">
            {!loading && !error && items.length ? (
              <motion.div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                {items.map((stay, index) => <StayCard key={stay.stay_id} stay={stay} media={media[stay.stay_id]} index={index} />)}
              </motion.div>
            ) : null}
          </AnimatePresence>

          {!loading && !error && searched && !items.length ? <div className="grid min-h-80 place-items-center rounded-[1.7rem] border border-dashed border-[var(--ng-border-strong)] bg-white/35 p-8 text-center"><div><span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-white text-[var(--ng-forest)] shadow-[var(--ng-shadow-sm)]"><LocateFixed /></span><h2 className="mt-5 text-2xl font-bold">No published stays in this search yet</h2><p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[var(--ng-muted)]">Expand the radius or try another destination. NomadGrid only shows supply that has passed the publication and trust gates.</p></div></div> : null}
        </section>
      </main>
    </div>
  );
}

function StayCard({ stay, media, index }: { stay: StayPublicItem; media?: PublicStayMedia; index: number }) {
  return (
    <motion.article layout initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index * 0.06, 0.36), duration: 0.45 }} className="group overflow-hidden rounded-[1.7rem] border border-[var(--ng-border)] bg-[var(--ng-panel-solid)] shadow-[var(--ng-shadow-sm)] transition-all duration-300 hover:-translate-y-1.5 hover:shadow-[var(--ng-shadow-md)]">
      <Link href={`/stays/${stay.stay_id}`} className="block">
        <div className="relative aspect-[1.25] overflow-hidden bg-[linear-gradient(135deg,#214f45,#0e2f29)]">
          {media ? <img src={media.url} alt={`${stay.title} - ${media.purpose}`} className="h-full w-full object-cover transition-transform duration-700 ease-[var(--ng-ease)] group-hover:scale-105" /> : <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgba(255,164,108,.45),transparent_30%),linear-gradient(145deg,#2d7160,#0d332b)]"><Sparkles className="absolute bottom-6 right-6 text-white/25" size={48} strokeWidth={1} /></div>}
          <div className="absolute inset-0 bg-gradient-to-t from-black/50 via-transparent to-transparent" />
          <span className="absolute left-4 top-4 flex items-center gap-1.5 rounded-full border border-white/25 bg-black/25 px-3 py-1.5 text-[10px] font-extrabold uppercase tracking-[.1em] text-white backdrop-blur-xl"><ShieldCheck size={13} /> {words(stay.quality_tier)}</span>
          {stay.distance_m ? <span className="absolute bottom-4 left-4 rounded-full bg-white/90 px-3 py-1.5 text-[10px] font-extrabold text-[var(--ng-ink)]">{Math.round(stay.distance_m / 1000)} km away</span> : null}
        </div>
        <div className="p-5">
          <div className="flex items-start justify-between gap-4"><div><p className="text-[10px] font-extrabold uppercase tracking-[.13em] text-[var(--ng-accent-strong)]">{words(stay.stay_type)}</p><h2 className="mt-1.5 text-xl font-bold tracking-[-.04em]">{stay.title}</h2></div><span className="text-right"><strong className="block text-base">{money(stay.currency, stay.nightly_rate_minor)}</strong><span className="text-[10px] text-[var(--ng-muted)]">per night</span></span></div>
          <p className="mt-2 flex items-center gap-1.5 text-xs text-[var(--ng-muted)]"><MapPin size={13} /> {stay.city}, {stay.region}</p>
          <div className="mt-5 grid grid-cols-3 gap-2 border-t border-[var(--ng-border)] pt-4 text-center"><span><BedDouble className="mx-auto text-[var(--ng-forest)]" size={16} /><small className="mt-1 block truncate text-[10px] text-[var(--ng-muted)]">{words(stay.room_privacy)}</small></span><span><Bath className="mx-auto text-[var(--ng-lake)]" size={16} /><small className="mt-1 block truncate text-[10px] text-[var(--ng-muted)]">{words(stay.bathroom_privacy)}</small></span><span><Clock3 className="mx-auto text-[var(--ng-accent-strong)]" size={16} /><small className="mt-1 block truncate text-[10px] text-[var(--ng-muted)]">{words(stay.booking_mode)}</small></span></div>
          <div className="mt-4 flex items-center justify-between"><span className="flex items-center gap-1.5 text-[11px] font-bold text-[var(--ng-success)]"><CheckCircle2 size={14} /> Disclosures ready</span><span className="grid h-9 w-9 place-items-center rounded-full border border-[var(--ng-border)] transition-all group-hover:bg-[var(--ng-forest)] group-hover:text-white"><ArrowUpRight size={15} /></span></div>
        </div>
      </Link>
    </motion.article>
  );
}
