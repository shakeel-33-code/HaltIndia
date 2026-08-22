type DomainCardProps = {
  title: string;
  description: string;
  status?: "foundation" | "planned";
};

export function DomainCard({ title, description, status = "planned" }: DomainCardProps) {
  return (
    <article className="rounded-[var(--ng-radius)] border border-[var(--ng-border)] bg-white p-6 shadow-sm">
      <div className="mb-8 flex items-center justify-between gap-3">
        <h2 className="text-sm font-bold tracking-[0.16em]">{title}</h2>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600">
          {status === "foundation" ? "Foundation" : "Planned"}
        </span>
      </div>
      <p className="text-sm leading-6 text-[var(--ng-muted)]">{description}</p>
    </article>
  );
}
