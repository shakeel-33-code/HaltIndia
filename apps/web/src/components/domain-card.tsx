import { ArrowUpRight, BedDouble, Compass, Droplets, ParkingSquare, UsersRound, Wrench } from "lucide-react";
import Link from "next/link";

type DomainCardProps = {
  title: string;
  description: string;
  status?: "foundation" | "planned";
  index?: number;
  href?: string;
};

const icons = { PARK: ParkingSquare, STAY: BedDouble, REFILL: Droplets, REPAIR: Wrench, CONNECT: UsersRound, EXPLORE: Compass };

export function DomainCard({ title, description, status = "planned", index = 0, href = "/pilot" }: DomainCardProps) {
  const Icon = icons[title as keyof typeof icons] ?? Compass;
  return (
    <article className="group relative min-h-72 overflow-hidden rounded-[1.7rem] border border-[var(--ng-border)] bg-[var(--ng-panel-solid)] p-6 shadow-[var(--ng-shadow-sm)] transition-[transform,box-shadow] duration-300 ease-[var(--ng-ease)] hover:-translate-y-2 hover:shadow-[var(--ng-shadow-md)]">
      <div className="absolute -right-12 -top-12 h-40 w-40 rounded-full opacity-0 blur-3xl transition-opacity duration-500 group-hover:opacity-100" style={{ background: index % 2 ? "rgba(36,123,137,.18)" : "rgba(255,116,56,.16)" }} />
      <div className="relative flex items-center justify-between gap-3">
        <span className="grid h-12 w-12 place-items-center rounded-2xl bg-[#edf0e9] text-[var(--ng-forest)] transition-transform duration-300 group-hover:-rotate-3 group-hover:scale-105"><Icon size={21} strokeWidth={1.8} aria-hidden="true" /></span>
        <span className="ng-status">{status === "foundation" ? "Foundation" : "Planned"}</span>
      </div>
      <div className="relative mt-14">
        <span className="text-[10px] font-extrabold tracking-[.18em] text-[var(--ng-subtle)]">0{index + 1}</span>
        <h2 className="mt-2 text-xl font-bold tracking-[-.035em]">{title}</h2>
        <p className="mt-3 max-w-[18rem] text-sm leading-6 text-[var(--ng-muted)]">{description}</p>
      </div>
      <Link href={href} className="absolute bottom-5 right-5 grid h-10 w-10 place-items-center rounded-full border border-[var(--ng-border)] transition-all duration-300 group-hover:border-[var(--ng-forest)] group-hover:bg-[var(--ng-forest)] group-hover:text-white" aria-label={`Explore ${title.toLowerCase()}`}>
        <ArrowUpRight size={16} aria-hidden="true" />
      </Link>
    </article>
  );
}
