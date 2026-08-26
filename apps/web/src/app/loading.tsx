export default function Loading() {
  return (
    <main id="main" className="ng-page-skeleton">
      <div className="ng-shell py-10 sm:py-14" aria-busy="true" aria-label="Loading NomadGrid">
        <div className="flex items-center justify-between gap-5">
          <div className="ng-skeleton h-11 w-40 rounded-2xl" />
          <div className="ng-skeleton h-11 w-28 rounded-full" />
        </div>
        <div className="mt-20 grid gap-10 lg:grid-cols-2 lg:items-center">
          <div><div className="ng-skeleton h-5 w-48 rounded-full" /><div className="ng-skeleton mt-6 h-20 max-w-xl rounded-3xl" /><div className="ng-skeleton mt-3 h-20 max-w-lg rounded-3xl" /><div className="ng-skeleton mt-8 h-14 w-52 rounded-full" /></div>
          <div className="ng-skeleton min-h-[28rem] rounded-[2.3rem]" />
        </div>
      </div>
    </main>
  );
}
