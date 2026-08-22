"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";

type Stay = {
  stay_id: string;
  title: string;
  stay_type: string;
  quality_tier: string;
  city: string;
  region: string;
  country_code: string;
  latitude: number;
  longitude: number;
  room_privacy: string;
  bathroom_privacy: string;
  climate_comfort: string;
  booking_mode: string;
  minimum_nights: number;
  maximum_nights: number;
  currency: string;
  nightly_rate_minor: number;
  free_cancellation_hours_before: number;
  refund_percent_after_cutoff: number;
  refund_percent_after_checkin: number;
};

type Media = {
  id: string;
  purpose: string;
  url: string;
  thumbnail_url: string;
};

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export default function StayDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [stay, setStay] = useState<Stay | null>(null);
  const [media, setMedia] = useState<Media[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    async function load() {
      try {
        const [stayResponse, mediaResponse] = await Promise.all([
          fetch(`${apiBase}/v1/search/stays/${id}`),
          fetch(`${apiBase}/v1/search/stays/${id}/media`),
        ]);
        if (!stayResponse.ok) throw new Error("Stay is not available.");
        const stayPayload = (await stayResponse.json()) as Stay;
        const mediaPayload = mediaResponse.ok ? ((await mediaResponse.json()) as Media[]) : [];
        if (live) {
          setStay(stayPayload);
          setMedia(mediaPayload);
        }
      } catch (reason) {
        if (live) setError(reason instanceof Error ? reason.message : "Stay could not be loaded.");
      }
    }
    void load();
    return () => {
      live = false;
    };
  }, [id]);

  if (error) {
    return (
      <main className="mx-auto max-w-4xl px-6 py-12">
        <p role="alert">{error}</p>
      </main>
    );
  }
  if (!stay) {
    return (
      <main className="mx-auto max-w-4xl px-6 py-12">
        <p>Loading stay…</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl px-6 py-12">
      <Link href="/stays" className="text-sm font-semibold underline">
        Back to stays
      </Link>
      <p className="mt-8 text-sm font-bold uppercase tracking-[0.18em] text-[var(--ng-accent-strong)]">
        {stay.quality_tier.replaceAll("_", " ")} · {stay.stay_type.replaceAll("_", " ")}
      </p>
      <h1 className="mt-3 text-4xl font-black">{stay.title}</h1>
      <p className="mt-3 text-[var(--ng-muted)]">
        {stay.city}, {stay.region}, {stay.country_code} · approximate pre-booking location{" "}
        {stay.latitude}, {stay.longitude}
      </p>

      {media.length ? (
        <section aria-label="Sanitized public stay photos" className="mt-8 grid gap-4 sm:grid-cols-2">
          {media.map((item) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              key={item.id}
              src={item.url}
              alt={`${stay.title} — ${item.purpose}`}
              className="w-full rounded-xl"
            />
          ))}
        </section>
      ) : null}

      <section className="mt-8 grid gap-4 rounded-xl border border-[var(--ng-border)] p-6 sm:grid-cols-2">
        <div>
          <h2 className="font-black">Room privacy</h2>
          <p>{stay.room_privacy}</p>
        </div>
        <div>
          <h2 className="font-black">Bathroom access</h2>
          <p>{stay.bathroom_privacy}</p>
        </div>
        <div>
          <h2 className="font-black">Climate disclosure</h2>
          <p>{stay.climate_comfort}</p>
        </div>
        <div>
          <h2 className="font-black">Booking mode</h2>
          <p>{stay.booking_mode}</p>
        </div>
        <div>
          <h2 className="font-black">Stay length</h2>
          <p>{stay.minimum_nights}–{stay.maximum_nights} nights</p>
        </div>
        <div>
          <h2 className="font-black">Nightly price</h2>
          <p>{stay.currency} {(stay.nightly_rate_minor / 100).toLocaleString("en-IN")}</p>
        </div>
      </section>

      <section className="mt-8 max-w-3xl">
        <h2 className="text-2xl font-black">Cancellation terms</h2>
        <p className="mt-3 leading-7 text-[var(--ng-muted)]">
          100% refund until {stay.free_cancellation_hours_before} hours before check-in. After that
          cutoff, the disclosed refund is {stay.refund_percent_after_cutoff}%. After check-in it is{" "}
          {stay.refund_percent_after_checkin}%. The server snapshots these terms when a booking is
          created.
        </p>
        <p className="mt-3 text-sm font-semibold">
          Exact household address and arrival instructions are deliberately withheld until a
          legitimate booking is confirmed.
        </p>
      </section>
    </main>
  );
}
