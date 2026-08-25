/* Dynamic sanitized-media origins are controlled by the API and cannot be statically allow-listed. */
/* eslint-disable @next/next/no-img-element */
"use client";

import type { PublicStayMedia, ReviewResponse, StayAvailabilityItem, StayPublicItem } from "@nomadgrid/api-client";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, Bath, BedDouble, CalendarDays, Check, ChevronRight, Clock3, CloudSun, Heart, LoaderCircle, LockKeyhole, MapPin, MessageCircle, ShieldCheck, Sparkles, Star } from "lucide-react";
import Link from "next/link";
import { use, useEffect, useState } from "react";

import { Brand } from "@/components/brand";
import { apiClient, browserAuthOptions, getApiErrorMessage } from "@/lib/api-client";

function futureDate(offset: number) {
  const date = new Date();
  date.setDate(date.getDate() + offset);
  return date.toISOString().slice(0, 10);
}

function words(value: string) {
  return value.replaceAll("_", " ");
}

function money(currency: string, minor: number) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 0 }).format(minor / 100);
}

export default function StayDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [stay, setStay] = useState<StayPublicItem | null>(null);
  const [media, setMedia] = useState<PublicStayMedia[]>([]);
  const [reviews, setReviews] = useState<ReviewResponse[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [startsOn, setStartsOn] = useState(() => futureDate(7));
  const [endsOn, setEndsOn] = useState(() => futureDate(9));
  const [guests, setGuests] = useState("2");
  const [availability, setAvailability] = useState<StayAvailabilityItem[] | null>(null);
  const [checking, setChecking] = useState(false);
  const [booking, setBooking] = useState(false);
  const [bookingStatus, setBookingStatus] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const [stayResult, mediaResult, reviewResult] = await Promise.all([
          apiClient.getPublicStay(id, { signal: controller.signal }),
          apiClient.listPublicStayMedia(id, { signal: controller.signal }).catch(() => []),
          apiClient.list_stay_reviews_v1_search_stays__stay_id__reviews_get(id, 12, null, { signal: controller.signal }).catch(() => ({ items: [] })),
        ]);
        setStay(stayResult);
        setMedia(mediaResult);
        setReviews(reviewResult.items);
      } catch (reason) {
        if (!controller.signal.aborted) setError(getApiErrorMessage(reason, "Stay could not be loaded."));
      }
    }
    void load();
    return () => controller.abort();
  }, [id]);

  async function checkAvailability() {
    setChecking(true);
    setActionError(null);
    setBookingStatus(null);
    try {
      const result = await apiClient.getPublicStayAvailability(
        id,
        `${startsOn}T12:00:00Z`,
        `${endsOn}T12:00:00Z`,
        Number(guests),
      );
      setAvailability(result);
    } catch (reason) {
      setActionError(getApiErrorMessage(reason, "Availability could not be checked."));
    } finally {
      setChecking(false);
    }
  }

  async function reserve() {
    const unit = availability?.find((item) => item.available && item.max_guests >= Number(guests));
    if (!unit) return;
    setBooking(true);
    setActionError(null);
    try {
      const auth = browserAuthOptions();
      const hold = await apiClient.createMyHold({ inventory_unit_id: unit.inventory_unit_id, starts_at: `${startsOn}T12:00:00Z`, ends_at: `${endsOn}T12:00:00Z` }, auth);
      const result = await apiClient.createMyBooking({ hold_id: hold.id, guest_count: Number(guests) }, auth);
      setBookingStatus(result.status === "pending_host" ? "Request sent. The host now has time to respond." : "Stay held. Continue to payment from your booking.");
    } catch (reason) {
      setActionError(getApiErrorMessage(reason, "We could not start this booking. Complete traveller onboarding and try again."));
    } finally {
      setBooking(false);
    }
  }

  if (error) return <ErrorView message={error} />;
  if (!stay) return <LoadingView />;

  const nights = Math.max(1, Math.round((new Date(endsOn).getTime() - new Date(startsOn).getTime()) / 86_400_000));
  const availableUnit = availability?.some((item) => item.available && item.max_guests >= Number(guests));
  const averageRating = reviews.length ? reviews.reduce((total, review) => total + review.rating, 0) / reviews.length : null;

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b border-[var(--ng-border)] bg-[rgba(241,239,232,.84)] backdrop-blur-2xl">
        <nav className="ng-shell flex h-[4.8rem] items-center justify-between"><Brand /><div className="flex items-center gap-2"><button className="ng-button-secondary !min-h-11 !w-11 !p-0" aria-label="Save this stay"><Heart size={18} /></button><Link href="/stays" className="ng-button-secondary"><ArrowLeft size={15} /> All stays</Link></div></nav>
      </header>

      <main id="main" className="pb-24">
        <section className="ng-shell pt-7">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3"><Link href="/stays" className="flex items-center gap-2 text-xs font-bold text-[var(--ng-muted)] hover:text-[var(--ng-ink)]"><ArrowLeft size={14} /> Back to discovery</Link><span className="ng-status"><ShieldCheck size={13} className="text-[var(--ng-success)]" /> Approved public listing</span></div>
          <MediaGallery stay={stay} media={media} />
        </section>

        <section className="ng-shell mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_23rem] lg:items-start">
          <div>
            <div className="border-b border-[var(--ng-border)] pb-8">
              <div className="flex flex-wrap items-start justify-between gap-5"><div><span className="ng-kicker">{words(stay.quality_tier)} · {words(stay.stay_type)}</span><h1 className="ng-display mt-4 max-w-[15ch] text-4xl leading-[.98] sm:text-6xl">{stay.title}</h1><p className="mt-4 flex items-center gap-2 text-sm text-[var(--ng-muted)]"><MapPin size={16} className="text-[var(--ng-accent-strong)]" /> {stay.city}, {stay.region}, {stay.country_code}</p></div>{averageRating ? <div className="rounded-2xl border border-[var(--ng-border)] bg-white/60 px-4 py-3 text-right"><span className="flex items-center gap-1 text-lg font-extrabold"><Star size={17} fill="var(--ng-gold)" className="text-[var(--ng-gold)]" /> {averageRating.toFixed(1)}</span><span className="text-[10px] text-[var(--ng-muted)]">{reviews.length} verified reviews</span></div> : null}</div>
              <div className="mt-7 flex items-start gap-3 rounded-[1.2rem] border border-[var(--ng-lake)]/15 bg-[var(--ng-lake)]/[.055] p-4"><LockKeyhole className="mt-0.5 shrink-0 text-[var(--ng-lake)]" size={18} /><div><strong className="text-sm">Neighbourhood-level location</strong><p className="mt-1 text-xs leading-5 text-[var(--ng-muted)]">The map location is intentionally approximate. Exact address and arrival instructions unlock only for a confirmed booking.</p></div></div>
            </div>

            <section className="py-9"><span className="ng-kicker">What is disclosed</span><h2 className="mt-4 text-3xl font-bold tracking-[-.045em]">Know the stay before you arrive.</h2><div className="mt-7 grid gap-3 sm:grid-cols-2"><Disclosure icon={BedDouble} title="Room privacy" value={stay.room_privacy} /><Disclosure icon={Bath} title="Bathroom access" value={stay.bathroom_privacy} /><Disclosure icon={CloudSun} title="Climate comfort" value={stay.climate_comfort} /><Disclosure icon={Clock3} title="Booking mode" value={stay.booking_mode} /></div></section>

            <section className="border-t border-[var(--ng-border)] py-9"><span className="ng-kicker">Trust, explained</span><div className="mt-6 grid gap-4 sm:grid-cols-3"><TrustItem title="Current approval" detail="This listing passed its current revision review." /><TrustItem title="Clear trade-offs" detail="Privacy, sanitation and climate facts are disclosed." /><TrustItem title="Protected location" detail="Residential arrival details stay private until booking." /></div></section>

            <section className="border-t border-[var(--ng-border)] py-9"><div className="flex items-end justify-between gap-4"><div><span className="ng-kicker">Traveller reviews</span><h2 className="mt-3 text-3xl font-bold tracking-[-.045em]">From completed journeys.</h2></div><span className="text-xs text-[var(--ng-muted)]">Booking-backed only</span></div>{reviews.length ? <div className="mt-7 grid gap-4 md:grid-cols-2">{reviews.map((review) => <article key={review.id} className="ng-panel p-5"><div className="flex items-center justify-between"><strong className="text-sm">{review.author_display_name ?? "Verified traveller"}</strong><span className="flex items-center gap-1 text-xs font-bold"><Star size={13} fill="var(--ng-gold)" className="text-[var(--ng-gold)]" /> {review.rating}/5</span></div><p className="mt-4 text-sm leading-6 text-[var(--ng-muted)]">{review.body ?? "Rating submitted after a completed booking."}</p></article>)}</div> : <div className="mt-6 rounded-[1.3rem] border border-dashed border-[var(--ng-border-strong)] p-7 text-sm text-[var(--ng-muted)]">No public booking-backed reviews yet. NomadGrid never manufactures social proof.</div>}</section>
          </div>

          <aside className="ng-panel top-24 p-5 shadow-[var(--ng-shadow-md)] lg:sticky" aria-label="Check availability and reserve">
            <div className="flex items-end justify-between"><div><strong className="text-2xl">{money(stay.currency, stay.nightly_rate_minor)}</strong><span className="text-xs text-[var(--ng-muted)]"> / night</span></div><span className="ng-status">{words(stay.booking_mode)}</span></div>
            <div className="mt-5 grid grid-cols-2 overflow-hidden rounded-[1rem] border border-[var(--ng-border-strong)]">
              <label className="ng-label border-r border-[var(--ng-border)] p-3">Check in<input className="w-full bg-transparent text-xs font-bold outline-none" type="date" min={futureDate(1)} value={startsOn} onChange={(event) => { setStartsOn(event.target.value); setAvailability(null); }} /></label>
              <label className="ng-label p-3">Check out<input className="w-full bg-transparent text-xs font-bold outline-none" type="date" min={startsOn} value={endsOn} onChange={(event) => { setEndsOn(event.target.value); setAvailability(null); }} /></label>
              <label className="ng-label col-span-2 border-t border-[var(--ng-border)] p-3">Guests<select className="w-full bg-transparent text-xs font-bold outline-none" value={guests} onChange={(event) => { setGuests(event.target.value); setAvailability(null); }}>{[1,2,3,4,5,6,7,8].map((count) => <option key={count} value={count}>{count} {count === 1 ? "guest" : "guests"}</option>)}</select></label>
            </div>
            {availability === null ? <button onClick={() => void checkAvailability()} disabled={checking || !startsOn || !endsOn} className="ng-button mt-4 w-full">{checking ? <><LoaderCircle className="animate-spin" size={17} /> Checking</> : <><CalendarDays size={17} /> Check availability</>}</button> : null}
            {availability !== null ? <div className="mt-4"><div className={`rounded-xl p-3 text-xs font-bold ${availableUnit ? "bg-[var(--ng-success)]/10 text-[var(--ng-success)]" : "bg-[var(--ng-danger)]/10 text-[var(--ng-danger)]"}`}>{availableUnit ? "Available for these dates" : "No suitable unit is available"}</div>{availableUnit ? <button onClick={() => void reserve()} disabled={booking} className="ng-button mt-3 w-full">{booking ? <><LoaderCircle className="animate-spin" size={17} /> Creating booking</> : <>{stay.booking_mode === "request" ? "Send booking request" : "Reserve this stay"} <ChevronRight size={17} /></>}</button> : <button onClick={() => setAvailability(null)} className="ng-button-secondary mt-3 w-full">Change dates</button>}</div> : null}
            <AnimatePresence>{bookingStatus ? <motion.div role="status" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-4 rounded-xl bg-[var(--ng-success)]/10 p-3 text-xs font-bold text-[var(--ng-success)]">{bookingStatus}</motion.div> : null}{actionError ? <motion.div role="alert" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-4 rounded-xl bg-[var(--ng-danger)]/10 p-3 text-xs leading-5 text-[var(--ng-danger)]">{actionError}<Link href="/pilot/onboarding" className="mt-2 flex items-center gap-1 font-extrabold underline">Open traveller onboarding <ChevronRight size={13} /></Link></motion.div> : null}</AnimatePresence>
            <div className="mt-5 border-t border-[var(--ng-border)] pt-4 text-xs"><div className="flex justify-between py-1.5 text-[var(--ng-muted)]"><span>{money(stay.currency, stay.nightly_rate_minor)} × {nights} nights</span><span>{money(stay.currency, stay.nightly_rate_minor * nights)}</span></div><div className="mt-2 flex justify-between font-extrabold"><span>Estimated stay total</span><span>{money(stay.currency, stay.nightly_rate_minor * nights)}</span></div><p className="mt-3 text-[10px] leading-4 text-[var(--ng-muted)]">The server confirms authoritative price and cancellation terms before payment.</p></div>
          </aside>
        </section>
      </main>
    </div>
  );
}

function MediaGallery({ stay, media }: { stay: StayPublicItem; media: PublicStayMedia[] }) {
  if (!media.length) return <div className="relative grid aspect-[2.2] min-h-72 place-items-center overflow-hidden rounded-[2rem] bg-[radial-gradient(circle_at_30%_20%,rgba(255,161,105,.45),transparent_30%),linear-gradient(145deg,#2d7160,#0d332b)] text-white shadow-[var(--ng-shadow-md)]"><div className="text-center"><Sparkles className="mx-auto mb-3 text-white/45" size={40} /><strong className="text-xl">Verified media is being prepared</strong><p className="mt-2 text-xs text-white/60">Only sanitized public images appear here.</p></div></div>;
  return <section aria-label="Sanitized public stay photos" className="grid max-h-[38rem] min-h-[24rem] grid-cols-1 gap-2 overflow-hidden rounded-[2rem] sm:grid-cols-2 sm:grid-rows-2">{media.slice(0, 5).map((item, index) => <img key={item.id} src={item.url} alt={`${stay.title} - ${item.purpose}`} className={`h-full min-h-0 w-full object-cover transition-transform duration-700 hover:scale-[1.02] ${index === 0 ? "sm:row-span-2" : ""}`} />)}</section>;
}

function Disclosure({ icon: Icon, title, value }: { icon: typeof BedDouble; title: string; value: string }) {
  return <article className="ng-panel flex items-center gap-4 p-4"><span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[#edf0e9] text-[var(--ng-forest)]"><Icon size={19} /></span><div><p className="text-[10px] font-extrabold uppercase tracking-[.1em] text-[var(--ng-subtle)]">{title}</p><p className="mt-1 text-sm font-bold capitalize">{words(value)}</p></div></article>;
}

function TrustItem({ title, detail }: { title: string; detail: string }) {
  return <article><span className="grid h-10 w-10 place-items-center rounded-full bg-[var(--ng-success)]/10 text-[var(--ng-success)]"><Check size={17} strokeWidth={3} /></span><h3 className="mt-4 text-sm font-extrabold">{title}</h3><p className="mt-2 text-xs leading-5 text-[var(--ng-muted)]">{detail}</p></article>;
}

function LoadingView() {
  return <main id="main" className="ng-shell py-8"><div className="flex h-14 items-center"><Brand /></div><div className="mt-5 aspect-[2.2] min-h-72 animate-pulse rounded-[2rem] bg-white/55" /><div className="mt-8 h-12 w-2/3 animate-pulse rounded-xl bg-white/60" /><div className="mt-4 h-5 w-1/3 animate-pulse rounded-lg bg-white/60" /></main>;
}

function ErrorView({ message }: { message: string }) {
  return <main id="main" className="ng-shell grid min-h-screen place-items-center py-12"><div className="ng-panel max-w-lg p-8 text-center"><MessageCircle className="mx-auto text-[var(--ng-danger)]" size={34} /><h1 className="mt-5 text-3xl font-bold">This stay is not available</h1><p role="alert" className="mt-3 text-sm leading-6 text-[var(--ng-muted)]">{message}</p><Link href="/stays" className="ng-button mt-6"><ArrowLeft size={15} /> Return to stays</Link></div></main>;
}
