from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Request

from nomadgrid.payments.provider import PaymentProvider


def get_payment_provider(request: Request) -> PaymentProvider:
    return cast(PaymentProvider, request.app.state.payment_provider)


PaymentProviderDep = Annotated[PaymentProvider, Depends(get_payment_provider)]
