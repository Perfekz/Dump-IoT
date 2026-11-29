from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_admin
from app.models.usuario import Usuario
from app.schemas.history import RecyclingHistoryResponse
from app.services.history_service import list_recycling_history


router = APIRouter(tags=["historial de reciclaje"])


def _validate_date_range(start: datetime | None, end: datetime | None) -> None:
    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_DATE_RANGE", "message": "La fecha inicial supera la final."},
        )


def _to_response(transaction) -> RecyclingHistoryResponse:
    return RecyclingHistoryResponse(
        id_transaccion=transaction.id_transaccion,
        id_usuario=transaction.id_usuario,
        id_sesion_anonima=transaction.id_sesion_anonima,
        fecha_transaccion=transaction.fecha_transaccion,
        puntos_totales=transaction.puntos_totales,
        detalles=[
            {
                "id_categoria": detail.id_categoria,
                "nombre_categoria": detail.categoria.nombre_categoria,
                "cantidad_categoria": detail.cantidad_categoria,
                "peso_promedio_categoria": detail.peso_promedio_categoria,
                "puntos_generados": detail.puntos_generados,
            }
            for detail in transaction.detalles
        ],
    )


@router.get(
    "/me/recycling-history",
    response_model=list[RecyclingHistoryResponse],
    summary="Consultar mi historial de reciclaje",
)
def get_my_recycling_history(
    start: datetime | None = Query(default=None, alias="desde"),
    end: datetime | None = Query(default=None, alias="hasta"),
    category_id: int | None = Query(default=None, gt=0, alias="id_categoria"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecyclingHistoryResponse]:
    _validate_date_range(start, end)
    transactions = list_recycling_history(
        db,
        user_id=user.id_usuario,
        start=start,
        end=end,
        category_id=category_id,
        limit=limit,
        offset=offset,
    )
    return [_to_response(transaction) for transaction in transactions]


@router.get(
    "/admin/recycling-history",
    response_model=list[RecyclingHistoryResponse],
    summary="Consultar el historial global de reciclaje",
)
def get_all_recycling_history(
    user_id: int | None = Query(default=None, gt=0, alias="id_usuario"),
    start: datetime | None = Query(default=None, alias="desde"),
    end: datetime | None = Query(default=None, alias="hasta"),
    category_id: int | None = Query(default=None, gt=0, alias="id_categoria"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[RecyclingHistoryResponse]:
    _validate_date_range(start, end)
    transactions = list_recycling_history(
        db,
        user_id=user_id,
        start=start,
        end=end,
        category_id=category_id,
        limit=limit,
        offset=offset,
    )
    return [_to_response(transaction) for transaction in transactions]
