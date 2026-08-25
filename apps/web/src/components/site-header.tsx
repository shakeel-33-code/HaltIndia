import { ArrowUpRight, Menu } from "lucide-react";
import Link from "next/link";

import { Brand } from "./brand";

export function SiteHeader() {
  return (
    <header className="relative z-50 pt-4">
      <nav className="ng-shell ng-glass flex h-[4.6rem] items-center justify-between rounded-[1.35rem] px-4 sm:px-5" aria-label="Primary navigation">
        <Brand />
        <div className="hidden items-center gap-1 lg:flex">
          <Link className="ng-button-quiet" href="/pilot/trips">Plan a journey</Link>
          <Link className="ng-button-quiet" href="/stays">Stays</Link>
          <Link className="ng-button-quiet" href="/membership">Membership</Link>
          <Link className="ng-button-quiet" href="/professional">Professional hosts</Link>
          <Link className="ng-button-quiet" href="/launch">Launch control</Link>
        </div>
        <div className="flex items-center gap-2">
          <span className="ng-status hidden sm:inline-flex"><span className="ng-dot" /> Scale platform</span>
          <Link className="ng-button hidden sm:inline-flex" href="/launch">
            Launch readiness <ArrowUpRight size={16} aria-hidden="true" />
          </Link>
          <Link className="ng-button-secondary !min-h-11 !w-11 !p-0 sm:hidden" href="/launch" aria-label="Open launch control">
            <Menu size={19} aria-hidden="true" />
          </Link>
        </div>
      </nav>
    </header>
  );
}
