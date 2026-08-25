"use client";

import { motion, useReducedMotion } from "motion/react";
import { BedDouble, Fuel, Navigation, ShieldCheck, Wrench } from "lucide-react";

const markers = [
  { Icon: BedDouble, label: "Verified stay", className: "left-[14%] top-[27%]", delay: 0.45 },
  { Icon: Fuel, label: "Fresh fuel", className: "right-[17%] top-[19%]", delay: 0.7 },
  { Icon: Wrench, label: "Road service", className: "right-[12%] bottom-[19%]", delay: 0.9 },
] as const;

export function SpatialRoute() {
  const reducedMotion = useReducedMotion();

  return (
    <motion.div
      className="relative min-h-[30rem] w-full [perspective:1100px] sm:min-h-[38rem]"
      initial={reducedMotion ? false : { opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
      aria-label="Illustrated route from Pune to Goa with trusted stops"
      role="img"
    >
      <motion.div
        className="absolute inset-[7%_2%_8%_3%] overflow-hidden rounded-[2.4rem] border border-white/15 bg-[#123d34] shadow-[var(--ng-shadow-xl)] [transform:rotateX(8deg)_rotateY(-7deg)_rotateZ(1deg)] [transform-style:preserve-3d]"
        animate={reducedMotion ? undefined : { y: [0, -7, 0], rotateY: [-7, -5.8, -7] }}
        transition={{ duration: 9, repeat: Infinity, ease: "easeInOut" }}
      >
        <div className="ng-grid-pattern absolute inset-0 opacity-70" />
        <div className="absolute -left-[12%] top-[8%] h-[48%] w-[55%] rounded-[50%] bg-[#276c58] blur-[1px]" />
        <div className="absolute -bottom-[24%] -right-[8%] h-[68%] w-[72%] rounded-[47%] bg-[#0b2d27]" />
        <div className="absolute left-[39%] top-[-18%] h-[130%] w-[17%] -rotate-[18deg] rounded-[50%] bg-[#205b51]/55 blur-2xl" />

        <svg className="absolute inset-0 h-full w-full" viewBox="0 0 700 560" fill="none" aria-hidden="true">
          <defs>
            <filter id="glow"><feGaussianBlur stdDeviation="8" result="blur" /><feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
            <linearGradient id="route" x1="80" y1="70" x2="610" y2="500"><stop stopColor="#FFD2BD"/><stop offset=".45" stopColor="#FF7438"/><stop offset="1" stopColor="#F5B642"/></linearGradient>
          </defs>
          <path d="M83 66 C122 142 78 199 183 228 C280 254 279 330 372 350 C451 369 496 439 621 488" stroke="#FF7438" strokeOpacity=".22" strokeWidth="26" filter="url(#glow)" />
          <motion.path
            d="M83 66 C122 142 78 199 183 228 C280 254 279 330 372 350 C451 369 496 439 621 488"
            stroke="url(#route)"
            strokeWidth="8"
            strokeLinecap="round"
            initial={reducedMotion ? false : { pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 1.8, delay: 0.25, ease: [0.22, 1, 0.36, 1] }}
          />
          <path className="ng-route-line" d="M83 66 C122 142 78 199 183 228 C280 254 279 330 372 350 C451 369 496 439 621 488" stroke="#FFF8EC" strokeOpacity=".78" strokeWidth="2" strokeLinecap="round" />
          {["M83 66", "M183 228", "M372 350", "M621 488"].map((path, index) => {
            const [, x, y] = path.match(/M(\d+) (\d+)/) ?? [];
            return <circle key={path} cx={x} cy={y} r={index === 0 || index === 3 ? 10 : 7} fill="#FFF8EC" stroke="#FF7438" strokeWidth="5" />;
          })}
        </svg>

        <div className="absolute left-[5%] top-[4%] rounded-full border border-white/15 bg-black/20 px-3 py-2 text-[10px] font-bold tracking-[.13em] text-white/75 backdrop-blur-md">PUNE</div>
        <div className="absolute bottom-[4%] right-[4%] rounded-full border border-white/15 bg-black/20 px-3 py-2 text-[10px] font-bold tracking-[.13em] text-white/75 backdrop-blur-md">GOA</div>

        {markers.map(({ Icon, label, className, delay }) => (
          <motion.div
            key={label}
            className={`absolute ${className} flex items-center gap-2 rounded-2xl border border-white/20 bg-white/90 p-2 pr-3 text-[#153a32] shadow-xl backdrop-blur-xl`}
            initial={reducedMotion ? false : { opacity: 0, y: 14, scale: 0.8 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.55, delay, ease: [0.22, 1, 0.36, 1] }}
          >
            <span className="grid h-8 w-8 place-items-center rounded-xl bg-[#e7eee8]"><Icon size={15} aria-hidden="true" /></span>
            <span className="text-[10px] font-extrabold whitespace-nowrap">{label}</span>
          </motion.div>
        ))}

        <motion.div
          className="absolute left-[46%] top-[47%] grid h-12 w-12 place-items-center rounded-[1rem] border-4 border-white bg-[var(--ng-accent)] text-white shadow-2xl"
          animate={reducedMotion ? undefined : { scale: [1, 1.07, 1] }}
          transition={{ duration: 2.4, repeat: Infinity, ease: "easeInOut" }}
        >
          <Navigation size={20} fill="currentColor" aria-hidden="true" />
        </motion.div>
      </motion.div>

      <motion.div
        className="ng-glass absolute bottom-[2%] left-0 flex items-center gap-3 rounded-2xl p-3.5 pr-5"
        initial={reducedMotion ? false : { opacity: 0, x: -20 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.6, delay: 1.05 }}
      >
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-[var(--ng-forest)] text-white"><ShieldCheck size={19} aria-hidden="true" /></span>
        <span><strong className="block text-xs">Route confidence</strong><span className="text-[11px] text-[var(--ng-muted)]">12 verified stops · live freshness</span></span>
      </motion.div>

      <motion.div
        className="absolute right-0 top-[4%] rounded-2xl border border-white/15 bg-[#0d2f29]/90 px-4 py-3 text-white shadow-xl backdrop-blur-xl"
        initial={reducedMotion ? false : { opacity: 0, y: -15 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 1.15 }}
      >
        <span className="block text-[9px] font-bold tracking-[.15em] text-white/55">JOURNEY</span>
        <strong className="mt-1 block font-[family-name:var(--font-space)] text-lg">446 km</strong>
        <span className="text-[10px] text-white/60">9 hr 18 min</span>
      </motion.div>
    </motion.div>
  );
}
