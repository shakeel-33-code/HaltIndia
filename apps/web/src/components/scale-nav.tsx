import Link from "next/link";

export function ScaleNav() {
  return (
    <nav className="ng-shell flex flex-wrap items-center gap-4 py-6 text-sm font-semibold" aria-label="Scale platform">
      <Link href="/launch">Launch readiness</Link>
      <Link href="/production-readiness">Production readiness</Link>
      <Link href="/field-pilot">Field pilot</Link>
      <Link href="/membership">Membership</Link>
      <Link href="/professional">Professional hosts</Link>
      <Link href="/safety">Safety</Link>
      <Link href="/operations">Operations</Link>
      <Link href="/pilot">Pilot</Link>
    </nav>
  );
}
