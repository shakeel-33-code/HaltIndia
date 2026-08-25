"use client";

import { ArrowLeft, CheckCircle2, CreditCard, LockKeyhole, ReceiptText, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import Script from "next/script";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { SiteHeader } from "@/components/site-header";
import { api, isPilotDevAuthEnabled } from "@/lib/pilot-api";

type CommercialQuote = {
  booking_id: string;
  policy_revision_id: string;
  resource_type: string;
  currency: string;
  base_amount_minor: number;
  traveller_fee_minor: number;
  tax_minor: number;
  total_minor: number;
  refund_percent_after_cutoff: number;
  refund_percent_after_start: number;
};

type PaymentOrder = {
  id: string;
  booking_id: string;
  provider: string;
  provider_order_id: string;
  amount_minor: number;
  currency: string;
  status: string;
  checkout_key_id: string;
};

type RazorpaySuccess = {
  razorpay_payment_id: string;
  razorpay_order_id: string;
  razorpay_signature: string;
};

type RazorpayOptions = {
  key: string;
  amount: number;
  currency: string;
  order_id: string;
  name: string;
  description: string;
  handler: (response: RazorpaySuccess) => void;
  modal?: { ondismiss?: () => void };
};

declare global {
  interface Window {
    Razorpay?: new (options: RazorpayOptions) => { open: () => void };
  }
}

function money(amountMinor: number, currency: string) {
  return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(amountMinor / 100);
}

export default function CheckoutPage() {
  const params = useParams<{ bookingId: string }>();
  const search = useSearchParams();
  const bookingId = params.bookingId;
  const [subject, setSubject] = useState(search.get("subject") ?? "pilot-traveller");
  const [quote, setQuote] = useState<CommercialQuote | null>(null);
  const [order, setOrder] = useState<PaymentOrder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const devAuth = isPilotDevAuthEnabled();

  useEffect(() => {
    if (!devAuth) return;
    void loadQuote();
    // booking/subject are intentionally the only identity-bound dependencies.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bookingId, subject, devAuth]);

  async function loadQuote() {
    setError(null);
    try {
      setQuote(await api<CommercialQuote>(`/v1/me/bookings/${bookingId}/commercial-quote`, {}, subject));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load commercial quote.");
    }
  }

  async function createOrder() {
    setLoading(true);
    setError(null);
    try {
      const created = await api<PaymentOrder>(
        `/v1/me/bookings/${bookingId}/payment-order`,
        { method: "POST", headers: { "X-Idempotency-Key": `checkout-${bookingId}` } },
        subject,
      );
      setOrder(created);
      if (created.provider === "razorpay") openRazorpay(created);
      else setStatus("Payment order created. Non-production capture remains backend-controlled.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to create payment order.");
    } finally {
      setLoading(false);
    }
  }

  function openRazorpay(paymentOrder: PaymentOrder) {
    if (!window.Razorpay) {
      setError("Secure checkout library is not ready. Try again in a moment.");
      return;
    }
    const checkout = new window.Razorpay({
      key: paymentOrder.checkout_key_id,
      amount: paymentOrder.amount_minor,
      currency: paymentOrder.currency,
      order_id: paymentOrder.provider_order_id,
      name: "NomadGrid",
      description: `Booking ${bookingId}`,
      handler: (response) => void verifyPayment(paymentOrder, response),
      modal: { ondismiss: () => setStatus("Checkout closed without confirmation.") },
    });
    checkout.open();
  }

  async function verifyPayment(paymentOrder: PaymentOrder, response: RazorpaySuccess) {
    setLoading(true);
    setError(null);
    setStatus("Verifying captured payment with the server…");
    try {
      const verified = await api<PaymentOrder>(
        `/v1/me/payment-orders/${paymentOrder.id}/verify-checkout`,
        { method: "POST", body: JSON.stringify({ provider_payment_id: response.razorpay_payment_id, provider_signature: response.razorpay_signature }) },
        subject,
      );
      setOrder(verified);
      setStatus("Payment verified. Your booking is confirmed by server-side provider truth.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Payment verification failed.");
      setStatus("Payment may require reconciliation. Do not retry blindly if your account was charged.");
    } finally {
      setLoading(false);
    }
  }

  const paid = order?.status === "paid";

  return (
    <div className="min-h-screen">
      <Script src="https://checkout.razorpay.com/v1/checkout.js" strategy="afterInteractive" />
      <SiteHeader />
      <main id="main" className="ng-shell pb-24 pt-10 sm:pt-14">
        <Link href="/bookings" className="inline-flex items-center gap-2 text-sm font-extrabold text-[var(--ng-muted)] transition-colors hover:text-[var(--ng-ink)]"><ArrowLeft size={15} /> Back to bookings</Link>

        <section className="mt-7 grid gap-6 lg:grid-cols-[1.05fr_.95fr] lg:items-start">
          <div>
            <span className="ng-kicker">Secure checkout</span>
            <h1 className="ng-display mt-5 max-w-[12ch] text-4xl leading-[.96] sm:text-6xl">Clear total. Protected payment. No pricing surprises.</h1>
            <p className="mt-5 max-w-2xl leading-7 text-[var(--ng-muted)]">The payable amount comes from an immutable server-side commercial snapshot. Your browser cannot supply or rewrite the amount.</p>

            <div className="mt-8 grid gap-3 sm:grid-cols-3">
              <TrustCue icon={<LockKeyhole size={17} />} label="Server-owned total" />
              <TrustCue icon={<ShieldCheck size={17} />} label="Provider verification" />
              <TrustCue icon={<ReceiptText size={17} />} label="Policy snapshot" />
            </div>

            {devAuth ? (
              <details className="ng-panel mt-6 p-5">
                <summary className="cursor-pointer text-sm font-extrabold">Development identity</summary>
                <label className="mt-4 block text-sm font-semibold">Pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="ng-field mt-2 font-normal" /></label>
                <p className="mt-3 text-xs text-[var(--ng-muted)]">Booking reference: {bookingId}</p>
              </details>
            ) : null}

            {!devAuth ? <p role="alert" className="mt-6 rounded-[1.2rem] border border-[var(--ng-gold)]/35 bg-white/80 p-4 font-semibold">Managed production authentication must supply the authenticated browser session.</p> : null}

            {quote ? (
              <section className="ng-panel mt-6 p-6 sm:p-7">
                <div className="flex items-center justify-between gap-4"><div><span className="text-[10px] font-black uppercase tracking-[.16em] text-[var(--ng-subtle)]">Price detail</span><h2 className="mt-1 text-2xl font-black tracking-[-.04em]">Commercial breakdown</h2></div><span className="ng-chip">{quote.resource_type.replaceAll("_", " ")}</span></div>
                <dl className="mt-7 space-y-4 text-sm">
                  <Line label="Resource price" value={money(quote.base_amount_minor, quote.currency)} />
                  <Line label="Traveller fee" value={money(quote.traveller_fee_minor, quote.currency)} />
                  <Line label="Configured tax" value={money(quote.tax_minor, quote.currency)} />
                  <div className="h-px bg-[var(--ng-border)]" />
                  <div className="flex items-end justify-between gap-4"><dt className="text-base font-black">Total</dt><dd className="ng-display text-3xl">{money(quote.total_minor, quote.currency)}</dd></div>
                </dl>
                <div className="mt-6 rounded-[1rem] bg-[rgba(20,100,81,.055)] p-4 text-xs leading-6 text-[var(--ng-muted)]"><strong className="text-[var(--ng-ink)]">Cancellation context:</strong> {quote.refund_percent_after_cutoff}% refund after the configured cutoff and {quote.refund_percent_after_start}% after the booking starts. Policy revision {quote.policy_revision_id}.</div>
              </section>
            ) : <div className="ng-skeleton mt-6 h-80 rounded-[1.5rem]" />}
          </div>

          <aside className="lg:sticky lg:top-28">
            <div className="ng-dark-panel relative overflow-hidden rounded-[2rem] p-6 sm:p-8">
              <div className="ng-orbit-grid absolute inset-0 opacity-60" />
              <div className="relative">
                <span className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[.16em] text-white/45"><Sparkles size={14} className="text-[#ff9b72]" /> Payment step</span>
                <h2 className="ng-display mt-4 text-3xl leading-none">{paid ? "Payment verified" : "Ready when you are"}</h2>
                <p className="mt-4 text-sm leading-6 text-white/55">{paid ? "The provider capture has been verified by NomadGrid and the payment order is complete." : "Your secure provider checkout opens only after the server creates the exact payment order."}</p>
                {quote ? <div className="mt-8 rounded-[1.3rem] border border-white/10 bg-white/[.055] p-5 backdrop-blur-xl"><span className="text-[10px] font-black uppercase tracking-[.14em] text-white/40">Payable now</span><strong className="ng-display mt-2 block text-4xl">{money(quote.total_minor, quote.currency)}</strong></div> : null}
                {paid ? <div className="mt-6 flex items-center gap-3 rounded-[1.2rem] border border-[#70dfa9]/20 bg-[#70dfa9]/10 p-4 text-sm font-bold text-[#a9efcb]"><CheckCircle2 size={20} /> Payment confirmed</div> : (
                  <button type="button" onClick={() => void createOrder()} disabled={loading || !devAuth || !quote} className="mt-6 inline-flex min-h-14 w-full items-center justify-center gap-2 rounded-full bg-white px-6 text-sm font-black text-[var(--ng-forest-deep)] shadow-xl transition-transform hover:-translate-y-1 disabled:cursor-not-allowed disabled:opacity-45 disabled:hover:translate-y-0">{loading ? "Preparing secure checkout…" : <><CreditCard size={17} /> Continue securely</>}</button>
                )}
                {order?.provider === "razorpay" && !paid ? <button type="button" onClick={() => openRazorpay(order)} className="mt-3 min-h-12 w-full rounded-full border border-white/15 text-sm font-bold text-white/75 transition-colors hover:bg-white/8 hover:text-white">Reopen checkout</button> : null}
                <p className="mt-6 text-center text-[10px] leading-5 text-white/35">NomadGrid does not ask the browser to declare a successful payment. Provider evidence is verified server-side.</p>
              </div>
            </div>
          </aside>
        </section>

        {status ? <p role="status" className="mt-6 rounded-[1.1rem] border border-[var(--ng-border)] bg-white/75 p-4 font-semibold shadow-sm">{status}</p> : null}
        {error ? <p role="alert" className="mt-5 rounded-[1.1rem] border border-[var(--ng-danger)]/25 bg-white/80 p-4 font-semibold text-[var(--ng-danger)]">{error}</p> : null}
      </main>
    </div>
  );
}

function TrustCue({ icon, label }: { icon: React.ReactNode; label: string }) {
  return <div className="ng-panel flex items-center gap-3 p-4"><span className="grid h-9 w-9 place-items-center rounded-xl bg-[rgba(20,100,81,.08)] text-[var(--ng-forest)]">{icon}</span><span className="text-xs font-extrabold">{label}</span></div>;
}

function Line({ label, value }: { label: string; value: string }) {
  return <div className="flex justify-between gap-4"><dt className="text-[var(--ng-muted)]">{label}</dt><dd className="font-extrabold">{value}</dd></div>;
}
