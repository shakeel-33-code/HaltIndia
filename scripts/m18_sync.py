from __future__ import annotations

from pathlib import Path


def replace(path: str, old: str, new: str) -> None:
    target = Path(path)
    content = target.read_text()
    if old not in content:
        raise SystemExit(f"M18 sync anchor not found in {path}: {old[:100]!r}")
    target.write_text(content.replace(old, new, 1))


# Wire commercial routers and a deliberately manual external payout-instruction provider.
replace(
    "backend/src/nomadgrid/app.py",
    "from nomadgrid.community.router import public_router as community_public_router\n",
    "from nomadgrid.community.router import public_router as community_public_router\n"
    "from nomadgrid.commercial.provider import ManualExternalPayoutProvider, PayoutProvider\n"
    "from nomadgrid.commercial.router import admin_router as commercial_admin_router\n"
    "from nomadgrid.commercial.router import host_router as commercial_host_router\n"
    "from nomadgrid.commercial.router import me_router as commercial_me_router\n",
)
replace(
    "backend/src/nomadgrid/app.py",
    "    routing_provider: RoutingProvider | None = None,\n) -> FastAPI:\n",
    "    routing_provider: RoutingProvider | None = None,\n"
    "    payout_provider: PayoutProvider | None = None,\n"
    ") -> FastAPI:\n",
)
replace(
    "backend/src/nomadgrid/app.py",
    "        app.state.payment_provider = payment_provider or _default_payment_provider(settings)\n",
    "        app.state.payment_provider = payment_provider or _default_payment_provider(settings)\n"
    "        app.state.payout_provider = payout_provider or ManualExternalPayoutProvider()\n",
)
replace(
    "backend/src/nomadgrid/app.py",
    '        version="0.17.0",\n',
    '        version="0.18.0",\n',
)
replace(
    "backend/src/nomadgrid/app.py",
    "    app.include_router(payment_admin_router)\n",
    "    app.include_router(payment_admin_router)\n"
    "    app.include_router(commercial_me_router)\n"
    "    app.include_router(commercial_host_router)\n"
    "    app.include_router(commercial_admin_router)\n",
)

# Charge the immutable commercial total rather than the resource-only price.
replace(
    "backend/src/nomadgrid/payments/router.py",
    "from nomadgrid.pricing.service import get_or_create_booking_price_snapshot\n",
    "from nomadgrid.commercial.service import get_or_create_booking_commercial_snapshot\n",
)
replace(
    "backend/src/nomadgrid/payments/router.py",
    "    snapshot = await get_or_create_booking_price_snapshot(\n"
    "        session,\n"
    "        booking_id=booking_id,\n"
    "        traveller_user_id=current_user.id,\n"
    "    )\n",
    "    snapshot = await get_or_create_booking_commercial_snapshot(\n"
    "        session,\n"
    "        booking_id=booking_id,\n"
    "        traveller_user_id=current_user.id,\n"
    "    )\n",
)
replace(
    "backend/src/nomadgrid/payments/router.py",
    "            amount_minor=snapshot.total_minor,\n",
    "            amount_minor=snapshot.gross_collected_minor,\n",
)
replace(
    "backend/src/nomadgrid/payments/router.py",
    "        provider_order.amount_minor != snapshot.total_minor\n",
    "        provider_order.amount_minor != snapshot.gross_collected_minor\n",
)
replace(
    "backend/src/nomadgrid/payments/router.py",
    '            "amount_minor": snapshot.total_minor,\n',
    '            "amount_minor": snapshot.gross_collected_minor,\n',
)

# Project captured/refunded provider truth into the balanced commercial subledger.
replace(
    "backend/src/nomadgrid/payments/service.py",
    "from sqlalchemy import text\n\n",
    "from sqlalchemy import text\n\n"
    "from nomadgrid.commercial.service import record_capture_financials, record_refund_financials\n",
)
replace(
    "backend/src/nomadgrid/payments/service.py",
    "        booking_result = await session.execute(\n"
    "            text(\"SELECT status, traveller_user_id FROM bookings WHERE id=:booking_id FOR UPDATE\"),\n",
    "        await record_capture_financials(\n"
    "            session,\n"
    "            booking_id=cast(UUID, payment_order[\"booking_id\"]),\n"
    "            traveller_user_id=cast(UUID, payment_order[\"traveller_user_id\"]),\n"
    "            payment_transaction_id=cast(UUID, transaction_id),\n"
    "        )\n"
    "        booking_result = await session.execute(\n"
    "            text(\"SELECT status, traveller_user_id FROM bookings WHERE id=:booking_id FOR UPDATE\"),\n",
)
replace(
    "backend/src/nomadgrid/payments/service.py",
    "    total_result = await session.execute(\n"
    "        text(\n"
    "            \"SELECT COALESCE(SUM(amount_minor),0) FROM refunds \"\n",
    "    await record_refund_financials(\n"
    "        session,\n"
    "        booking_id=cast(UUID, refund_row[\"booking_id\"]),\n"
    "        refund_id=cast(UUID, refund_row[\"id\"]),\n"
    "        amount_minor=int(cast(int, refund_row[\"amount_minor\"])),\n"
    "        traveller_user_id=cast(UUID, refund_row[\"traveller_user_id\"]),\n"
    "    )\n"
    "    total_result = await session.execute(\n"
    "        text(\n"
    "            \"SELECT COALESCE(SUM(amount_minor),0) FROM refunds \"\n",
)

# M18 migration proof and integration regression are part of ordinary read-only CI.
replace(
    ".github/workflows/ci.yml",
    "      - name: Re-prove milestone 17 migration rollback\n",
    "      - name: Re-prove milestone 18 migration rollback\n",
)
replace(
    ".github/workflows/ci.yml",
    "        run: cd backend && uv run alembic downgrade 0017 && uv run alembic upgrade head\n",
    "        run: cd backend && uv run alembic downgrade 0018 && uv run alembic upgrade head\n",
)
replace(
    ".github/workflows/ci.yml",
    "            tests/test_m17_integration.py\n",
    "            tests/test_m17_integration.py \\\n            tests/test_m18_integration.py\n",
)

# Durable repository source of truth.
build_log = Path("docs/BUILD_LOG.md")
entry = """

---

## 2026-08-23 — Milestone 18 commercial and financial hardening

Added versioned commercial policy revisions, immutable per-booking commercial snapshots, a balanced append-only marketplace subledger, supplier earnings, verified payout-destination references, deterministic settlement batches, manual-external payout instructions and confirmation, payment-dispute evidence, immutable invoice records and commercial metrics. Payment orders now use the server-owned commercial total rather than a browser-supplied or resource-only amount; captured payments and processed refunds project into balanced financial journals without changing provider truth.

NomadGrid does not hard-code a five-percent commission or tax assumption. Global baseline policies preserve prior zero-fee behavior and administrators may approve explicit versioned corridor/category policies. Tax rates and applicability remain reviewed configuration rather than legal inference. The payout boundary is intentionally manual-external in M18: the system creates a deterministic instruction, but never claims funds moved until an administrator records the external transfer reference. No bank credentials are stored in the marketplace domain.

Alembic `0019` carries the commercial schema. CI proves `0019 -> 0018 -> 0019` and runs the full M0–M18 regression suite. Production-grade automated payout rails, jurisdiction-specific tax automation, ERP export and automated dispute-provider ingestion remain later provider/compliance work.
"""
content = build_log.read_text()
if "Milestone 18 commercial and financial hardening" not in content:
    build_log.write_text(content.rstrip() + entry + "\n")

boundaries = Path("docs/architecture/domain-boundaries.md")
section = """

## Commercial and financial hardening

- The `commercial` module owns versioned marketplace fee/cancellation/settlement policy, immutable booking commercial snapshots, balanced commercial journals, supplier earnings, payout instructions, settlements, dispute evidence and invoice records. It does not own payment-provider capture truth, booking allocation, listing trust or tax-law interpretation.
- Booking payment orders use the server-owned immutable commercial total. Clients cannot supply payable amounts, fees, tax or supplier earnings.
- `PaymentProvider` remains the acquisition/refund boundary. Supplier settlement is deliberately separate; M18 uses a manual-external `PayoutProvider` that creates auditable instructions but cannot assert that money moved.
- Financial journals and entries are append-only and balanced. Refunds and later financial exceptions create compensating records rather than rewriting capture history.
- Supplier payout destinations are opaque external references. Raw bank credentials, card credentials and provider secrets must not enter domain tables, audit metadata, telemetry or outbox payloads.
- Tax basis/rates are versioned configuration only. Jurisdiction-specific tax determination remains a policy/compliance responsibility outside M18.
"""
content = boundaries.read_text()
if "## Commercial and financial hardening" not in content:
    boundaries.write_text(content.rstrip() + section + "\n")
