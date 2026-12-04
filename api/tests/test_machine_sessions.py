from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.sesion_maquina import SesionMaquina
from app.models.usuario import Usuario
from app.security import create_access_token, hash_password
from app.services.machine_session_service import (
    MachineNotReadyError,
    finish_machine_session,
    get_active_session_for_user,
    report_machine_chamber_state,
)


test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
client = TestClient(app)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_account(role: str = "registrado") -> tuple[int, str]:
    with TestSessionLocal() as db:
        user = Usuario(
            nombre="Test User",
            correo=f"{uuid4().hex}@example.com",
            contrasena_hash=hash_password("password-123"),
            rol=role,
            puntos_acumulados=0,
            puntos_canjeados=0,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id_usuario, create_access_token(user.id_usuario)


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def setup_function() -> None:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db


def teardown_function() -> None:
    app.dependency_overrides.pop(get_db, None)


def test_machine_session_reserves_exclusively_and_owner_can_finish(monkeypatch) -> None:
    monkeypatch.setenv("CHAMBER_EMPTY_REQUIRES_CAMERA", "false")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)
    owner_id, owner_token = create_account()
    other_id, other_token = create_account()

    started = client.post(
        "/api/v1/machine-sessions",
        headers=auth(owner_token),
        json={"machine_id": "RVM-01"},
    )
    assert started.status_code == 201
    session_id = started.json()["id_sesion_maquina"]
    assert started.json()["estado"] == "ACTIVE"
    assert started.json()["estado_camara"] == "UNKNOWN"
    session_started_at = datetime.fromisoformat(
        started.json()["fecha_inicio"].replace("Z", "+00:00")
    )
    session_expires_at = datetime.fromisoformat(
        started.json()["fecha_expiracion"].replace("Z", "+00:00")
    )
    assert session_expires_at - session_started_at == timedelta(minutes=30)

    retry = client.post(
        "/api/v1/machine-sessions",
        headers=auth(owner_token),
        json={"machine_id": "RVM-01"},
    )
    assert retry.status_code == 200
    assert retry.json()["id_sesion_maquina"] == session_id

    occupied = client.post(
        "/api/v1/machine-sessions",
        headers=auth(other_token),
        json={"machine_id": "RVM-01"},
    )
    assert occupied.status_code == 409
    assert occupied.json()["detail"]["code"] == "MACHINE_OCCUPIED"

    other_machine = client.post(
        "/api/v1/machine-sessions",
        headers=auth(owner_token),
        json={"machine_id": "RVM-02"},
    )
    assert other_machine.status_code == 409
    assert other_machine.json()["detail"]["code"] == "USER_HAS_ACTIVE_MACHINE_SESSION"

    machine_status = client.get("/api/v1/machines/RVM-01/session-state")
    assert machine_status.status_code == 200
    assert machine_status.json()["estado_sesion"] == "ACTIVE"
    assert machine_status.json()["id_sesion_maquina"] == session_id
    assert machine_status.json()["estado_camara"] == "UNKNOWN"

    not_ready = client.post(
        f"/api/v1/machine-sessions/{session_id}/finish",
        headers=auth(owner_token),
        json={},
    )
    assert not_ready.status_code == 409
    assert not_ready.json()["detail"]["code"] == "MACHINE_NOT_READY"

    occupied = client.post(
        "/api/v1/machines/RVM-01/chamber-state",
        json={"estado_camara": "OCCUPIED"},
    )
    assert occupied.status_code == 200
    assert occupied.json()["estado_camara"] == "OCCUPIED"

    still_occupied = client.post(
        f"/api/v1/machine-sessions/{session_id}/finish",
        headers=auth(owner_token),
        json={},
    )
    assert still_occupied.status_code == 409
    assert still_occupied.json()["detail"]["code"] == "MACHINE_NOT_READY"

    empty = client.post(
        "/api/v1/machines/RVM-01/chamber-state",
        json={"estado_camara": "EMPTY"},
    )
    assert empty.status_code == 200
    assert empty.json()["estado_camara"] == "EMPTY"
    assert empty.json()["fecha_estado_camara"]

    finished = client.post(
        f"/api/v1/machine-sessions/{session_id}/finish",
        headers=auth(owner_token),
        json={},
    )
    assert finished.status_code == 200
    assert finished.json()["estado"] == "FINISHED"
    assert finished.json()["id_usuario_cierre"] == owner_id

    idle_status = client.get("/api/v1/machines/RVM-01/session-state")
    assert idle_status.status_code == 200
    assert idle_status.json()["estado_sesion"] == "IDLE"
    assert idle_status.json()["id_sesion_maquina"] is None

    available = client.post(
        "/api/v1/machine-sessions",
        headers=auth(other_token),
        json={"machine_id": "RVM-01"},
    )
    assert available.status_code == 201


def test_machine_session_expires_after_thirty_minutes(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    user_id, _ = create_account()
    now = datetime.now(timezone.utc)
    expired_session = SesionMaquina(
        machine_id="RVM-01",
        id_usuario=user_id,
        fecha_inicio=now - timedelta(minutes=31),
        fecha_expiracion=now - timedelta(minutes=1),
        estado="ACTIVE",
    )
    with TestSessionLocal() as db:
        db.add(expired_session)
        db.commit()
        session_id = expired_session.id_sesion_maquina

    with TestSessionLocal() as db:
        assert get_active_session_for_user(db, user_id=user_id, now=now) is None
        expired_session = db.get(SesionMaquina, session_id)
        assert expired_session is not None
        assert expired_session.estado == "EXPIRED"

    with TestSessionLocal() as db:
        active = db.scalar(
            select(SesionMaquina).where(SesionMaquina.estado == "ACTIVE")
        )
        assert active is None


def test_empty_chamber_report_expires_for_session_finish(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    user_id, _ = create_account()
    now = datetime.now(timezone.utc)
    session = SesionMaquina(
        machine_id="RVM-01",
        id_usuario=user_id,
        fecha_inicio=now,
        fecha_expiracion=now + timedelta(minutes=30),
        estado="ACTIVE",
    )
    with TestSessionLocal() as db:
        db.add(session)
        db.commit()
        session_id = session.id_sesion_maquina

    with TestSessionLocal() as db:
        report_machine_chamber_state(
            db,
            machine_id="RVM-01",
            chamber_state="EMPTY",
            now=now,
        )

    with TestSessionLocal() as db:
        with pytest.raises(MachineNotReadyError):
            finish_machine_session(
                db,
                session_id=session_id,
                actor_user_id=user_id,
                actor_is_admin=False,
                now=now + timedelta(seconds=16),
            )


def test_admin_can_release_an_abandoned_machine_session(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    _, owner_token = create_account()
    admin_id, admin_token = create_account(role="admin")
    started = client.post(
        "/api/v1/machine-sessions",
        headers=auth(owner_token),
        json={"machine_id": "RVM-01"},
    )

    released = client.post(
        f"/api/v1/admin/machine-sessions/{started.json()['id_sesion_maquina']}/release",
        headers=auth(admin_token),
        json={"motivo": "Liberación de sesión abandonada"},
    )

    assert released.status_code == 200
    assert released.json()["estado"] == "FINISHED"
    assert released.json()["id_usuario_cierre"] == admin_id


def test_admin_release_requires_a_non_blank_reason(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    _, owner_token = create_account()
    _, admin_token = create_account(role="admin")
    started = client.post(
        "/api/v1/machine-sessions",
        headers=auth(owner_token),
        json={"machine_id": "RVM-01"},
    )

    released = client.post(
        f"/api/v1/admin/machine-sessions/{started.json()['id_sesion_maquina']}/release",
        headers=auth(admin_token),
        json={"motivo": "        "},
    )

    assert released.status_code == 422
