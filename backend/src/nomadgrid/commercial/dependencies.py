from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Request

from nomadgrid.commercial.provider import PayoutProvider


def get_payout_provider(request: Request) -> PayoutProvider:
    return cast(PayoutProvider, request.app.state.payout_provider)


PayoutProviderDep = Annotated[PayoutProvider, Depends(get_payout_provider)]
