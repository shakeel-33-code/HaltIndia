from __future__ import annotations

from enum import StrEnum
from typing import NamedTuple


class CompatibilityStatus(StrEnum):
    COMPATIBLE = "compatible"
    INCOMPATIBLE = "incompatible"
    UNKNOWN = "unknown"


class ConstraintOutcome(StrEnum):
    EXCEEDED = "exceeded"
    UNKNOWN_VEHICLE = "unknown_vehicle"
    UNKNOWN_LISTING = "unknown_listing"


class CompatibilityReason(NamedTuple):
    constraint: str
    outcome: ConstraintOutcome
    vehicle_value: int | None
    listing_limit: int | None


class VehicleDimensions(NamedTuple):
    height_cm: int | None
    width_cm: int | None
    length_cm: int | None
    weight_kg: int | None


class ParkingConstraints(NamedTuple):
    max_height_cm: int | None
    max_width_cm: int | None
    max_length_cm: int | None
    max_weight_kg: int | None
    gate_width_cm: int | None


class CompatibilityResult(NamedTuple):
    status: CompatibilityStatus
    reasons: tuple[CompatibilityReason, ...]


def _evaluate(
    constraint: str,
    vehicle_value: int | None,
    listing_limit: int | None,
) -> CompatibilityReason | None:
    if vehicle_value is None:
        return CompatibilityReason(
            constraint=constraint,
            outcome=ConstraintOutcome.UNKNOWN_VEHICLE,
            vehicle_value=None,
            listing_limit=listing_limit,
        )
    if listing_limit is None:
        return CompatibilityReason(
            constraint=constraint,
            outcome=ConstraintOutcome.UNKNOWN_LISTING,
            vehicle_value=vehicle_value,
            listing_limit=None,
        )
    if vehicle_value > listing_limit:
        return CompatibilityReason(
            constraint=constraint,
            outcome=ConstraintOutcome.EXCEEDED,
            vehicle_value=vehicle_value,
            listing_limit=listing_limit,
        )
    return None


def evaluate_compatibility(
    vehicle: VehicleDimensions,
    parking: ParkingConstraints,
) -> CompatibilityResult:
    """Evaluate hard physical compatibility conservatively.

    Missing safety-critical data never means unlimited capacity. Any exceeded constraint makes the
    result incompatible. If no constraint is exceeded but at least one required comparison is
    unknown, the result is unknown. Only fully-known passing constraints are compatible.
    """

    checks = (
        ("height", vehicle.height_cm, parking.max_height_cm),
        ("width", vehicle.width_cm, parking.max_width_cm),
        ("length", vehicle.length_cm, parking.max_length_cm),
        ("weight", vehicle.weight_kg, parking.max_weight_kg),
        ("gate_width", vehicle.width_cm, parking.gate_width_cm),
    )
    reasons = tuple(
        reason
        for constraint, vehicle_value, listing_limit in checks
        if (reason := _evaluate(constraint, vehicle_value, listing_limit)) is not None
    )

    if any(reason.outcome is ConstraintOutcome.EXCEEDED for reason in reasons):
        return CompatibilityResult(CompatibilityStatus.INCOMPATIBLE, reasons)
    if reasons:
        return CompatibilityResult(CompatibilityStatus.UNKNOWN, reasons)
    return CompatibilityResult(CompatibilityStatus.COMPATIBLE, ())
