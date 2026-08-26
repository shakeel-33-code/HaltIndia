import { ArrowLeft, Compass } from "lucide-react";
import Link from "next/link";

import { SiteHeader } from "@/components/site-header";

export default function NotFound() {
  return (
    <div className="min-h-screen"><SiteHeader /><main id="main" className="ng-shell grid min-h-[72vh] place-items-center py-16"><section className="relative w-full max-w-3xl overflow-hidden rounded-[2.2rem] border border-[var(--ng-border)] bg-white/70 p-8 text-center shadow-[var(--ng-shadow-md)] backdrop-blur-xl sm:p-14"><div className="ng-ambient-blob -right-16 -top-14 h-64 w-64 bg-[rgba(255,112,64,.2)]" /><div className="relative"><span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-[var(--ng-forest-deep)] text-white shadow-xl"><Compass /></span><p className="ng-kicker mt-7">Route not found</p><h1 className="ng-display mt-4 text-5xl sm:text-7xl">This road is not on the map.</h1><p className="mx-auto mt-5 max-w-xl leading-7 text-[var(--ng-muted)]">The destination may have moved or the link may be incomplete. Head back to the journey layer and continue from a known point.</p><Link href="/" className="ng-button mt-7"><ArrowLeft size={16} /> Back to NomadGrid</Link></div></section></main></div>
  );
}
