from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from types import MappingProxyType
from typing import Mapping

from app.schemas.classification import (
    AcceptanceDecision,
    DecisionDestination,
    DecisionReason,
    DecisionStatus,
    VisionPrediction,
)


@dataclass(frozen=True)
class WeightRange:
    minimum_g: Decimal
    maximum_g: Decimal

    def __post_init__(self) -> None:
        if self.minimum_g < 0 or self.minimum_g > self.maximum_g:
            raise ValueError("El rango de peso debe ser no negativo y válido.")

    def contains(self, weight_g: Decimal) -> bool:
        return self.minimum_g <= weight_g <= self.maximum_g


@dataclass(frozen=True)
class AcceptancePolicy:
    minimum_confidence: float
    weight_ranges_g: Mapping[str, WeightRange]

    def __post_init__(self) -> None:
        if not isfinite(self.minimum_confidence) or not (
            0 <= self.minimum_confidence <= 1
        ):
            raise ValueError("La confianza mínima debe estar entre 0 y 1.")


# Initial estimates for empty containers; replace them with prototype measurements.
PROVISIONAL_WEIGHT_RANGES_G: Mapping[str, WeightRange] = MappingProxyType(
    {
        "BOTELLA_PLASTICA": WeightRange(Decimal("5"), Decimal("100")),
        "CARTON": WeightRange(Decimal("5"), Decimal("60")),
        "LATA": WeightRange(Decimal("8"), Decimal("40")),
        "VIDRIO": WeightRange(Decimal("50"), Decimal("1500")),
    }
)

# This is a starting point for the prototype, not a calibrated model threshold.
PROVISIONAL_ACCEPTANCE_POLICY = AcceptancePolicy(
    minimum_confidence=0.70,
    weight_ranges_g=PROVISIONAL_WEIGHT_RANGES_G,
)

_ACCEPTED_DESTINATIONS: Mapping[str, DecisionDestination] = MappingProxyType(
    {
        "BOTELLA_PLASTICA": DecisionDestination.BOTELLA_PLASTICA,
        "LATA": DecisionDestination.LATA,
    }
)
_EXPECTED_METAL_SIGNAL: Mapping[str, bool] = MappingProxyType(
    {
        "BOTELLA_PLASTICA": False,
        "LATA": True,
    }
)
_REJECTED_CLASSES = frozenset({"CARTON", "VIDRIO"})


def _decision(
    status: DecisionStatus,
    reason: DecisionReason,
    material: str | None,
    destination: DecisionDestination = DecisionDestination.REJECT_BIN,
) -> AcceptanceDecision:
    return AcceptanceDecision(
        status=status,
        reason_code=reason,
        destination=destination,
        material=material,
    )


def decide_acceptance(
    prediction: VisionPrediction,
    *,
    weight_g: Decimal,
    metal_detected: bool,
    policy: AcceptancePolicy = PROVISIONAL_ACCEPTANCE_POLICY,
) -> AcceptanceDecision:
    """Evaluate the demo acceptance rules without persisting events or awarding points."""
    material = prediction.class_name

    if not weight_g.is_finite() or weight_g < 0:
        return _decision(
            DecisionStatus.REJECTED,
            DecisionReason.INVALID_WEIGHT,
            material,
        )

    if prediction.confidence < policy.minimum_confidence:
        return _decision(
            DecisionStatus.REJECTED,
            DecisionReason.CONFIDENCE_BELOW_MINIMUM,
            material,
        )

    weight_range = policy.weight_ranges_g.get(material)
    if weight_range is None:
        return _decision(
            DecisionStatus.REJECTED,
            DecisionReason.UNKNOWN_CLASS,
            material,
        )

    if not weight_range.contains(weight_g):
        status = (
            DecisionStatus.INCONCLUSIVE
            if material in _REJECTED_CLASSES
            else DecisionStatus.REJECTED
        )
        reason = (
            DecisionReason.CLASS_WEIGHT_MISMATCH
            if material in _REJECTED_CLASSES
            else DecisionReason.WEIGHT_OUT_OF_RANGE
        )
        return _decision(status, reason, material)

    if material in _REJECTED_CLASSES:
        return _decision(
            DecisionStatus.REJECTED,
            DecisionReason.MATERIAL_NOT_ACCEPTED,
            material,
        )

    if metal_detected is not _EXPECTED_METAL_SIGNAL[material]:
        return _decision(
            DecisionStatus.REJECTED,
            DecisionReason.INDUCTIVE_MISMATCH,
            material,
        )

    return _decision(
        DecisionStatus.ACCEPTED,
        DecisionReason.ACCEPTED,
        material,
        destination=_ACCEPTED_DESTINATIONS[material],
    )
