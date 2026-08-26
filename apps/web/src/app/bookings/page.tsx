"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, CalendarClock, CreditCard, MapPinned, ReceiptText, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { SiteHeader } from "@/components/site-header";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type Booking = {
  id: string;
  resource_type: string;
  starts_at: string;
  ends_at: string;
  status: string;
};

function words(value: string) {
  return value.replaceAll("_", " ");
}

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

  const upcoming = bookings.filter((booking) => new Date(booking.ends_at).getTime() >= Date.now()).length;
  const confirmed = bookings.filter((booking) => booking.status === "confirmed").length;
  const awaitingPayment = bookings.filter((booking) => booking.status === "pending_payment").length;

  return (
    <div className="min-h-screen">
      <SiteHeader />
      <main id="main" className="ng-shell pb-24 pt-10 sm:pt-14">
        <section className="relative overflow-hidden rounded-[2rem] border border-[var(--ng-border)] bg-[rgba(255,255,252,.72)] px-5 py-10 shadow-[var(--ng-shadow-sm)] backdrop-blur-xl sm:px-9 sm:py-14">
          <div className="ng-ambient-blob -right-16 -top-14 h-56 w-56 bg-[rgba(24,127,145,.2)]" aria-hidden="true" />
          <div className="relative grid gap-8 lg:grid-cols-[1fr_auto] lg:items-end">
            <div>
              <span className="ng-kicker">Trips & payments</span>
              <h1 className="ng-display mt-5 max-w-[13ch] text-4xl leading-[.96] sm:text-6xl">Every booking, from decision to arrival.</h1>
              <p className="mt-5 max-w-2xl leading-7 text-[var(--ng-muted)]">Track booking state, dates and payment actions without losing the route context that made the booking useful.</p>
            </div>
            <Link href="/pilot/trips" className="ng-button !min-h-14 !px-6">Plan another journey <ArrowRight size={17} /></Link>
          </div>
        </section>

        {!devAuth ? <p role="alert" className="mt-6 rounded-[1.2rem] border border-[var(--ng-gold)]/35 bg-white/80 p-4 font-semibold shadow-sm">Managed sign-in is required in production. Development identity controls are hidden there.</p> : null}

        <section className="mt-6 grid gap-3 sm:grid-cols-3" aria-label="Booking overview">
          <Metric icon={<MapPinned size={18} />} label="Upcoming" value={upcoming} />
          <Metric icon={<ShieldCheck size={18} />} label="Confirmed" value={confirmed} />
          <Metric icon={<CreditCard size={18} />} label="Awaiting payment" value={awaitingPayment} />
        </section>

        {devAuth ? (
          <details className="ng-panel mt-6 p-5">
            <summary className="cursor-pointer text-sm font-extrabold">Development identity</summary>
            <div className="mt-4 flex flex-wrap items-end gap-4">
              <label className="min-w-64 flex-1 text-sm font-semibold">Pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="ng-field mt-2 font-normal" /></label>
              <button type="button" onClick={() => void loadBookings()} disabled={loading} className="ng-button">{loading ? "Loading…" : "Load my bookings"}</button>
            </div>
          </details>
        ) : null}

        <section className="mt-8" aria-live="polite" aria-label="Bookings">
          <div className="mb-5 flex items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Journey history</span><h2 className="mt-1 text-2xl font-black tracking-[-.04em]">Your bookings</h2></div><span className="ng-chip">{bookings.length} loaded</span></div>

          {loading ? <div className="grid gap-4">{Array.from({ length: 3 }).map((_, index) => <div key={index} className="ng-skeleton h-44 rounded-[1.5rem] border border-white/60" />)}</div> : null}

          <AnimatePresence mode="popLayout">
            {!loading && bookings.length ? <motion.div className="grid gap-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>{bookings.map((booking, index) => <BookingCard key={booking.id} booking={booking} index={index} subject={subject} />)}</motion.div> : null}
          </AnimatePresence>

          {!loading && !bookings.length ? (
            <div className="grid min-h-80 place-items-center rounded-[1.7rem] border border-dashed border-[var(--ng-border-strong)] bg-white/35 p-8 text-center">
              <div><span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-white text-[var(--ng-forest)] shadow-[var(--ng-shadow-sm)]"><ReceiptText /></span><h2 className="mt-5 text-2xl font-black tracking-[-.04em]">No bookings loaded</h2><p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[var(--ng-muted)]">Plan a route and choose a compatible place, or load the development identity above while testing locally.</p><Link href="/pilot/trips" className="ng-button mt-6">Build a journey <ArrowRight size={16} /></Link></div>
            </div>
          ) : null}
        </section>
        {error ? <p role="alert" className="mt-5 rounded-[1rem] border border-[var(--ng-danger)]/20 bg-white/80 p-4 font-semibold">{error}</p> : null}
      </main>
    </div>
  );
}

function Metric({ icon, label, value }: { icon: React.ReactNode; label: string; value: number }) {
  return <article className="ng-metric-card"><span className="grid h-9 w-9 place-items-center rounded-xl bg-[rgba(20,100,81,.08)] text-[var(--ng-forest)]">{icon}</span><strong>{value}</strong><span className="text-xs font-extrabold uppercase tracking-[.12em] text-[var(--ng-subtle)]">{label}</span></article>;
}

function BookingCard({ booking, index, subject }: { booking: Booking; index: number; subject: string }) {
  const paymentPending = booking.status === "pending_payment";
  return (
    <motion.article layout initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index * .05, .25) }} className="ng-panel group overflow-hidden p-5 sm:p-6">
      <div className="grid gap-5 md:grid-cols-[auto_1fr_auto] md:items-center">
        <span className={`grid h-14 w-14 place-items-center rounded-2xl ${paymentPending ? "bg-[rgba(255,112,64,.12)] text-[var(--ng-accent-strong)]" : "bg-[rgba(20,100,81,.09)] text-[var(--ng-forest)]"}`}>{paymentPending ? <CreditCard /> : <CalendarClock />}</span>
        <div><div className="flex flex-wrap items-center gap-2"><span className="ng-status">{words(booking.resource_type)}</span><span className="ng-chip">{words(booking.status)}</span></div><h3 className="mt-3 text-lg font-black tracking-[-.035em]">{new Date(booking.starts_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })} → {new Date(booking.ends_at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</h3><p className="mt-1 truncate text-xs text-[var(--ng-muted)]">Reference {booking.id}</p></div>
        {paymentPending ? <Link href={`/checkout/${booking.id}?subject=${encodeURIComponent(subject)}`} className="ng-button !min-h-12">Continue to checkout <ArrowRight size={16} /></Link> : <span className="flex items-center gap-2 text-xs font-extrabold text-[var(--ng-success)]"><Sparkles size={15} /> Journey record ready</span>}
      </div>
    </motion.article>
  );
}
