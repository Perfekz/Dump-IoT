from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.historial_recompensa import HistorialRecompensa
from app.models.premio import Premio
from app.models.usuario import Usuario
from app.schemas.rewards import PrizeCreate, PrizeUpdate


class RewardValidationError(ValueError):
    pass


class InsufficientPointsError(RewardValidationError):
    pass


def list_prizes(db: Session, *, active_only: bool) -> list[Premio]:
    statement = select(Premio).order_by(Premio.id_premio)
    if active_only:
        statement = statement.where(Premio.activo.is_(True))
    return list(db.scalars(statement))


def create_prize(db: Session, payload: PrizeCreate) -> Premio:
    if not payload.nombre_premio.strip() or not payload.descripcion.strip():
        raise RewardValidationError("El nombre y la descripción no pueden estar vacíos.")
    prize = Premio(
        nombre_premio=payload.nombre_premio.strip(),
        descripcion=payload.descripcion.strip(),
        puntos_requeridos=payload.puntos_requeridos,
        activo=True,
    )
    db.add(prize)
    try:
        db.commit()
        db.refresh(prize)
        return prize
    except IntegrityError:
        db.rollback()
        raise


def update_prize(
    db: Session,
    prize_id: int,
    payload: PrizeUpdate,
) -> Premio | None:
    prize = db.get(Premio, prize_id)
    if prize is None:
        return None

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise RewardValidationError("Indica al menos un campo para actualizar.")
    for field in ("nombre_premio", "descripcion", "puntos_requeridos", "activo"):
        if field in changes and changes[field] is None:
            raise RewardValidationError(f"{field} no puede ser nulo.")
    for field in ("nombre_premio", "descripcion"):
        if field in changes:
            changes[field] = changes[field].strip()
            if not changes[field]:
                raise RewardValidationError(f"{field} no puede estar vacío.")

    for field, value in changes.items():
        setattr(prize, field, value)
    try:
        db.commit()
        db.refresh(prize)
        return prize
    except IntegrityError:
        db.rollback()
        raise


def redeem_prize(
    db: Session,
    *,
    user_id: int,
    prize_id: int,
) -> HistorialRecompensa:
    prize = db.get(Premio, prize_id)
    if prize is None or not prize.activo:
        raise RewardValidationError("El premio no existe o no está disponible.")

    user = db.get(Usuario, user_id)
    if user is None:
        raise RewardValidationError("El usuario no existe.")

    try:
        result = db.execute(
            update(Usuario)
            .where(
                Usuario.id_usuario == user_id,
                Usuario.puntos_acumulados - Usuario.puntos_canjeados
                >= prize.puntos_requeridos,
            )
            .values(
                puntos_canjeados=Usuario.puntos_canjeados + prize.puntos_requeridos
            )
        )
        if result.rowcount != 1:
            raise InsufficientPointsError("No tienes suficientes puntos para este premio.")

        redemption = HistorialRecompensa(
            id_usuario=user_id,
            id_premio=prize_id,
            nombre_premio=prize.nombre_premio,
            puntos_canjeados=prize.puntos_requeridos,
        )
        db.add(redemption)
        db.commit()
        db.refresh(redemption)
        return redemption
    except (RewardValidationError, SQLAlchemyError):
        db.rollback()
        raise


def list_reward_history(
    db: Session,
    *,
    user_id: int | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[HistorialRecompensa]:
    statement = (
        select(HistorialRecompensa)
        .order_by(HistorialRecompensa.fecha_canje.desc())
        .limit(limit)
        .offset(offset)
    )
    if user_id is not None:
        statement = statement.where(HistorialRecompensa.id_usuario == user_id)
    if start is not None:
        statement = statement.where(HistorialRecompensa.fecha_canje >= start)
    if end is not None:
        statement = statement.where(HistorialRecompensa.fecha_canje <= end)
    return list(db.scalars(statement))
