import {
  ArrowRight,
  BedDouble,
  Bike,
  CarFront,
  Check,
  Compass,
  Droplets,
  Gauge,
  Home,
  MapPinned,
  Navigation,
  ParkingSquare,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UsersRound,
  Van,
  Wrench,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { DomainCard } from "@/components/domain-card";
import { JourneyComposer } from "@/components/journey-composer";
import { SiteHeader } from "@/components/site-header";
import { SpatialRoute } from "@/components/spatial-route";
import { TiltCard } from "@/components/tilt-card";

const domains = [
  ["PARK", "Parking that understands your vehicle, clearance and arrival constraints.", "/pilot/trips"],
  ["STAY", "Inclusive stays with privacy, comfort and quality trade-offs made explicit.", "/stays"],
  ["REFILL", "Freshness-labelled water, sanitation and essential traveller utilities.", "/pilot/trips"],
  ["REPAIR", "Reviewed mechanics, fuel and emergency-service intelligence along the road.", "/pilot/trips"],
  ["CONNECT", "Booking-backed messages, local context and communities designed around travel jobs.", "/pilot"],
  ["EXPLORE", "One route view across stays, services, safety, experiences and trusted support.", "/pilot/trips"],
] as const;

const personas = [
  { label: "Road trip", detail: "Fast route, trusted stops, flexible stays", icon: CarFront, href: "/pilot/trips?vehicle=car" },
  { label: "Camper / RV", detail: "Vehicle fit, parking geometry, utilities", icon: Van, href: "/pilot/trips?vehicle=campervan" },
  { label: "Motorcycle", detail: "Compact stops, route services, safe arrival", icon: Bike, href: "/pilot/trips?vehicle=motorcycle" },
  { label: "Family", detail: "Comfort, privacy and lower-friction arrivals", icon: UsersRound, href: "/stays" },
] as const;

const trust = [
  ["Identity", "Who the host or operator is", ShieldCheck],
  ["Property", "Authority and location evidence", Home],
  ["Vehicle fit", "Measurements and hard constraints", Gauge],
  ["Freshness", "When operational facts were last checked", RefreshCw],
] as const;

const lifecycle = [
  ["PLAN", "Shape the route around your vehicle and intent.", Compass],
  ["BOOK", "Understand fit, price and terms before committing.", ParkingSquare],
  ["TRAVEL", "Carry route context, stops and booking truth with you.", Navigation],
  ["VERIFY", "Confirm what changed and help the next traveller.", ShieldCheck],
  ["BELONG", "Keep useful routes, communities and travel history.", UsersRound],
] as const;

export default function HomePage() {
  return (
    <div className="relative overflow-hidden">
      <SiteHeader />
      <main id="main">
        <section className="ng-shell relative grid min-h-[calc(100vh-5.4rem)] items-center gap-6 pb-12 pt-10 lg:grid-cols-[.91fr_1.09fr] lg:pb-16 lg:pt-5">
          <div className="ng-hero-atmosphere" aria-hidden="true" />
          <div className="ng-ambient-blob left-[2%] top-[17%] h-40 w-40 bg-[rgba(255,112,64,.22)]" aria-hidden="true" />
          <div className="relative z-10">
            <span className="ng-kicker">India&apos;s road travel intelligence layer</span>
            <h1 className="ng-display mt-7 max-w-[11.5ch] text-[clamp(3.55rem,7.1vw,7.15rem)] leading-[.85]">
              Road travel, <span className="ng-text-gradient">made beautifully knowable.</span>
            </h1>
            <div className="ng-hero-rule mt-7" />
            <p className="mt-7 max-w-[38rem] text-base leading-7 text-[var(--ng-muted)] sm:text-lg sm:leading-8">
              A calm journey layer that understands your vehicle, route and trip intent—then brings compatible parking, disclosed stays, essentials, safety and local intelligence into one place.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/pilot/trips" className="ng-button !min-h-[3.55rem] !px-6">
                Build my journey <ArrowRight size={17} aria-hidden="true" />
              </Link>
              <Link href="/stays" className="ng-button-secondary !min-h-[3.55rem] !px-6">Explore stays</Link>
            </div>
            <div className="mt-9 flex flex-wrap gap-2.5">
              <span className="ng-chip"><Check size={13} className="text-[var(--ng-success)]" /> Route-aware search</span>
              <span className="ng-chip"><Check size={13} className="text-[var(--ng-success)]" /> Explainable fit</span>
              <span className="ng-chip"><Check size={13} className="text-[var(--ng-success)]" /> Layered trust</span>
              <span className="ng-chip"><Check size={13} className="text-[var(--ng-success)]" /> Offline-ready journeys</span>
            </div>
          </div>
          <div className="relative z-[5]"><SpatialRoute /></div>
        </section>

        <section className="ng-shell relative z-10 -mt-2 pb-20">
          <JourneyComposer />
        </section>

        <section className="ng-shell pb-24 sm:pb-28" aria-labelledby="persona-heading">
          <div className="grid gap-8 lg:grid-cols-[.72fr_1.28fr] lg:items-end">
            <div>
              <span className="ng-kicker">Your trip, not everybody&apos;s form</span>
              <h2 id="persona-heading" className="ng-display mt-5 max-w-[11ch] text-4xl leading-[.96] sm:text-6xl">Start with how you actually travel.</h2>
            </div>
            <p className="max-w-2xl text-base leading-8 text-[var(--ng-muted)] lg:justify-self-end">NomadGrid progressively reveals the controls that matter for your vehicle and trip instead of forcing every traveller through the same overloaded interface.</p>
          </div>
          <div className="mt-12 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {personas.map(({ label, detail, icon: Icon, href }, index) => (
              <TiltCard key={label} className="group rounded-[1.55rem]" intensity={6}>
                <Link href={href} className="ng-card-3d relative block min-h-56 overflow-hidden rounded-[1.55rem] border border-[var(--ng-border)] bg-[rgba(255,255,252,.82)] p-5 shadow-[var(--ng-shadow-sm)] backdrop-blur-xl">
                  <span className="ng-section-number [transform:translateZ(28px)]">0{index + 1}</span>
                  <span className="absolute right-4 top-4 grid h-12 w-12 place-items-center rounded-2xl bg-[var(--ng-forest-deep)] text-white shadow-xl transition-transform duration-500 group-hover:-rotate-6 group-hover:scale-110 [transform:translateZ(38px)]"><Icon size={21} /></span>
                  <div className="absolute -bottom-20 -right-14 h-44 w-44 rounded-full bg-[rgba(255,112,64,.1)] blur-2xl transition-transform duration-700 group-hover:-translate-x-5 group-hover:-translate-y-5" />
                  <div className="relative mt-20 [transform:translateZ(24px)]"><h3 className="text-xl font-black tracking-[-.04em]">{label}</h3><p className="mt-2 text-sm leading-6 text-[var(--ng-muted)]">{detail}</p></div>
                  <ArrowRight className="absolute bottom-5 right-5 text-[var(--ng-forest)] transition-transform group-hover:translate-x-1" size={17} />
                </Link>
              </TiltCard>
            ))}
          </div>
        </section>

        <section className="ng-dark-panel relative overflow-hidden py-24 sm:py-28">
          <div className="ng-orbit-grid absolute inset-0 opacity-70" aria-hidden="true" />
          <div className="ng-shell relative z-10">
            <div className="grid gap-10 lg:grid-cols-[.85fr_1.15fr] lg:items-end">
              <div><span className="ng-kicker !text-[#ff9b72]">Trust you can inspect</span><h2 className="ng-display mt-5 max-w-[11ch] text-4xl leading-[.96] sm:text-6xl">No single badge pretending to mean everything.</h2></div>
              <p className="max-w-2xl text-base leading-8 text-white/62 lg:justify-self-end">Identity, property authority, vehicle compatibility and operational freshness are separate facts. See what was checked, what is current and what remains a limitation.</p>
            </div>
            <div className="mt-14 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              {trust.map(([label, detail, Icon], index) => (
                <TiltCard key={label} className="group rounded-[1.45rem]" intensity={5}>
                  <article className="relative min-h-52 overflow-hidden rounded-[1.45rem] border border-white/12 bg-white/[.055] p-5 backdrop-blur-xl [transform-style:preserve-3d]">
                    <div className="flex items-center justify-between [transform:translateZ(30px)]"><span className="text-[10px] font-black tracking-[.16em] text-white/35">0{index + 1}</span><span className="grid h-10 w-10 place-items-center rounded-xl border border-white/12 bg-white/8 text-[#ff9b72]"><Icon size={18} /></span></div>
                    <div className="mt-14 [transform:translateZ(25px)]"><h3 className="text-xl font-black">{label}</h3><p className="mt-2 text-sm leading-6 text-white/50">{detail}</p></div>
                  </article>
                </TiltCard>
              ))}
            </div>

            <div className="journey-preview mt-16">
              <div className="journey-preview__bar"><span className="flex items-center gap-2"><span className="ng-dot !bg-[#70dfa9]" /> Journey intelligence</span><span className="hidden text-white/35 sm:inline">Route context · fit · freshness</span><span className="rounded-full bg-white/8 px-3 py-1 text-[10px] text-white/55">INSPECTABLE</span></div>
              <div className="journey-preview__body">
                <aside className="journey-preview__timeline">
                  <JourneyStop icon={<Navigation size={14} fill="currentColor" />} meta="Now" title="Route context active" text="Vehicle and trip intent applied" active />
                  <JourneyStop icon={<Droplets size={14} />} meta="82 km · +4 min" title="Water & sanitation" text="Freshness checked recently" />
                  <JourneyStop icon={<BedDouble size={14} />} meta="241 km · +7 min" title="Disclosed stay" text="Privacy and fit facts separated" />
                  <JourneyStop icon={<Wrench size={14} />} meta="368 km · +2 min" title="Roadside service" text="Reachability explained" />
                </aside>
                <div className="journey-preview__map ng-grid-pattern ng-topographic">
                  <svg viewBox="0 0 700 440" fill="none" aria-hidden="true"><path d="M53 383 C150 340 86 245 216 250 C365 258 315 138 460 160 C570 177 576 68 663 55" stroke="#ff7438" strokeOpacity=".17" strokeWidth="25"/><path className="ng-route-line ng-route-glow" d="M53 383 C150 340 86 245 216 250 C365 258 315 138 460 160 C570 177 576 68 663 55" stroke="#ff966b" strokeWidth="7" strokeLinecap="round"/></svg>
                  <span className="journey-preview__pin left-[28%] top-[49%]"><Droplets size={14} /></span><span className="journey-preview__pin left-[58%] top-[29%]"><BedDouble size={14} /></span><span className="journey-preview__pin right-[12%] top-[12%]"><Wrench size={14} /></span>
                  <div className="journey-preview__insight"><Sparkles size={14} /><span><small>ROUTE INSIGHT</small><strong>Relevant stops, not map clutter</strong></span></div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="ng-shell py-24 sm:py-32" aria-label="NomadGrid product domains">
          <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-end">
            <div><span className="ng-kicker">One connected system</span><h2 className="ng-display mt-5 max-w-[13ch] text-4xl leading-none sm:text-6xl">Everything the road can ask of you.</h2></div>
            <p className="max-w-sm text-sm leading-7 text-[var(--ng-muted)]">Purpose-built domains over one identity, trust, booking, payment and route foundation.</p>
          </div>
          <div className="mt-14 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {domains.map(([title, description, href], index) => <DomainCard key={title} title={title} description={description} href={href} index={index} status="foundation" />)}
          </div>
        </section>

        <section className="ng-shell pb-24 sm:pb-32">
          <div className="grid gap-10 lg:grid-cols-[.75fr_1.25fr] lg:items-start">
            <div className="lg:sticky lg:top-28"><span className="ng-kicker">Full trip lifecycle</span><h2 className="ng-display mt-5 max-w-[10ch] text-4xl leading-[.98] sm:text-6xl">Useful before, during and after the booking.</h2><p className="mt-5 max-w-md leading-7 text-[var(--ng-muted)]">Travel utility should not disappear once checkout is complete.</p></div>
            <div className="grid gap-3">
              {lifecycle.map(([label, detail, Icon], index) => (
                <article key={label} className="ng-panel group grid gap-4 p-5 sm:grid-cols-[auto_1fr_auto] sm:items-center">
                  <span className="grid h-12 w-12 place-items-center rounded-2xl bg-[rgba(20,100,81,.075)] text-[var(--ng-forest)] transition-transform duration-300 group-hover:scale-105"><Icon size={20} /></span>
                  <div><span className="text-[10px] font-black tracking-[.16em] text-[var(--ng-subtle)]">0{index + 1} · {label}</span><h3 className="mt-1 text-lg font-black tracking-[-.035em]">{detail}</h3></div>
                  <ArrowRight size={18} className="hidden text-[var(--ng-subtle)] transition-transform group-hover:translate-x-1 sm:block" />
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="ng-shell pb-24 sm:pb-32">
          <div className="relative overflow-hidden rounded-[2.35rem] bg-[linear-gradient(135deg,#e45b29,#bc3f16)] px-6 py-12 text-white shadow-[0_38px_90px_rgba(142,48,15,.22)] sm:px-12 sm:py-16 lg:px-16">
            <div className="ng-orbit-grid absolute inset-0 opacity-50" />
            <div className="absolute -right-20 -top-28 h-96 w-96 rounded-full border-[70px] border-white/8" />
            <div className="relative grid gap-10 lg:grid-cols-[1fr_auto] lg:items-end">
              <div><span className="flex items-center gap-2 text-xs font-bold uppercase tracking-[.15em] text-white/70"><MapPinned size={15} /> Journey workspace</span><h2 className="ng-display mt-5 max-w-[13ch] text-4xl leading-none sm:text-6xl">Put the whole road in context.</h2><p className="mt-5 max-w-xl leading-7 text-white/74">Start with a route, then reveal only the parking, stays, services and safety context that belongs to that journey.</p></div>
              <Link href="/pilot/trips" className="inline-flex min-h-14 items-center justify-center gap-3 rounded-full bg-white px-7 text-sm font-extrabold text-[#973312] shadow-xl transition-transform hover:-translate-y-1">Build a journey <ArrowRight size={17} /></Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[var(--ng-border)] py-10">
        <div className="ng-shell flex flex-col justify-between gap-5 text-sm text-[var(--ng-muted)] sm:flex-row sm:items-center">
          <span className="font-bold text-[var(--ng-ink)]">NOMADGRID <span className="font-normal text-[var(--ng-muted)]">/ The road ahead, made knowable.</span></span>
          <div className="flex flex-wrap gap-5"><Link href="/stays">Stays</Link><Link href="/bookings">Bookings</Link><Link href="/safety">Safety</Link><Link href="/professional">Hosts</Link></div>
        </div>
      </footer>
    </div>
  );
}

function JourneyStop({ icon, meta, title, text, active = false }: { icon: ReactNode; meta: string; title: string; text: string; active?: boolean }) {
  return <div className={`journey-preview__stop ${active ? "journey-preview__stop--active" : ""}`}><span className="journey-preview__node">{icon}</span><div><small>{meta}</small><strong>{title}</strong><p><ShieldCheck size={11} /> {text}</p></div></div>;
}
