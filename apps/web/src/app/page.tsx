import { DomainCard } from "@/components/domain-card";

const domains = [
  ["PARK", "Vehicle-compatible places where access constraints are explicit."],
  ["STAY", "Inclusive stays with transparent quality and trust evidence."],
  ["REFILL", "Water, sanitation and essential traveller utilities."],
  ["REPAIR", "Route-aware roadside services and local assistance."],
  ["CONNECT", "Traveller communities, messaging and reputation."],
  ["EXPLORE", "Programs and route-aware discovery across the journey."],
] as const;

export default function HomePage() {
  return (
    <main>
      <header className="border-b border-[var(--ng-border)] bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5 lg:px-8">
          <a href="#main" className="text-xl font-black tracking-tight" aria-label="NomadGrid home">
            NOMAD<span className="text-[var(--ng-accent-strong)]">GRID</span>
          </a>
          <span className="rounded-full border border-[var(--ng-border)] px-3 py-1 text-xs text-[var(--ng-muted)]">
            Milestone 1
          </span>
        </div>
      </header>

      <section id="main" className="mx-auto max-w-7xl px-6 py-20 lg:px-8 lg:py-28">
        <p className="mb-5 text-sm font-bold tracking-[0.2em] text-[var(--ng-accent-strong)]">
          PARK · STAY · REFILL · REPAIR · CONNECT · EXPLORE
        </p>
        <h1 className="max-w-4xl text-5xl font-black leading-[1.04] tracking-tight sm:text-7xl">
          Road travel, without fragmented tools.
        </h1>
        <p className="mt-7 max-w-2xl text-lg leading-8 text-[var(--ng-muted)]">
          NomadGrid is building one location-aware layer for trusted parking, stays, utilities,
          roadside services, communities and travel programs. This release establishes the product shell;
          transactional features remain intentionally unavailable until their milestones.
        </p>
      </section>

      <section aria-label="NomadGrid product domains" className="mx-auto grid max-w-7xl gap-4 px-6 pb-20 sm:grid-cols-2 lg:grid-cols-3 lg:px-8">
        {domains.map(([title, description]) => (
          <DomainCard key={title} title={title} description={description} />
        ))}
      </section>
    </main>
  );
}
