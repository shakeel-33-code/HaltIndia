from nomadgrid.search.compatibility import (
    CompatibilityStatus,
    ParkingConstraints,
    VehicleDimensions,
    evaluate_compatibility,
)


def test_compatible_requires_all_hard_constraints_known_and_passing() -> None:
    result = evaluate_compatibility(
        VehicleDimensions(height_cm=280, width_cm=220, length_cm=620, weight_kg=3500),
        ParkingConstraints(
            max_height_cm=320,
            max_width_cm=260,
            max_length_cm=700,
            max_weight_kg=5000,
            gate_width_cm=250,
        ),
    )
    assert result.status is CompatibilityStatus.COMPATIBLE
    assert result.reasons == ()


def test_exceeded_constraint_is_incompatible_even_when_other_data_is_unknown() -> None:
    result = evaluate_compatibility(
        VehicleDimensions(height_cm=340, width_cm=220, length_cm=None, weight_kg=3500),
        ParkingConstraints(
            max_height_cm=320,
            max_width_cm=260,
            max_length_cm=None,
            max_weight_kg=5000,
            gate_width_cm=250,
        ),
    )
    assert result.status is CompatibilityStatus.INCOMPATIBLE
    assert any(
        reason.constraint == "height" and reason.outcome == "exceeded" for reason in result.reasons
    )


def test_missing_listing_limit_is_unknown_not_unlimited() -> None:
    result = evaluate_compatibility(
        VehicleDimensions(height_cm=280, width_cm=220, length_cm=620, weight_kg=3500),
        ParkingConstraints(
            max_height_cm=None,
            max_width_cm=260,
            max_length_cm=700,
            max_weight_kg=5000,
            gate_width_cm=250,
        ),
    )
    assert result.status is CompatibilityStatus.UNKNOWN
    assert any(
        reason.constraint == "height" and reason.outcome == "unknown_listing"
        for reason in result.reasons
    )
