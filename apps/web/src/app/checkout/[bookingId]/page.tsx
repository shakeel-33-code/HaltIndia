"use client";

import Link from "next/link";
import Script from "next/script";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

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
        {
          method: "POST",
          headers: { "X-Idempotency-Key": `checkout-${bookingId}` },
        },
        subject,
      );
      setOrder(created);
      if (created.provider === "razorpay") {
        openRazorpay(created);
      } else {
        setStatus("Payment order created. The non-production fake provider is verified through backend integration tests, not browser-simulated capture.");
      }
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
        {
          method: "POST",
          body: JSON.stringify({
            provider_payment_id: response.razorpay_payment_id,
            provider_signature: response.razorpay_signature,
          }),
        },
        subject,
      );
      setOrder(verified);
      setStatus("Payment verified. Booking is confirmed by server-side provider truth.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Payment verification failed.");
      setStatus("Payment may require reconciliation. Do not retry blindly if your account was charged.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-6 py-10 lg:px-8">
      <Script src="https://checkout.razorpay.com/v1/checkout.js" strategy="afterInteractive" />
      <Link href="/bookings" className="text-sm font-semibold underline">Back to bookings</Link>
      <p className="mt-10 text-sm font-bold tracking-[0.18em] text-[var(--ng-accent-strong)]">SECURE CHECKOUT</p>
      <h1 className="mt-3 text-4xl font-black tracking-tight">Review the server-owned total before paying.</h1>

      {!devAuth ? <p role="alert" className="mt-6 rounded-xl border border-[var(--ng-gold)] bg-white p-4 font-semibold">Managed production authentication must supply the authenticated browser session. Development subject headers are disabled.</p> : null}

      <section className="mt-8 rounded-2xl border border-[var(--ng-border)] bg-white p-6">
        <label className="block text-sm font-semibold">Pilot subject<input value={subject} onChange={(event) => setSubject(event.target.value)} className="mt-2 w-full rounded-lg border border-[var(--ng-border)] px-3 py-2 font-normal" /></label>
        <p className="mt-3 text-xs text-[var(--ng-muted)]">Booking: {bookingId}</p>
      </section>

      {quote ? <section className="mt-6 rounded-2xl border border-[var(--ng-border)] bg-white p-6">
        <h2 className="text-xl font-black">Commercial breakdown</h2>
        <dl className="mt-5 space-y-3 text-sm">
          <div className="flex justify-between gap-4"><dt>Resource price</dt><dd className="font-bold">{money(quote.base_amount_minor, quote.currency)}</dd></div>
          <div className="flex justify-between gap-4"><dt>Traveller fee</dt><dd className="font-bold">{money(quote.traveller_fee_minor, quote.currency)}</dd></div>
          <div className="flex justify-between gap-4"><dt>Configured tax</dt><dd className="font-bold">{money(quote.tax_minor, quote.currency)}</dd></div>
          <div className="flex justify-between gap-4 border-t border-[var(--ng-border)] pt-3 text-lg"><dt className="font-black">Total</dt><dd className="font-black">{money(quote.total_minor, quote.currency)}</dd></div>
        </dl>
        <p className="mt-5 text-xs text-[var(--ng-muted)]">Policy revision {quote.policy_revision_id}. Tax values are configured policy data; this screen does not infer tax law.</p>
        <button type="button" onClick={() => void createOrder()} disabled={loading || !devAuth || order?.status === "paid"} className="mt-6 rounded-lg bg-black px-6 py-3 text-sm font-bold text-white disabled:opacity-50">{loading ? "Working…" : order?.provider === "razorpay" ? "Open secure checkout" : "Create secure payment order"}</button>
        {order?.provider === "razorpay" && order.status !== "paid" ? <button type="button" onClick={() => openRazorpay(order)} className="ml-3 mt-6 rounded-lg border border-[var(--ng-border)] px-6 py-3 text-sm font-bold">Reopen checkout</button> : null}
      </section> : null}

      {status ? <p role="status" className="mt-5 rounded-xl border border-[var(--ng-border)] bg-white p-4 font-semibold">{status}</p> : null}
      {error ? <p role="alert" className="mt-5 rounded-xl border border-red-300 bg-white p-4 font-semibold">{error}</p> : null}
    </main>
  );
}
