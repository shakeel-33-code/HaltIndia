"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type FinancialAccount = {
  supplier_user_id: string;
  payout_mode: string;
  state: string;
  destination_reference: string | null;
  verified_at: string | null;
};

type Earning = {
  booking_id: string;
  currency: string;
  earned_minor: number;
  refunded_minor: number;
  available_minor: number;
  available_at: string;
  state: string;
};

function money(amountMinor: number, currency: string) {
  return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(amountMinor / 100);
}

export default function HostFinancePage() {
  const [subject, setSubject] = useState("pilot-host");
  const [destinationReference, setDestinationReference] = useState("");
  const [account, setAccount] = useState<FinancialAccount | null>(null);
  const [earnings, setEarnings] = useState<Earning[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  async function saveAccount(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const saved = await api<FinancialAccount>(
        "/v1/me/host/finance/account",
        {
          method: "PUT",
          body: JSON.stringify({ destination_reference: destinationReference }),
        },
        subject,
      );
      setAccount(saved);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save payout destination.");
    } finally {
      setLoading(false);
    }
  }

  async function loadEarnings() {
    setLoading(true);
    setError(null);
    try {
      setEarnings(await api<Earning[]>("/v1/me/host/finance/earnings", {}, subject));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load earnings.");
    } finally {
      setLoading(false);
    }
  }

  const totals = earnings.reduce<Record<string, number>>((acc, item) => {
    acc[item.currency] = (acc[item.currency] ?? 0) + item.available_minor;
    return acc;
  }, {});

  return (
    <main className="mx-auto max-w-6xl px-6 py-10 lg:px-8">
      <Link href="/" className="text-sm font-semibold underline">Home</Link>
      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">HOST FINANCE</p>
      <h1 className="mt-3 text-4xl font-black tracking-tight">Know what was earned, held and paid.</h1>
      <p className="mt-3 max-w-3xl text-[var(--ng-muted)]">Payout destinations are stored as opaque external references. NomadGrid does not ask this screen for raw banking credentials.</p>

      {!devAuth ? <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">Managed production authentication is required. Development subject headers are disabled.</p> : null}

      <section className="mt-8 grid gap-6 lg:grid-cols-2">
        <form onSubmit={saveAccount} className="rounded-2xl border border-[var(--ng-border)] bg-white p-6">
          <h2 className="text-xl font-black">Payout destination</h2>
          <label className="mt-5 block text-sm font-semibold">Pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
          <label className="mt-5 block text-sm font-semibold">External destination reference<input value={destinationReference} onChange={(event) => setDestinationReference(event.target.value)} placeholder="provider-recipient://…" className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
          <button disabled={loading || !devAuth || destinationReference.length < 3} className="mt-6 rounded-lg bg-black px-5 py-3 text-sm font-bold text-white disabled:opacity-50">Save destination</button>
          {account ? <p className="mt-4 text-sm">Verification state: <strong>{account.state}</strong>. Changing the destination resets verification.</p> : null}
        </form>

        <section className="rounded-2xl border border-[var(--ng-border)] bg-white p-6">
          <div className="flex items-center justify-between gap-4"><h2 className="text-xl font-black">Available balance</h2><button type="button" onClick={() => void loadEarnings()} disabled={loading || !devAuth} className="text-sm font-bold underline disabled:opacity-50">Refresh earnings</button></div>
          <div className="mt-5 space-y-2">{Object.entries(totals).map(([currency, total]) => <p key={currency} className="text-3xl font-black">{money(total, currency)}</p>)}{!Object.keys(totals).length ? <p className="text-[var(--ng-muted)]">No earnings loaded.</p> : null}</div>
          <p className="mt-4 text-xs text-[var(--ng-muted)]">An earning becomes settlement-eligible only after the booking end and its versioned settlement hold.</p>
        </section>
      </section>

      <section className="mt-6 rounded-2xl border border-[var(--ng-border)] bg-white p-6">
        <h2 className="text-xl font-black">Booking earnings</h2>
        <div className="mt-5 space-y-3">{earnings.map((earning) => <article key={earning.booking_id} className="rounded-xl border border-[var(--ng-border)] p-4"><div className="flex flex-wrap justify-between gap-3"><div><p className="text-xs font-bold uppercase text-[var(--ng-muted)]">{earning.state}</p><p className="mt-1 font-bold">{earning.booking_id}</p></div><strong>{money(earning.available_minor, earning.currency)}</strong></div><p className="mt-2 text-xs text-[var(--ng-muted)]">Gross supplier earning {money(earning.earned_minor, earning.currency)} · refund reversal {money(earning.refunded_minor, earning.currency)} · eligible {new Date(earning.available_at).toLocaleString()}</p></article>)}</div>
      </section>
      {error ? <p role="alert" className="mt-5 font-semibold">{error}</p> : null}
    </main>
  );
}
