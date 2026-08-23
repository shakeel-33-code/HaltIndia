from __future__ import annotations

from pathlib import Path


def replace(path: str, old: str, new: str, *, count: int = 1) -> None:
    target = Path(path)
    content = target.read_text()
    if old not in content:
        raise SystemExit(f"anchor not found in {path}: {old[:120]!r}")
    target.write_text(content.replace(old, new, count))


path = "backend/src/nomadgrid/commercial/service.py"
replace(
    path,
    "from dataclasses import dataclass\n",
    "from collections.abc import Mapping\nfrom dataclasses import dataclass\n",
)
replace(
    path,
    "def _snapshot(row: object) -> CommercialSnapshot:\n"
    "    mapping = cast(dict[str, object], dict(cast(object, row)))\n",
    "def _snapshot(row: Mapping[str, object]) -> CommercialSnapshot:\n"
    "    mapping = dict(row)\n",
)
replace(
    path,
    "    grouped: dict[tuple[UUID, str, str], list[object]] = {}\n",
    "    grouped: dict[tuple[UUID, str, str], list[Mapping[str, object]]] = {}\n",
)
replace(
    path,
    '        amount = sum(int(cast(int, item["payable_minor"])) for item in group)\n',
    "        amount = 0\n"
    "        for item in group:\n"
    '            amount += cast(int, item["payable_minor"])\n',
)
replace(
    path,
    '                    "amount": int(cast(int, item["payable_minor"])),\n',
    '                    "amount": cast(int, item["payable_minor"]),\n',
)
replace(
    path,
    '                    int(cast(int, item["amount_minor"])),\n',
    '                    cast(int, item["amount_minor"]),\n',
)
replace(
    path,
    '("bank_clearing", "credit", int(cast(int, item["amount_minor"])), None),\n',
    '("bank_clearing", "credit", cast(int, item["amount_minor"]), None),\n',
)

path = "backend/src/nomadgrid/payments/service.py"
replace(
    path,
    "cast(UUID, transaction_id)",
    "transaction_id",
    count=3,
)
replace(
    path,
    'amount_minor=int(cast(int, refund_row["amount_minor"])),\n',
    'amount_minor=cast(int, refund_row["amount_minor"]),\n',
)
