import hashlib
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.evento_clasificacion import EventoClasificacion
from app.models.sesion_anonima import SesionAnonima
from app.schemas.classification import (
    AcceptanceDecision,
    ClassificationMetadata,
    VisionPrediction,
)
from app.services.acceptance_service import decide_acceptance


class EventIdConflictError(ValueError):
    pass


class UnknownAnonymousSessionError(ValueError):
    pass


@dataclass(frozen=True)
class ClassificationEventResult:
    prediction: VisionPrediction
    decision: AcceptanceDecision


def request_fingerprint(metadata: ClassificationMetadata, image_bytes: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(metadata.model_dump_json().encode("utf-8"))
    digest.update(b"\0")
    digest.update(image_bytes)
    return digest.hexdigest()


def find_classification_event(
    db: Session,
    *,
    event_id: UUID,
    metadata: ClassificationMetadata,
    image_bytes: bytes,
) -> ClassificationEventResult | None:
    event = db.get(EventoClasificacion, event_id)
    if event is None:
        return None
    if event.request_sha256 != request_fingerprint(metadata, image_bytes):
        raise EventIdConflictError(
            "El event_id ya fue utilizado con metadatos o imagen diferentes."
        )
    return _load_event_result(db, event, metadata)


def _load_event_result(
    db: Session,
    event: EventoClasificacion,
    metadata: ClassificationMetadata,
) -> ClassificationEventResult:
    prediction = VisionPrediction.model_validate(event.prediction)
    if event.decision is None:
        decision = decide_acceptance(
            prediction,
            weight_g=metadata.weight_g,
            metal_detected=metadata.metal_detected,
        )
        event.decision = decision.model_dump(mode="json")
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            raise
    else:
        decision = AcceptanceDecision.model_validate(event.decision)
    return ClassificationEventResult(prediction=prediction, decision=decision)


def persist_classification_event(
    db: Session,
    *,
    metadata: ClassificationMetadata,
    image_bytes: bytes,
    prediction: VisionPrediction,
    decision: AcceptanceDecision,
    machine_session_id: UUID | None = None,
    confirmed_material: str | None = None,
    effective_decision: AcceptanceDecision | None = None,
    reviewed_by_user_id: int | None = None,
    reviewed_at: datetime | None = None,
) -> ClassificationEventResult:
    fingerprint = request_fingerprint(metadata, image_bytes)
    if (
        metadata.anonymous_session_id is not None
        and db.get(SesionAnonima, metadata.anonymous_session_id) is None
    ):
        raise UnknownAnonymousSessionError("La sesión anónima no existe.")
    event = EventoClasificacion(
        event_id=metadata.event_id,
        machine_id=metadata.machine_id,
        weight_g=metadata.weight_g,
        metal_detected=metadata.metal_detected,
        captured_at=metadata.captured_at,
        anonymous_session_id=metadata.anonymous_session_id,
        id_sesion_maquina=machine_session_id,
        request_sha256=fingerprint,
        model_version=prediction.model_version,
        prediction=prediction.model_dump(mode="json"),
        decision=decision.model_dump(mode="json"),
        material_confirmado=confirmed_material,
        decision_efectiva=(
            effective_decision.model_dump(mode="json")
            if effective_decision is not None
            else None
        ),
        id_usuario_revision=reviewed_by_user_id,
        fecha_revision=reviewed_at,
    )
    db.add(event)
    try:
        db.commit()
        return ClassificationEventResult(prediction=prediction, decision=decision)
    except IntegrityError:
        db.rollback()
        existing = db.get(EventoClasificacion, metadata.event_id)
        if existing is not None and existing.request_sha256 == fingerprint:
            return _load_event_result(db, existing, metadata)
        raise EventIdConflictError(
            "El event_id ya fue utilizado con metadatos o imagen diferentes."
        )
    except SQLAlchemyError:
        db.rollback()
        raise


def list_classification_events(
    db: Session,
    *,
    machine_id: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[EventoClasificacion]:
    statement = (
        select(EventoClasificacion)
        .options(selectinload(EventoClasificacion.correcciones))
        .order_by(EventoClasificacion.fecha_registro.desc())
        .limit(limit)
        .offset(offset)
    )
    if machine_id is not None:
        statement = statement.where(EventoClasificacion.machine_id == machine_id)
    if start is not None:
        statement = statement.where(EventoClasificacion.captured_at >= start)
    if end is not None:
        statement = statement.where(EventoClasificacion.captured_at <= end)
    return list(db.scalars(statement))
