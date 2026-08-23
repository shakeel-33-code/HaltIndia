from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class PayoutInstruction:
    reference: str
    supplier_reference: str
    amount_minor: int
    currency: str
    status: str


class PayoutProviderError(RuntimeError):
    pass


class PayoutProvider(Protocol):
    name: str

    async def create_instruction(
        self,
        *,
        supplier_reference: str,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> PayoutInstruction: ...


class ManualExternalPayoutProvider:
    """Creates an auditable payout instruction but never claims money moved.

    A finance operator executes the transfer in the reviewed external banking/provider
    console and later confirms the external reference through the admin API.
    """

    name = "manual_external"

    async def create_instruction(
        self,
        *,
        supplier_reference: str,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
    ) -> PayoutInstruction:
        if not supplier_reference:
            raise PayoutProviderError("Supplier payout destination is not configured")
        del idempotency_key
        return PayoutInstruction(
            reference=f"manual_{uuid4().hex}",
            supplier_reference=supplier_reference,
            amount_minor=amount_minor,
            currency=currency,
            status="pending_external",
        )
