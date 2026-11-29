from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.recycling import RecyclingTransactionInput, RecyclingTransactionResponse
from app.models.usuario import Usuario
from app.routers.classifications import verify_machine_access
from app.services.recycling_service import (
    RecyclingValidationError,
    create_recycling_transaction,
)


router = APIRouter(prefix="/recycling", tags=["reciclaje"])


@router.post(
    "/transactions",
    response_model=RecyclingTransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una transacción aceptada",
)
def register_transaction(
    payload: RecyclingTransactionInput,
    db: Session = Depends(get_db),
    _: None = Depends(verify_machine_access),
) -> RecyclingTransactionResponse:
    try:
        transaction = create_recycling_transaction(
            db,
            id_usuario=payload.id_usuario,
            id_sesion_anonima=payload.id_sesion_anonima,
            detalles=[detail.model_dump() for detail in payload.detalles],
        )
    except RecyclingValidationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_RECYCLING_TRANSACTION", "message": str(exc)},
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail={
                "code": "PERSISTENCE_ERROR",
                "message": "No fue posible registrar la transacción.",
            },
        ) from exc

    user = db.get(Usuario, transaction.id_usuario) if transaction.id_usuario else None
    return RecyclingTransactionResponse(
        id_transaccion=transaction.id_transaccion,
        id_usuario=transaction.id_usuario,
        id_sesion_anonima=transaction.id_sesion_anonima,
        puntos_totales=transaction.puntos_totales,
        puntos_acumulados=user.puntos_acumulados if user else None,
        detalles=[
            {
                "id_detalle": detail.id_detalle,
                "id_categoria": detail.id_categoria,
                "nombre_categoria": detail.categoria.nombre_categoria,
                "cantidad_categoria": detail.cantidad_categoria,
                "peso_promedio_categoria": detail.peso_promedio_categoria,
                "puntos_por_item": detail.categoria.puntos_otorgados,
                "puntos_generados": detail.puntos_generados,
            }
            for detail in transaction.detalles
        ],
    )
