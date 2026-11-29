from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_admin
from app.models.historial_recompensa import HistorialRecompensa
from app.models.premio import Premio
from app.models.usuario import Usuario
from app.schemas.rewards import (
    PrizeCreate,
    PrizeResponse,
    PrizeUpdate,
    RewardHistoryResponse,
)
from app.services.reward_service import (
    InsufficientPointsError,
    RewardValidationError,
    create_prize,
    list_prizes,
    list_reward_history,
    redeem_prize,
    update_prize,
)


router = APIRouter(tags=["premios y recompensas"])


def _validate_date_range(start: datetime | None, end: datetime | None) -> None:
    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_DATE_RANGE", "message": "La fecha inicial supera la final."},
        )


@router.get("/prizes", response_model=list[PrizeResponse], summary="Consultar premios disponibles")
def get_prizes(
    _: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Premio]:
    return list_prizes(db, active_only=True)


@router.get(
    "/admin/prizes",
    response_model=list[PrizeResponse],
    summary="Consultar todos los premios",
)
def get_all_prizes(
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[Premio]:
    return list_prizes(db, active_only=False)


@router.post(
    "/admin/prizes",
    response_model=PrizeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un premio",
)
def post_prize(
    payload: PrizeCreate,
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Premio:
    try:
        return create_prize(db, payload)
    except RewardValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_PRIZE", "message": str(exc)},
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PRIZE_ALREADY_EXISTS", "message": "El nombre del premio ya existe."},
        ) from exc


@router.patch(
    "/admin/prizes/{prize_id}",
    response_model=PrizeResponse,
    summary="Editar o desactivar un premio",
)
def patch_prize(
    prize_id: int,
    payload: PrizeUpdate,
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Premio:
    try:
        prize = update_prize(db, prize_id, payload)
    except RewardValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_PRIZE", "message": str(exc)},
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PRIZE_ALREADY_EXISTS", "message": "El nombre del premio ya existe."},
        ) from exc
    if prize is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PRIZE_NOT_FOUND", "message": "El premio no existe."},
        )
    return prize


@router.post(
    "/me/redemptions/{prize_id}",
    response_model=RewardHistoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Canjear un premio",
)
def post_redemption(
    prize_id: int,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HistorialRecompensa:
    try:
        return redeem_prize(db, user_id=user.id_usuario, prize_id=prize_id)
    except InsufficientPointsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "INSUFFICIENT_POINTS", "message": str(exc)},
        ) from exc
    except RewardValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PRIZE_NOT_AVAILABLE", "message": str(exc)},
        ) from exc


@router.get(
    "/me/reward-history",
    response_model=list[RewardHistoryResponse],
    summary="Consultar mi historial de recompensas",
)
def get_my_reward_history(
    start: datetime | None = Query(default=None, alias="desde"),
    end: datetime | None = Query(default=None, alias="hasta"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[HistorialRecompensa]:
    _validate_date_range(start, end)
    return list_reward_history(
        db,
        user_id=user.id_usuario,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/admin/reward-history",
    response_model=list[RewardHistoryResponse],
    summary="Consultar el historial global de recompensas",
)
def get_all_reward_history(
    user_id: int | None = Query(default=None, gt=0, alias="id_usuario"),
    start: datetime | None = Query(default=None, alias="desde"),
    end: datetime | None = Query(default=None, alias="hasta"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[HistorialRecompensa]:
    _validate_date_range(start, end)
    return list_reward_history(
        db,
        user_id=user_id,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
    )
