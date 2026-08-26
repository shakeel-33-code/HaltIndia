import { ArrowUpRight, BedDouble, Compass, Droplets, ParkingSquare, UsersRound, Wrench } from "lucide-react";
import Link from "next/link";

import { TiltCard } from "./tilt-card";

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
    <TiltCard className="group rounded-[1.7rem]" intensity={5}>
      <article className="ng-card-3d relative min-h-72 overflow-hidden rounded-[1.7rem] border border-[var(--ng-border)] bg-[var(--ng-panel-solid)] p-6 shadow-[var(--ng-shadow-sm)]">
        <div className="absolute -right-16 -top-16 h-48 w-48 rounded-full opacity-50 blur-3xl transition-[opacity,transform] duration-700 group-hover:scale-125 group-hover:opacity-100" style={{ background: index % 2 ? "rgba(36,123,137,.18)" : "rgba(255,116,56,.17)" }} />
        <div className="absolute bottom-[-45%] left-[-15%] h-52 w-52 rounded-full bg-[rgba(20,100,81,.06)] blur-2xl transition-transform duration-700 group-hover:-translate-y-5" />
        <div className="relative flex items-center justify-between gap-3 [transform:translateZ(28px)]">
          <span className="grid h-12 w-12 place-items-center rounded-2xl bg-[#edf0e9] text-[var(--ng-forest)] shadow-[inset_0_1px_0_white] transition-transform duration-300 group-hover:-rotate-6 group-hover:scale-110"><Icon size={21} strokeWidth={1.8} aria-hidden="true" /></span>
          <span className="ng-status">{status === "foundation" ? "Foundation" : "Network"}</span>
        </div>
        <div className="relative mt-14 [transform:translateZ(22px)]">
          <span className="text-[10px] font-extrabold tracking-[.18em] text-[var(--ng-subtle)]">0{index + 1}</span>
          <h2 className="mt-2 text-xl font-bold tracking-[-.035em]">{title}</h2>
          <p className="mt-3 max-w-[18rem] text-sm leading-6 text-[var(--ng-muted)]">{description}</p>
        </div>
        <Link href={href} className="absolute bottom-5 right-5 z-10 grid h-10 w-10 place-items-center rounded-full border border-[var(--ng-border)] bg-white/60 shadow-sm backdrop-blur-md transition-all duration-300 group-hover:border-[var(--ng-forest)] group-hover:bg-[var(--ng-forest)] group-hover:text-white [transform:translateZ(34px)]" aria-label={`Explore ${title.toLowerCase()}`}>
          <ArrowUpRight size={16} aria-hidden="true" />
        </Link>
      </article>
    </TiltCard>
  );
}
