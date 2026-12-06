import os
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.sesion_maquina import SesionMaquina
from app.models.sesion_anonima import SesionAnonima
from app.services.recycling_service import (
    RecyclingValidationError,
    award_accepted_session_items,
    summarize_anonymous_machine_session,
)


SESSION_DURATION = timedelta(minutes=30)
CHAMBER_STATE_MAX_AGE = timedelta(seconds=15)


class MachineSessionNotFoundError(LookupError):
    pass


class MachineOccupiedError(ValueError):
    pass


class UserHasActiveMachineSessionError(ValueError):
    pass


class MachineNotReadyError(ValueError):
    pass


def chamber_empty_requires_camera() -> bool:
    """Si es verdadero, solo la cámara puede confirmar una cabina vacía.

    Con el valor por defecto, ``EMPTY`` se acepta únicamente desde
    ``POST /machines/{machine_id}/chamber-image``. Poner
    ``CHAMBER_EMPTY_REQUIRES_CAMERA=false`` restaura el reporte JSON de
    ``EMPTY`` (solo para pruebas sin cámara).
    """
    return os.getenv("CHAMBER_EMPTY_REQUIRES_CAMERA", "true").strip().lower() != "false"


def _expire_active_sessions(db: Session, now: datetime) -> None:
    result = db.execute(
        update(SesionMaquina)
        .where(
            SesionMaquina.estado == "ACTIVE",
            SesionMaquina.fecha_expiracion <= now,
        )
        .values(estado="EXPIRED")
        .execution_options(synchronize_session=False)
    )
    if result.rowcount:
        db.commit()


def get_active_session_for_user(
    db: Session,
    *,
    user_id: int,
    now: datetime | None = None,
) -> SesionMaquina | None:
    current_time = now or datetime.now(timezone.utc)
    _expire_active_sessions(db, current_time)
    return db.scalar(
        select(SesionMaquina).where(
            SesionMaquina.id_usuario == user_id,
            SesionMaquina.estado == "ACTIVE",
        )
    )


def get_active_session_for_anonymous_session(
    db: Session,
    *,
    anonymous_session_id: int,
    now: datetime | None = None,
) -> SesionMaquina | None:
    current_time = now or datetime.now(timezone.utc)
    _expire_active_sessions(db, current_time)
    return db.scalar(
        select(SesionMaquina).where(
            SesionMaquina.id_sesion_anonima == anonymous_session_id,
            SesionMaquina.estado == "ACTIVE",
        )
    )


def get_active_machine_session(
    db: Session,
    *,
    session_id: UUID,
    machine_id: str,
    now: datetime | None = None,
) -> SesionMaquina | None:
    current_time = now or datetime.now(timezone.utc)
    _expire_active_sessions(db, current_time)
    return db.scalar(
        select(SesionMaquina).where(
            SesionMaquina.id_sesion_maquina == session_id,
            SesionMaquina.machine_id == machine_id,
            SesionMaquina.estado == "ACTIVE",
        )
    )


def get_active_machine_session_for_machine(
    db: Session,
    *,
    machine_id: str,
    now: datetime | None = None,
) -> SesionMaquina | None:
    current_time = now or datetime.now(timezone.utc)
    _expire_active_sessions(db, current_time)
    return db.scalar(
        select(SesionMaquina).where(
            SesionMaquina.machine_id == machine_id,
            SesionMaquina.estado == "ACTIVE",
        )
    )


def report_machine_chamber_state(
    db: Session,
    *,
    machine_id: str,
    chamber_state: str,
    now: datetime | None = None,
) -> SesionMaquina | None:
    current_time = now or datetime.now(timezone.utc)
    session = get_active_machine_session_for_machine(
        db,
        machine_id=machine_id,
        now=current_time,
    )
    if session is None:
        return None

    session.estado_camara = chamber_state
    session.fecha_estado_camara = current_time
    try:
        db.commit()
        db.refresh(session)
    except SQLAlchemyError:
        db.rollback()
        raise
    return session


def machine_chamber_is_ready(
    session: SesionMaquina,
    *,
    now: datetime | None = None,
) -> bool:
    reported_at = session.fecha_estado_camara
    if session.estado_camara != "EMPTY" or reported_at is None:
        return False

    current_time = now or datetime.now(timezone.utc)
    if reported_at.tzinfo is None:
        reported_at = reported_at.replace(tzinfo=timezone.utc)
    age = current_time - reported_at
    return timedelta(0) <= age <= CHAMBER_STATE_MAX_AGE


def start_machine_session(
    db: Session,
    *,
    user_id: int,
    machine_id: str,
    now: datetime | None = None,
) -> tuple[SesionMaquina, bool]:
    return _start_machine_session(
        db,
        user_id=user_id,
        anonymous_session_id=None,
        machine_id=machine_id,
        now=now,
    )


def start_anonymous_machine_session(
    db: Session,
    *,
    anonymous_session_id: int,
    machine_id: str,
    now: datetime | None = None,
) -> tuple[SesionMaquina, bool]:
    return _start_machine_session(
        db,
        user_id=None,
        anonymous_session_id=anonymous_session_id,
        machine_id=machine_id,
        now=now,
    )


def _start_machine_session(
    db: Session,
    *,
    user_id: int | None,
    anonymous_session_id: int | None,
    machine_id: str,
    now: datetime | None = None,
) -> tuple[SesionMaquina, bool]:
    if (user_id is None) == (anonymous_session_id is None):
        raise ValueError("La sesión de máquina debe tener un usuario o sesión anónima.")
    if anonymous_session_id is not None and db.get(SesionAnonima, anonymous_session_id) is None:
        raise ValueError("La sesión anónima no existe.")

    current_time = now or datetime.now(timezone.utc)
    normalized_machine_id = machine_id.strip()
    _expire_active_sessions(db, current_time)

    owner_column = (
        SesionMaquina.id_usuario
        if user_id is not None
        else SesionMaquina.id_sesion_anonima
    )
    owner_id = user_id if user_id is not None else anonymous_session_id

    active_for_owner = db.scalar(
        select(SesionMaquina).where(
            owner_column == owner_id,
            SesionMaquina.estado == "ACTIVE",
        )
    )
    if active_for_owner is not None:
        if active_for_owner.machine_id == normalized_machine_id:
            return active_for_owner, False
        raise UserHasActiveMachineSessionError(
            "Ya tienes una sesión activa en otra máquina."
        )

    active_for_machine = db.scalar(
        select(SesionMaquina).where(
            SesionMaquina.machine_id == normalized_machine_id,
            SesionMaquina.estado == "ACTIVE",
        )
    )
    if active_for_machine is not None:
        raise MachineOccupiedError("La máquina ya está en uso.")

    session = SesionMaquina(
        machine_id=normalized_machine_id,
        id_usuario=user_id,
        id_sesion_anonima=anonymous_session_id,
        fecha_inicio=current_time,
        fecha_expiracion=current_time + SESSION_DURATION,
        estado="ACTIVE",
    )
    db.add(session)
    try:
        db.commit()
        db.refresh(session)
        return session, True
    except IntegrityError:
        db.rollback()
        active_for_owner = db.scalar(
            select(SesionMaquina).where(
                owner_column == owner_id,
                SesionMaquina.estado == "ACTIVE",
            )
        )
        if active_for_owner is not None:
            if active_for_owner.machine_id == normalized_machine_id:
                return active_for_owner, False
            raise UserHasActiveMachineSessionError(
                "Ya tienes una sesión activa en otra máquina."
            )

        active_for_machine = db.scalar(
            select(SesionMaquina).where(
                SesionMaquina.machine_id == normalized_machine_id,
                SesionMaquina.estado == "ACTIVE",
            )
        )
        if active_for_machine is not None:
            raise MachineOccupiedError("La máquina ya está en uso.")
        raise
    except SQLAlchemyError:
        db.rollback()
        raise


def finish_anonymous_machine_session(
    db: Session,
    *,
    session_id: UUID,
    anonymous_session_id: int,
    reason: str | None = None,
    now: datetime | None = None,
) -> tuple[SesionMaquina, dict[str, int]]:
    current_time = now or datetime.now(timezone.utc)
    _expire_active_sessions(db, current_time)
    session = db.scalar(
        select(SesionMaquina)
        .where(SesionMaquina.id_sesion_maquina == session_id)
        .with_for_update()
    )
    if session is None:
        raise MachineSessionNotFoundError("La sesión de máquina no existe.")
    if session.id_sesion_anonima != anonymous_session_id:
        raise PermissionError("No puedes finalizar una sesión que no te pertenece.")

    summary = summarize_anonymous_machine_session(
        db,
        machine_session_id=session.id_sesion_maquina,
    )
    if session.estado == "ACTIVE":
        if not machine_chamber_is_ready(session, now=current_time):
            raise MachineNotReadyError(
                "La máquina debe reportar la cámara vacía recientemente antes de finalizar."
            )
        session.estado = "FINISHED"
        session.fecha_fin = current_time
        session.motivo_cierre = reason
        try:
            db.commit()
            db.refresh(session)
        except SQLAlchemyError:
            db.rollback()
            raise

    return session, summary


def finish_machine_session(
    db: Session,
    *,
    session_id: UUID,
    actor_user_id: int,
    actor_is_admin: bool,
    reason: str | None = None,
    now: datetime | None = None,
) -> SesionMaquina:
    current_time = now or datetime.now(timezone.utc)
    _expire_active_sessions(db, current_time)
    session = db.scalar(
        select(SesionMaquina)
        .where(SesionMaquina.id_sesion_maquina == session_id)
        .with_for_update()
    )
    if session is None:
        raise MachineSessionNotFoundError("La sesión de máquina no existe.")
    if session.id_usuario != actor_user_id and not actor_is_admin:
        raise PermissionError("No puedes finalizar la sesión de otra persona.")

    session_updated = session.estado == "ACTIVE"
    if session_updated:
        if not actor_is_admin and not machine_chamber_is_ready(
            session,
            now=current_time,
        ):
            raise MachineNotReadyError(
                "La máquina debe reportar la cámara vacía recientemente antes de finalizar."
            )
        session.estado = "FINISHED"
        session.fecha_fin = current_time
        session.id_usuario_cierre = actor_user_id
        session.motivo_cierre = reason
    try:
        transaction_created = False
        if session.id_sesion_anonima is None:
            _, transaction_created = award_accepted_session_items(db, session=session)
        if session_updated or transaction_created:
            db.commit()
            db.refresh(session)
    except RecyclingValidationError:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise
    return session


def release_machine_session(
    db: Session,
    *,
    session_id: UUID,
    admin_user_id: int,
    reason: str,
    now: datetime | None = None,
) -> SesionMaquina:
    return finish_machine_session(
        db,
        session_id=session_id,
        actor_user_id=admin_user_id,
        actor_is_admin=True,
        reason=reason,
        now=now,
    )


def list_active_machine_sessions(
    db: Session,
    *,
    now: datetime | None = None,
) -> list[SesionMaquina]:
    current_time = now or datetime.now(timezone.utc)
    _expire_active_sessions(db, current_time)
    return list(
        db.scalars(
            select(SesionMaquina)
            .where(SesionMaquina.estado == "ACTIVE")
            .order_by(SesionMaquina.fecha_inicio.desc())
        )
    )
