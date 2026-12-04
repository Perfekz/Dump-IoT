from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.correccion_clasificacion import CorreccionClasificacion
from app.models.evento_clasificacion import EventoClasificacion
from app.schemas.classification import VisionPrediction
from app.services.acceptance_service import decide_acceptance


CLASS_IDS = {
    "BOTELLA_PLASTICA": 0,
    "CARTON": 1,
    "LATA": 2,
    "VIDRIO": 3,
}


class ClassificationEventNotFoundError(LookupError):
    pass


class ClassificationAlreadyTransactedError(ValueError):
    pass


def correct_classification(
    db: Session,
    *,
    event_id: UUID,
    admin_user_id: int,
    material: str,
    reason: str,
) -> EventoClasificacion:
    event = db.scalar(
        select(EventoClasificacion)
        .options(selectinload(EventoClasificacion.correcciones))
        .where(EventoClasificacion.event_id == event_id)
    )
    if event is None:
        raise ClassificationEventNotFoundError("El evento de clasificación no existe.")
    if event.id_transaccion is not None:
        raise ClassificationAlreadyTransactedError(
            "No se puede corregir un evento que ya está vinculado a una transacción."
        )

    original_prediction = VisionPrediction.model_validate(event.prediction)
    corrected_prediction = original_prediction.model_copy(
        update={
            "class_id": CLASS_IDS[material],
            "class_name": material,
        }
    )
    decision = decide_acceptance(
        corrected_prediction,
        weight_g=event.weight_g,
        metal_detected=event.metal_detected,
    )
    correction = CorreccionClasificacion(
        event_id=event.event_id,
        id_admin=admin_user_id,
        material_corregido=material,
        motivo=reason,
        decision=decision.model_dump(mode="json"),
    )
    event.correcciones.append(correction)

    try:
        db.commit()
        db.refresh(event)
    except SQLAlchemyError:
        db.rollback()
        raise
    return event
