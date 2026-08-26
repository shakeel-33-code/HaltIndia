"use client";

import { AnimatePresence, motion } from "motion/react";
import { BedDouble, BookOpenCheck, Compass, Menu, Route, ShieldCheck, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Brand } from "./brand";

const primary = [
  ["Plan", "/pilot/trips", Route],
  ["Stays", "/stays", BedDouble],
  ["Bookings", "/bookings", BookOpenCheck],
  ["Safety", "/safety", ShieldCheck],
  ["Membership", "/membership", Sparkles],
] as const;

export function SiteHeader() {
  const [open, setOpen] = useState(false);

  return (
    <>
      <header className="relative z-50 pt-3 sm:pt-4">
        <nav
          className="ng-shell ng-glass flex h-[4.7rem] items-center justify-between rounded-[1.4rem] px-3 sm:px-5"
          aria-label="Primary navigation"
        >
          <Brand />
          <div className="hidden items-center gap-1 lg:flex">
            {primary.map(([label, href]) => (
              <Link key={href} className="ng-button-quiet" href={href}>{label}</Link>
            ))}
            <Link className="ng-button-quiet" href="/professional">For hosts</Link>
          </div>
          <div className="flex items-center gap-2">
            <span className="ng-status hidden xl:inline-flex"><span className="ng-dot" /> Journey intelligence</span>
            <Link className="ng-button hidden sm:inline-flex" href="/pilot/trips">
              Build a journey <Compass size={16} aria-hidden="true" />
            </Link>
            <button
              type="button"
              className="ng-button-secondary !min-h-11 !w-11 !p-0 lg:hidden"
              aria-label={open ? "Close navigation" : "Open navigation"}
              aria-expanded={open}
              aria-controls="mobile-navigation"
              onClick={() => setOpen((value) => !value)}
            >
              {open ? <X size={19} aria-hidden="true" /> : <Menu size={19} aria-hidden="true" />}
            </button>
          </div>
        </nav>
      </header>

      <AnimatePresence>
        {open ? (
          <motion.div
            id="mobile-navigation"
            className="fixed inset-0 z-40 bg-[rgba(4,31,26,.36)] px-3 pt-[5.7rem] backdrop-blur-md lg:hidden"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setOpen(false)}
          >
            <motion.nav
              className="mx-auto max-w-2xl overflow-hidden rounded-[1.6rem] border border-white/70 bg-[rgba(255,254,250,.94)] p-3 shadow-[var(--ng-shadow-xl)] backdrop-blur-2xl"
              aria-label="Mobile navigation"
              initial={{ opacity: 0, y: -14, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -10, scale: 0.98 }}
              transition={{ duration: 0.22 }}
              onClick={(event) => event.stopPropagation()}
            >
              {primary.map(([label, href, Icon]) => (
                <Link
                  key={href}
                  href={href}
                  onClick={() => setOpen(false)}
                  className="flex items-center justify-between rounded-[1rem] px-4 py-3.5 text-sm font-extrabold transition-colors hover:bg-[rgba(20,100,81,.07)]"
                >
                  <span className="flex items-center gap-3"><Icon size={17} className="text-[var(--ng-forest)]" />{label}</span>
                  <span aria-hidden="true">↗</span>
                </Link>
              ))}
              <div className="my-2 h-px bg-[var(--ng-border)]" />
              <Link href="/professional" onClick={() => setOpen(false)} className="flex rounded-[1rem] px-4 py-3.5 text-sm font-extrabold hover:bg-[rgba(20,100,81,.07)]">Professional hosts</Link>
              <Link href="/pilot" onClick={() => setOpen(false)} className="flex rounded-[1rem] px-4 py-3.5 text-sm font-extrabold hover:bg-[rgba(20,100,81,.07)]">Pilot workspace</Link>
            </motion.nav>
          </motion.div>
        ) : null}
      </AnimatePresence>

      <nav className="ng-mobile-dock" aria-label="Quick navigation">
        {primary.slice(0, 4).map(([label, href, Icon]) => (
          <Link key={href} href={href}><Icon size={17} /><span>{label}</span></Link>
        ))}
      </nav>
    </>
  );
}
