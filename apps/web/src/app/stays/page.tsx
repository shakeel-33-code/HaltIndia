"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

type Stay = {
  stay_id: string;
  title: string;
  stay_type: string;
  quality_tier: string;
  city: string;
  region: string;
  latitude: number;
  longitude: number;
  room_privacy: string;
  bathroom_privacy: string;
  climate_comfort: string;
  booking_mode: string;
  currency: string;
  nightly_rate_minor: number;
};

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

function money(currency: string, minor: number) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(minor / 100);
}

export default function StaysPage() {
  const [lat, setLat] = useState("18.5204");
  const [lon, setLon] = useState("73.8567");
  const [items, setItems] = useState<Stay[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function search(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ lat, lon, radius_km: "25" });
      const response = await fetch(`${apiBase}/v1/search/stays/nearby?${params}`);
      if (!response.ok) throw new Error("Stay search is temporarily unavailable.");
      const payload = (await response.json()) as { items: Stay[] };
      setItems(payload.items);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Stay search failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-12">
      <Link href="/" className="text-sm font-semibold underline">
        NomadGrid home
      </Link>
      <div className="mt-8 max-w-3xl">
        <p className="text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">
          INCLUSIVE STAYS
        </p>
        <h1 className="mt-3 text-4xl font-black tracking-tight">
          Find a stay with the trade-offs disclosed.
        </h1>
        <p className="mt-4 leading-7 text-[var(--ng-muted)]">
          Household and remote-host coordinates are intentionally approximate before confirmation.
          Quality tier, room privacy, bathroom access and booking mode are shown explicitly.
        </p>
      </div>

      <form
        onSubmit={search}
        className="mt-8 grid gap-4 rounded-xl border border-[var(--ng-border)] p-5 sm:grid-cols-3"
      >
        <label className="text-sm font-semibold">
          Latitude
          <input
            value={lat}
            onChange={(event) => setLat(event.target.value)}
            inputMode="decimal"
            className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal"
          />
        </label>
        <label className="text-sm font-semibold">
          Longitude
          <input
            value={lon}
            onChange={(event) => setLon(event.target.value)}
            inputMode="decimal"
            className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal"
          />
        </label>
        <button
          className="self-end rounded-lg bg-black px-4 py-2.5 font-bold text-white"
          disabled={loading}
        >
          {loading ? "Searching…" : "Search 25 km"}
        </button>
      </form>

      {error ? (
        <p role="alert" className="mt-5 font-semibold">
          {error}
        </p>
      ) : null}

      <section
        aria-live="polite"
        aria-label="Stay results"
        className="mt-8 grid gap-4 md:grid-cols-2"
      >
        {items.map((stay) => (
          <article
            key={stay.stay_id}
            className="rounded-xl border border-[var(--ng-border)] p-5"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">
                  {stay.quality_tier.replaceAll("_", " ")} · {stay.stay_type.replaceAll("_", " ")}
                </p>
                <h2 className="mt-2 text-xl font-black">{stay.title}</h2>
              </div>
              <strong>{money(stay.currency, stay.nightly_rate_minor)}/night</strong>
            </div>
            <p className="mt-3 text-sm text-[var(--ng-muted)]">
              {stay.city}, {stay.region} · approximate location {stay.latitude}, {stay.longitude}
            </p>
            <dl className="mt-4 grid grid-cols-2 gap-2 text-sm">
              <div>
                <dt className="font-semibold">Room</dt>
                <dd>{stay.room_privacy}</dd>
              </div>
              <div>
                <dt className="font-semibold">Bathroom</dt>
                <dd>{stay.bathroom_privacy}</dd>
              </div>
              <div>
                <dt className="font-semibold">Comfort</dt>
                <dd>{stay.climate_comfort}</dd>
              </div>
              <div>
                <dt className="font-semibold">Booking</dt>
                <dd>{stay.booking_mode}</dd>
              </div>
            </dl>
            <Link href={`/stays/${stay.stay_id}`} className="mt-5 inline-block font-bold underline">
              View disclosed stay details
            </Link>
          </article>
        ))}
      </section>
    </main>
  );
}
