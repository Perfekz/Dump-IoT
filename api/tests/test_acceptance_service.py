from decimal import Decimal

import pytest

from app.schemas.classification import VisionPrediction
from app.services.acceptance_service import (
    AcceptancePolicy,
    DecisionDestination,
    DecisionReason,
    DecisionStatus,
    PROVISIONAL_ACCEPTANCE_POLICY,
    PROVISIONAL_WEIGHT_RANGES_G,
    decide_acceptance,
)


def prediction(class_name: str, confidence: float = 0.9) -> VisionPrediction:
    return VisionPrediction(
        model_version="test-model",
        image_width=320,
        image_height=320,
        class_id=0,
        class_name=class_name,
        confidence=confidence,
    )


@pytest.mark.parametrize(
    ("material", "weight", "metal_detected", "destination"),
    [
        ("BOTELLA_PLASTICA", "25", False, DecisionDestination.BOTELLA_PLASTICA),
        ("LATA", "15", True, DecisionDestination.LATA),
    ],
)
def test_accepts_supported_material_with_consistent_physical_readings(
    material: str,
    weight: str,
    metal_detected: bool,
    destination: DecisionDestination,
) -> None:
    result = decide_acceptance(
        prediction(material),
        weight_g=Decimal(weight),
        metal_detected=metal_detected,
    )

    assert result.status is DecisionStatus.ACCEPTED
    assert result.reason_code is DecisionReason.ACCEPTED
    assert result.destination is destination


@pytest.mark.parametrize(
    ("material", "metal_detected"),
    [
        ("BOTELLA_PLASTICA", True),
        ("LATA", False),
    ],
)
def test_rejects_supported_material_when_inductive_signal_conflicts(
    material: str,
    metal_detected: bool,
) -> None:
    result = decide_acceptance(
        prediction(material),
        weight_g=Decimal("20"),
        metal_detected=metal_detected,
    )

    assert result.status is DecisionStatus.REJECTED
    assert result.reason_code is DecisionReason.INDUCTIVE_MISMATCH
    assert result.destination is DecisionDestination.REJECT_BIN


@pytest.mark.parametrize(
    ("material", "weight"),
    [("CARTON", "30"), ("VIDRIO", "500")],
)
def test_rejects_demo_materials_inside_their_provisional_weight_ranges(
    material: str,
    weight: str,
) -> None:
    result = decide_acceptance(
        prediction(material),
        weight_g=Decimal(weight),
        metal_detected=False,
    )

    assert result.status is DecisionStatus.REJECTED
    assert result.reason_code is DecisionReason.MATERIAL_NOT_ACCEPTED
    assert result.destination is DecisionDestination.REJECT_BIN


@pytest.mark.parametrize(
    ("material", "weight"),
    [("CARTON", "100"), ("VIDRIO", "10")],
)
def test_marks_rejected_material_inconclusive_when_weight_does_not_confirm_class(
    material: str,
    weight: str,
) -> None:
    result = decide_acceptance(
        prediction(material),
        weight_g=Decimal(weight),
        metal_detected=False,
    )

    assert result.status is DecisionStatus.INCONCLUSIVE
    assert result.reason_code is DecisionReason.CLASS_WEIGHT_MISMATCH
    assert result.destination is DecisionDestination.REJECT_BIN


def test_rejects_confidence_below_the_provisional_minimum() -> None:
    result = decide_acceptance(
        prediction("BOTELLA_PLASTICA", confidence=0.69),
        weight_g=Decimal("25"),
        metal_detected=False,
    )

    assert result.status is DecisionStatus.REJECTED
    assert result.reason_code is DecisionReason.CONFIDENCE_BELOW_MINIMUM


def test_confidence_at_minimum_is_eligible_for_physical_checks() -> None:
    result = decide_acceptance(
        prediction(
            "BOTELLA_PLASTICA",
            confidence=PROVISIONAL_ACCEPTANCE_POLICY.minimum_confidence,
        ),
        weight_g=Decimal("25"),
        metal_detected=False,
    )

    assert result.status is DecisionStatus.ACCEPTED


def test_weight_range_boundaries_are_inclusive() -> None:
    weight_range = PROVISIONAL_WEIGHT_RANGES_G["LATA"]

    lower = decide_acceptance(
        prediction("LATA"),
        weight_g=weight_range.minimum_g,
        metal_detected=True,
    )
    upper = decide_acceptance(
        prediction("LATA"),
        weight_g=weight_range.maximum_g,
        metal_detected=True,
    )

    assert lower.status is DecisionStatus.ACCEPTED
    assert upper.status is DecisionStatus.ACCEPTED


def test_rejects_unrecognized_model_class() -> None:
    result = decide_acceptance(
        prediction("OTRO"),
        weight_g=Decimal("20"),
        metal_detected=False,
    )

    assert result.status is DecisionStatus.REJECTED
    assert result.reason_code is DecisionReason.UNKNOWN_CLASS
    assert result.destination is DecisionDestination.REJECT_BIN


def test_rejects_invalid_weight() -> None:
    result = decide_acceptance(
        prediction("BOTELLA_PLASTICA"),
        weight_g=Decimal("-1"),
        metal_detected=False,
    )

    assert result.status is DecisionStatus.REJECTED
    assert result.reason_code is DecisionReason.INVALID_WEIGHT


def test_acceptance_policy_rejects_invalid_confidence_threshold() -> None:
    with pytest.raises(ValueError, match="confianza mínima"):
        AcceptancePolicy(
            minimum_confidence=1.1,
            weight_ranges_g=PROVISIONAL_WEIGHT_RANGES_G,
        )
