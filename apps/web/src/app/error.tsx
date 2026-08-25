"use client";

import { AlertTriangle, RefreshCw } from "lucide-react";
import { useEffect } from "react";

export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error("NomadGrid route error", error);
  }, [error]);

  return (
    <main id="main" className="ng-shell grid min-h-[75vh] place-items-center py-16">
      <section className="ng-dark-panel relative w-full max-w-2xl overflow-hidden rounded-[2rem] p-8 text-center sm:p-12" role="alert">
        <div className="ng-orbit-grid absolute inset-0 opacity-50" />
        <div className="relative"><span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-white/10 bg-white/8 text-[#ff9b72]"><AlertTriangle /></span><p className="mt-6 text-[10px] font-black uppercase tracking-[.16em] text-white/40">Something interrupted this view</p><h1 className="ng-display mt-3 text-4xl">The journey is still yours.</h1><p className="mx-auto mt-4 max-w-lg text-sm leading-7 text-white/55">This screen could not finish loading. Retrying is safe; payment and booking truth remain server-owned.</p><button type="button" className="mt-7 inline-flex min-h-13 items-center gap-2 rounded-full bg-white px-6 text-sm font-black text-[var(--ng-forest-deep)]" onClick={reset}><RefreshCw size={16} /> Try again</button></div>
      </section>
    </main>
  );
}
