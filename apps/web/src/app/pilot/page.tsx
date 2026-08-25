"use client";

import type { PilotConfigResponse } from "@nomadgrid/api-client";
import { motion } from "motion/react";
import { ArrowRight, CheckCircle2, Compass, Gauge, MapPinned, Route, Sparkles, Warehouse } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { PilotNav } from "@/components/pilot-nav";
import { apiClient, getApiErrorMessage } from "@/lib/api-client";
import { recordPilotEvent } from "@/lib/pilot-api";

const steps = [
  ["01", "Build your travel profile", "Add only the identity and measured vehicle facts needed for trustworthy matching.", Compass],
  ["02", "Create a real journey", "Calculate a route snapshot between two places with your vehicle in context.", Route],
  ["03", "Discover the corridor", "Reveal verified stays, parking, essentials and safety signals near the route.", MapPinned],
  ["04", "Turn gaps into evidence", "Escalate missing supply or trust failures to the supervised operations team.", Gauge],
] as const;

export default function PilotPage() {
  const [config, setConfig] = useState<PilotConfigResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void recordPilotEvent("landing_view", "success", "pilot_home");
    void apiClient.getPilotConfig({ signal: controller.signal }).then(setConfig).catch((reason) => {
      if (!controller.signal.aborted) setError(getApiErrorMessage(reason, "Launch configuration is unavailable."));
    });
    return () => controller.abort();
  }, []);

  return (
    <div className="min-h-screen bg-[var(--ng-forest-deep)] text-white">
      <PilotNav />
      <main id="main">
        <section className="ng-shell relative grid min-h-[44rem] items-center gap-12 overflow-hidden py-16 lg:grid-cols-[1.05fr_.95fr] lg:py-20">
          <div className="absolute left-[48%] top-[5%] h-[35rem] w-[35rem] rounded-full bg-[var(--ng-accent)]/10 blur-[100px]" />
          <motion.div className="relative z-10" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .65 }}>
            <span className="ng-kicker !text-[#ff9b72]">Supervised corridor pilot</span>
            <h1 className="ng-display mt-7 max-w-[12ch] text-5xl leading-[.91] sm:text-7xl">Plan, verify and supervise the first real journeys.</h1>
            <p className="mt-7 max-w-2xl text-base leading-8 text-white/60">A live proving ground for NomadGrid&apos;s route, trust and marketplace foundations. Every successful journey builds confidence; every failure becomes operating evidence.</p>
            <div className="mt-9 flex flex-wrap gap-3"><Link href="/pilot/onboarding" className="inline-flex min-h-14 items-center gap-2 rounded-full bg-white px-6 text-sm font-extrabold text-[var(--ng-forest-deep)] shadow-xl transition-transform hover:-translate-y-1">Start pilot onboarding <ArrowRight size={17} /></Link><Link href="/pilot/trips" className="inline-flex min-h-14 items-center gap-2 rounded-full border border-white/18 px-6 text-sm font-extrabold text-white transition-colors hover:bg-white/10">Open journey console</Link></div>
          </motion.div>

          <motion.div className="relative min-h-[28rem] [perspective:1000px]" initial={{ opacity: 0, scale: .94 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: .18, duration: .8 }}>
            <div className="absolute inset-[5%_2%_3%_7%] overflow-hidden rounded-[2rem] border border-white/15 bg-[#16483c] shadow-[0_40px_100px_rgba(0,0,0,.35)] [transform:rotateX(7deg)_rotateY(-8deg)]">
              <div className="ng-grid-pattern absolute inset-0" />
              <svg className="absolute inset-0 h-full w-full" viewBox="0 0 600 500" fill="none" aria-hidden="true"><path d="M40 410 C170 370 110 230 270 254 C410 274 395 80 565 105" stroke="#FF7438" strokeWidth="18" strokeOpacity=".18"/><path className="ng-route-line" d="M40 410 C170 370 110 230 270 254 C410 274 395 80 565 105" stroke="#FFB18D" strokeWidth="6" strokeLinecap="round"/><circle cx="40" cy="410" r="9" fill="white" stroke="#FF7438" strokeWidth="5"/><circle cx="565" cy="105" r="9" fill="white" stroke="#FF7438" strokeWidth="5"/></svg>
              <div className="absolute bottom-6 left-6 rounded-2xl border border-white/10 bg-black/20 p-4 backdrop-blur-xl"><span className="block text-[9px] font-bold tracking-[.15em] text-white/45">CORRIDOR SIGNAL</span><strong className="mt-2 flex items-center gap-2 text-sm"><span className="ng-dot !bg-[#66d39e]" /> Evidence collection active</strong></div>
            </div>
            <aside className="absolute right-0 top-0 w-[15rem] rounded-[1.4rem] border border-white/15 bg-white/10 p-5 shadow-2xl backdrop-blur-2xl" aria-label="Pilot corridor status">
              <div className="flex items-center justify-between"><span className="text-[10px] font-bold uppercase tracking-[.14em] text-white/48">Launch status</span><Sparkles size={14} className="text-[#ff9b72]" /></div>
              {error ? <p className="mt-5 text-xs leading-5 text-[#ffb099]" role="alert">{error}</p> : null}
              {!config && !error ? <div className="mt-5 h-20 animate-pulse rounded-xl bg-white/8" /> : null}
              {config ? <dl className="mt-5 grid gap-4 text-xs"><div><dt className="text-white/45">Stage</dt><dd className="mt-1 font-bold capitalize">{config.stage}</dd></div><div><dt className="text-white/45">Corridor</dt><dd className="mt-1 font-bold">{config.corridor_name ?? "Awaiting approval"}</dd></div><div><dt className="text-white/45">Support</dt><dd className="mt-1 font-bold capitalize">{config.support_mode.replaceAll("_", " ")}</dd></div><div className="flex items-center gap-2 border-t border-white/10 pt-4"><CheckCircle2 size={15} className={config.enabled ? "text-[#66d39e]" : "text-[#ffb099]"} /><dd>{config.enabled && config.configured ? "Ready for configured corridor" : "Fail-closed by design"}</dd></div></dl> : null}
            </aside>
          </motion.div>
        </section>

        <section className="border-t border-white/10 bg-[#0b3029] py-20" aria-label="Pilot workflow">
          <div className="ng-shell"><div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end"><div><span className="ng-kicker !text-[#ff9b72]">How the pilot works</span><h2 className="ng-display mt-4 text-4xl sm:text-5xl">A controlled path to confidence.</h2></div><Link href="/pilot/supply" className="inline-flex items-center gap-2 text-sm font-bold text-white/65 hover:text-white"><Warehouse size={16} /> Onboard anchor supply <ArrowRight size={15} /></Link></div><div className="mt-12 grid gap-px overflow-hidden rounded-[1.7rem] border border-white/10 bg-white/10 md:grid-cols-2 lg:grid-cols-4">{steps.map(([number, title, description, Icon]) => <article key={number} className="group bg-[#0b3029] p-6 transition-colors hover:bg-white/[.035]"><div className="flex items-center justify-between"><span className="text-[10px] font-bold tracking-[.16em] text-[#ff9b72]">{number}</span><Icon size={18} className="text-white/35 transition-colors group-hover:text-white" /></div><h2 className="mt-12 text-lg font-bold tracking-[-.035em]">{title}</h2><p className="mt-3 text-xs leading-6 text-white/48">{description}</p></article>)}</div></div>
        </section>
      </main>
    </div>
  );
}
