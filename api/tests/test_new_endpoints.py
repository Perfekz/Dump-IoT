from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.categoria_material import CategoriaMaterial
from app.models.detalle_transaccion import DetalleTransaccion
from app.models.evento_clasificacion import EventoClasificacion
from app.models.historial_reciclaje import HistorialReciclaje
from app.models.premio import Premio
from app.models.usuario import Usuario
from app.security import create_access_token, hash_password


test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_database_and_auth(monkeypatch):
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")


def create_account(*, role: str = "registrado", points: int = 0, spent: int = 0):
    with TestSessionLocal() as db:
        user = Usuario(
            nombre="Test User",
            correo=f"{uuid4().hex}@example.com",
            contrasena_hash=hash_password("password-123"),
            rol=role,
            puntos_acumulados=points,
            puntos_canjeados=spent,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id_usuario, user.correo, create_access_token(user.id_usuario)


def test_customer_registration_login_and_profile():
    response = client.post(
        "/api/v1/auth/register",
        json={
            "nombre": "Ana",
            "correo": "Ana@example.com",
            "contrasena": "secure-password",
        },
    )

    assert response.status_code == 201
    assert response.json()["rol"] == "registrado"
    assert "contrasena_hash" not in response.json()

    login = client.post(
        "/api/v1/auth/token",
        data={"username": "ana@example.com", "password": "secure-password"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    profile = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile.status_code == 200
    assert profile.json()["puntos_disponibles"] == 0


def test_only_admin_can_assign_category_points():
    customer_id, _, customer_token = create_account()
    del customer_id

    forbidden = client.post(
        "/api/v1/categories",
        headers={"Authorization": f"Bearer {customer_token}"},
        json={
            "nombre_categoria": "PET",
            "peso_minimo": "0.010",
            "peso_maximo": "2.000",
            "puntos_otorgados": 5,
        },
    )
    assert forbidden.status_code == 403

    _, _, admin_token = create_account(role="admin")
    created = client.post(
        "/api/v1/categories",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "nombre_categoria": "PET",
            "peso_minimo": "0.010",
            "peso_maximo": "2.000",
            "puntos_otorgados": 5,
        },
    )
    assert created.status_code == 201
    updated = client.patch(
        f"/api/v1/categories/{created.json()['id_categoria']}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"puntos_otorgados": 12},
    )
    assert updated.status_code == 200
    assert updated.json()["puntos_otorgados"] == 12


def test_customer_can_redeem_prize_and_get_own_reward_history():
    user_id, _, token = create_account(points=100, spent=20)
    with TestSessionLocal() as db:
        prize = Premio(
            nombre_premio="Botella reutilizable",
            descripcion="Premio de prueba",
            puntos_requeridos=40,
            activo=True,
        )
        db.add(prize)
        db.commit()
        prize_id = prize.id_premio

    response = client.post(
        f"/api/v1/me/redemptions/{prize_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 201
    assert response.json()["puntos_canjeados"] == 40
    history = client.get(
        "/api/v1/me/reward-history",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert history.status_code == 200
    assert len(history.json()) == 1
    with TestSessionLocal() as db:
        user = db.get(Usuario, user_id)
        assert user.puntos_canjeados == 60
        assert user.puntos_acumulados - user.puntos_canjeados == 40


def test_redeem_rejects_insufficient_points_without_partial_deduction():
    user_id, _, token = create_account(points=10)
    with TestSessionLocal() as db:
        prize = Premio(
            nombre_premio="Premio caro",
            descripcion="Premio de prueba",
            puntos_requeridos=11,
            activo=True,
        )
        db.add(prize)
        db.commit()
        prize_id = prize.id_premio

    response = client.post(
        f"/api/v1/me/redemptions/{prize_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "INSUFFICIENT_POINTS"
    with TestSessionLocal() as db:
        assert db.get(Usuario, user_id).puntos_canjeados == 0


def test_customer_recycling_history_is_scoped_to_authenticated_user():
    user_id, _, token = create_account()
    other_user_id, _, _ = create_account()
    with TestSessionLocal() as db:
        category = CategoriaMaterial(
            nombre_categoria="PET",
            peso_minimo=Decimal("0.010"),
            peso_maximo=Decimal("2.000"),
            puntos_otorgados=5,
        )
        db.add(category)
        db.flush()
        for owner_id in (user_id, other_user_id):
            transaction = HistorialReciclaje(
                id_usuario=owner_id,
                puntos_totales=5,
            )
            transaction.detalles.append(
                DetalleTransaccion(
                    id_categoria=category.id_categoria,
                    cantidad_categoria=1,
                    peso_promedio_categoria=Decimal("0.500"),
                    puntos_generados=5,
                )
            )
            db.add(transaction)
        db.commit()

    response = client.get(
        "/api/v1/me/recycling-history",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id_usuario"] == user_id


def test_machine_history_is_admin_only():
    _, _, customer_token = create_account()
    event_id = uuid4()
    with TestSessionLocal() as db:
        db.add(
            EventoClasificacion(
                event_id=event_id,
                machine_id="RVM-01",
                weight_g=Decimal("12.500"),
                metal_detected=False,
                captured_at=datetime.now(timezone.utc),
                request_sha256="a" * 64,
                model_version="fake-model",
                prediction={
                    "model_version": "fake-model",
                    "image_width": 20,
                    "image_height": 10,
                    "class_id": 0,
                    "class_name": "BOTELLA_PLASTICA",
                    "confidence": 0.91,
                },
            )
        )
        db.commit()

    forbidden = client.get(
        "/api/v1/admin/machine-history",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert forbidden.status_code == 403

    _, _, admin_token = create_account(role="admin")
    allowed = client.get(
        "/api/v1/admin/machine-history?machine_id=RVM-01",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert allowed.status_code == 200
    assert allowed.json()[0]["event_id"] == str(event_id)
    assert allowed.json()[0]["decision"] is None
