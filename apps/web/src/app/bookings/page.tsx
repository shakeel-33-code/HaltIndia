"use client";

import Link from "next/link";
import { useState } from "react";

import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Booking = {
  id: string;
  resource_type: string;
  starts_at: string;
  ends_at: string;
  status: string;
};

export default function BookingsPage() {
  const [subject, setSubject] = useState("pilot-traveller");
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  async function loadBookings() {
    setLoading(true);
    setError(null);
    try {
      setBookings(await api<Booking[]>("/v1/me/bookings", {}, subject));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load bookings.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-10 lg:px-8">
      <Link href="/" className="text-sm font-semibold underline">Home</Link>
      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">BOOKINGS & PAYMENTS</p>
      <h1 className="mt-3 text-4xl font-black tracking-tight">Your booking financial timeline.</h1>
      <p className="mt-3 max-w-3xl text-[var(--ng-muted)]">Amounts shown at checkout come from an immutable server-side commercial snapshot. The browser never supplies the payable amount.</p>

      {!devAuth ? <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">Managed sign-in is required in production. Development subject headers are disabled.</p> : null}

      <section className="mt-8 rounded-2xl border border-[var(--ng-border)] bg-white p-6">
        <div className="flex flex-wrap items-end gap-4">
          <label className="grow text-sm font-semibold">Pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
          <button type="button" onClick={() => void loadBookings()} disabled={loading || !devAuth} className="rounded-lg bg-black px-5 py-3 text-sm font-bold text-white disabled:opacity-50">{loading ? "Loading…" : "Load bookings"}</button>
        </div>
      </section>

      <section className="mt-6 grid gap-4" aria-live="polite">
        {bookings.map((booking) => (
          <article key={booking.id} className="rounded-2xl border border-[var(--ng-border)] bg-white p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-[var(--ng-muted)]">{booking.resource_type}</p>
                <h2 className="mt-1 font-black">{booking.id}</h2>
                <p className="mt-2 text-sm text-[var(--ng-muted)]">{new Date(booking.starts_at).toLocaleString()} → {new Date(booking.ends_at).toLocaleString()}</p>
              </div>
              <span className="rounded-full border border-[var(--ng-border)] px-3 py-1 text-xs font-bold uppercase">{booking.status.replaceAll("_", " ")}</span>
            </div>
            {booking.status === "pending_payment" ? <Link href={`/checkout/${booking.id}?subject=${encodeURIComponent(subject)}`} className="mt-5 inline-block rounded-lg bg-[var(--ng-accent-strong)] px-5 py-3 text-sm font-bold text-white">Continue to checkout</Link> : null}
          </article>
        ))}
        {!bookings.length && !loading ? <p className="rounded-2xl border border-dashed border-[var(--ng-border)] p-8 text-[var(--ng-muted)]">No booking data loaded.</p> : null}
      </section>
      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
    </main>
  );
}
