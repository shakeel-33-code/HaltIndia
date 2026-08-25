import { ArrowRight, BedDouble, Check, Fuel, Navigation, ShieldCheck, Sparkles, Wrench } from "lucide-react";
import Link from "next/link";

import { DomainCard } from "@/components/domain-card";
import { JourneyComposer } from "@/components/journey-composer";
import { SiteHeader } from "@/components/site-header";
import { SpatialRoute } from "@/components/spatial-route";

const domains = [
  ["PARK", "Parking that understands your vehicle, clearance and arrival constraints.", "/pilot/trips"],
  ["STAY", "Inclusive stays with privacy, comfort and quality trade-offs made explicit.", "/stays"],
  ["REFILL", "Freshness-labelled water, sanitation and essential traveller utilities.", "/pilot/trips"],
  ["REPAIR", "Reviewed mechanics, fuel and emergency-service intelligence along the road.", "/pilot/trips"],
  ["CONNECT", "Booking-backed messages, local context and communities designed around travel jobs.", "/pilot"],
  ["EXPLORE", "One route view across stays, services, safety, experiences and trusted support.", "/pilot/trips"],
] as const;

export default function HomePage() {
  return (
    <div className="relative overflow-hidden">
      <SiteHeader />
      <main id="main">
        <section className="ng-shell relative grid min-h-[calc(100vh-5.6rem)] items-center gap-8 pb-16 pt-14 lg:grid-cols-[.92fr_1.08fr] lg:pb-20 lg:pt-8">
          <div className="relative z-10">
            <span className="ng-kicker">India&apos;s road travel intelligence layer</span>
            <h1 className="ng-display mt-7 max-w-[12ch] text-[clamp(3.5rem,7vw,6.9rem)] leading-[.88]">
              Road travel, <span className="relative text-[var(--ng-forest)]">beautifully<span className="absolute -bottom-2 left-0 h-1 w-full rounded-full bg-[var(--ng-accent)]" /></span> connected.
            </h1>
            <p className="mt-8 max-w-[36rem] text-base leading-7 text-[var(--ng-muted)] sm:text-lg sm:leading-8">
              Build a route that knows your vehicle and brings verified stays, parking, essentials, safety and local intelligence into one calm journey.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/pilot/trips" className="ng-button !min-h-[3.45rem] !px-6">
                Plan your first journey <ArrowRight size={17} aria-hidden="true" />
              </Link>
              <Link href="/stays" className="ng-button-secondary !min-h-[3.45rem] !px-6">Explore stays</Link>
            </div>
            <div className="mt-10 flex flex-wrap gap-x-6 gap-y-3 text-xs font-bold text-[var(--ng-muted)]">
              <span className="flex items-center gap-2"><Check size={14} className="text-[var(--ng-success)]" /> Route-aware search</span>
              <span className="flex items-center gap-2"><Check size={14} className="text-[var(--ng-success)]" /> Explainable fit</span>
              <span className="flex items-center gap-2"><Check size={14} className="text-[var(--ng-success)]" /> Privacy by design</span>
            </div>
          </div>
          <SpatialRoute />
        </section>

        <section className="ng-shell relative z-10 -mt-3 pb-24">
          <JourneyComposer />
        </section>

        <section className="border-y border-white/50 bg-[var(--ng-forest-deep)] py-24 text-white">
          <div className="ng-shell">
            <div className="grid gap-10 lg:grid-cols-[.85fr_1.15fr] lg:items-end">
              <div>
                <span className="ng-kicker !text-[#ff9b72]">Intelligence you can inspect</span>
                <h2 className="ng-display mt-5 max-w-[11ch] text-4xl leading-[.98] sm:text-6xl">Confidence for every kilometre.</h2>
              </div>
              <p className="max-w-2xl text-base leading-8 text-white/62 lg:justify-self-end">NomadGrid does not hide important decisions behind a score. It shows what was verified, how fresh it is, whether your vehicle fits, and why a result belongs on your route.</p>
            </div>
            <div className="journey-preview mt-16">
              <div className="journey-preview__bar"><span className="flex items-center gap-2"><span className="ng-dot !bg-[#70dfa9]" /> Live journey intelligence</span><span className="hidden text-white/35 sm:inline">Pune → Panaji · NH48</span><span className="rounded-full bg-white/8 px-3 py-1 text-[10px] text-white/55">446 KM</span></div>
              <div className="journey-preview__body">
                <aside className="journey-preview__timeline">
                  <div className="journey-preview__stop journey-preview__stop--active"><span className="journey-preview__node"><Navigation size={14} fill="currentColor" /></span><div><small>Now</small><strong>Katraj, Pune</strong><p>Route started · traffic normal</p></div></div>
                  <div className="journey-preview__stop"><span className="journey-preview__node"><Fuel size={14} /></span><div><small>82 km · +4 min</small><strong>Highway fuel & water</strong><p><ShieldCheck size={11} /> Confirmed open 2h ago</p></div></div>
                  <div className="journey-preview__stop"><span className="journey-preview__node"><BedDouble size={14} /></span><div><small>241 km · +7 min</small><strong>Western Ghats homestay</strong><p><ShieldCheck size={11} /> Vehicle fit confirmed</p></div></div>
                  <div className="journey-preview__stop"><span className="journey-preview__node"><Wrench size={14} /></span><div><small>368 km · +2 min</small><strong>Roadside mechanic</strong><p><ShieldCheck size={11} /> Community verified</p></div></div>
                </aside>
                <div className="journey-preview__map ng-grid-pattern">
                  <div className="journey-preview__terrain journey-preview__terrain--one" />
                  <div className="journey-preview__terrain journey-preview__terrain--two" />
                  <svg viewBox="0 0 700 440" fill="none" aria-hidden="true"><path d="M53 383 C150 340 86 245 216 250 C365 258 315 138 460 160 C570 177 576 68 663 55" stroke="#ff7438" strokeOpacity=".17" strokeWidth="25"/><path className="ng-route-line" d="M53 383 C150 340 86 245 216 250 C365 258 315 138 460 160 C570 177 576 68 663 55" stroke="#ff966b" strokeWidth="7" strokeLinecap="round"/><circle cx="53" cy="383" r="9" fill="white" stroke="#ff7438" strokeWidth="5"/><circle cx="663" cy="55" r="9" fill="white" stroke="#ff7438" strokeWidth="5"/></svg>
                  <span className="journey-preview__pin left-[29%] top-[48%]"><Fuel size={14} /></span><span className="journey-preview__pin left-[58%] top-[29%]"><BedDouble size={14} /></span><span className="journey-preview__pin right-[12%] top-[12%]"><Wrench size={14} /></span>
                  <div className="journey-preview__insight"><Sparkles size={14} /><span><small>ROUTE INSIGHT</small><strong>3 trusted stops fit your trip</strong></span></div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="ng-shell py-24 sm:py-32" aria-label="NomadGrid product domains">
          <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-end">
            <div><span className="ng-kicker">One connected system</span><h2 className="ng-display mt-5 max-w-[13ch] text-4xl leading-none sm:text-6xl">Everything the road can ask of you.</h2></div>
            <p className="max-w-sm text-sm leading-7 text-[var(--ng-muted)]">Six purposeful layers. One trusted identity, booking and payment foundation underneath.</p>
          </div>
          <div className="mt-14 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {domains.map(([title, description, href], index) => <DomainCard key={title} title={title} description={description} href={href} index={index} status={index < 2 ? "foundation" : "planned"} />)}
          </div>
        </section>

        <section className="ng-shell pb-24 sm:pb-32">
          <div className="relative overflow-hidden rounded-[2.2rem] bg-[#df5b29] px-6 py-12 text-white sm:px-12 sm:py-16 lg:px-16">
            <div className="absolute -right-24 -top-32 h-96 w-96 rounded-full border-[70px] border-white/8" />
            <div className="relative grid gap-10 lg:grid-cols-[1fr_auto] lg:items-end">
              <div><span className="flex items-center gap-2 text-xs font-bold uppercase tracking-[.15em] text-white/70"><Sparkles size={15} /> Corridor pilot</span><h2 className="ng-display mt-5 max-w-[13ch] text-4xl leading-none sm:text-6xl">Help shape the first journeys.</h2><p className="mt-5 max-w-xl leading-7 text-white/74">Create a measured travel profile, calculate a real route and turn every gap into evidence for a stronger network.</p></div>
              <Link href="/pilot" className="inline-flex min-h-14 items-center justify-center gap-3 rounded-full bg-white px-7 text-sm font-extrabold text-[#9f3712] shadow-xl transition-transform hover:-translate-y-1">Open the pilot <ArrowRight size={17} /></Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[var(--ng-border)] py-10">
        <div className="ng-shell flex flex-col justify-between gap-5 text-sm text-[var(--ng-muted)] sm:flex-row sm:items-center">
          <span className="font-bold text-[var(--ng-ink)]">NOMADGRID <span className="font-normal text-[var(--ng-muted)]">/ The road ahead, made knowable.</span></span>
          <div className="flex gap-5"><Link href="/stays">Stays</Link><Link href="/pilot">Pilot</Link><Link href="/pilot/ops">Operations</Link></div>
        </div>
      </footer>
    </div>
  );
}
