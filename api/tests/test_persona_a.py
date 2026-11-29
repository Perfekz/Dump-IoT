from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.categoria_material import CategoriaMaterial
from app.models.historial_reciclaje import HistorialReciclaje
from app.models.detalle_transaccion import DetalleTransaccion
from app.models.sesion_anonima import SesionAnonima
from app.models.usuario import Usuario
from app.services.recycling_service import (
    RecyclingValidationError,
    create_recycling_transaction,
)


engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def test_categories_endpoint_lists_configured_categories():
    with TestingSessionLocal() as db:
        db.add(
            CategoriaMaterial(
                nombre_categoria="PET",
                peso_minimo=Decimal("0.010"),
                peso_maximo=Decimal("2.000"),
                puntos_otorgados=5,
            )
        )
        db.commit()

    response = client.get("/api/v1/categories")

    assert response.status_code == 200
    assert response.json()[0]["nombre_categoria"] == "PET"
    assert response.json()[0]["puntos_otorgados"] == 5


def test_anonymous_session_endpoint_creates_session():
    response = client.post("/api/v1/anonymous-sessions")

    assert response.status_code == 201
    assert response.json()["id_sesion_anonima"] > 0


def test_recycling_service_calculates_points_from_category():
    with TestingSessionLocal() as db:
        category = CategoriaMaterial(
            nombre_categoria="PET",
            peso_minimo=Decimal("0.010"),
            peso_maximo=Decimal("2.000"),
            puntos_otorgados=5,
        )
        session = SesionAnonima()
        db.add_all([category, session])
        db.flush()

        transaction = create_recycling_transaction(
            db,
            id_usuario=None,
            id_sesion_anonima=session.id_sesion_anonima,
            detalles=[
                {
                    "id_categoria": category.id_categoria,
                    "cantidad_categoria": 3,
                    "peso_promedio_categoria": Decimal("0.500"),
                }
            ],
        )

        assert transaction.puntos_totales == 15
        assert transaction.detalles[0].puntos_generados == 15


def test_recycling_endpoint_returns_item_breakdown_and_updates_user_total(monkeypatch):
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)

    with TestingSessionLocal() as db:
        user = Usuario(
            nombre="Test",
            correo="test@example.com",
            contrasena_hash="test-hash",
            puntos_acumulados=20,
        )
        pet = CategoriaMaterial(
            nombre_categoria="PET",
            peso_minimo=Decimal("0.010"),
            peso_maximo=Decimal("2.000"),
            puntos_otorgados=5,
        )
        glass = CategoriaMaterial(
            nombre_categoria="VIDRIO",
            peso_minimo=Decimal("0.100"),
            peso_maximo=Decimal("2.000"),
            puntos_otorgados=8,
        )
        db.add_all([user, pet, glass])
        db.commit()
        user_id = user.id_usuario
        pet_id = pet.id_categoria
        glass_id = glass.id_categoria

    response = client.post(
        "/api/v1/recycling/transactions",
        json={
            "id_usuario": user_id,
            "detalles": [
                {
                    "id_categoria": pet_id,
                    "cantidad_categoria": 2,
                    "peso_promedio_categoria": "0.500",
                },
                {
                    "id_categoria": glass_id,
                    "cantidad_categoria": 1,
                    "peso_promedio_categoria": "1.000",
                },
            ],
        },
    )

    assert response.status_code == 201
    result = response.json()
    assert result["puntos_totales"] == 18
    assert result["puntos_acumulados"] == 38
    assert [
        (detail["nombre_categoria"], detail["puntos_por_item"], detail["puntos_generados"])
        for detail in result["detalles"]
    ] == [("PET", 5, 10), ("VIDRIO", 8, 8)]
    with TestingSessionLocal() as db:
        assert db.get(Usuario, user_id).puntos_acumulados == 38


def test_recycling_endpoint_requires_machine_authentication(monkeypatch):
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNAUTHENTICATED_MACHINES", raising=False)

    response = client.post(
        "/api/v1/recycling/transactions",
        json={
            "id_sesion_anonima": 1,
            "detalles": [
                {
                    "id_categoria": 1,
                    "cantidad_categoria": 1,
                    "peso_promedio_categoria": "0.500",
                }
            ],
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "MACHINE_AUTH_NOT_CONFIGURED"


def test_recycling_rejects_weight_outside_category_range_atomically():
    with TestingSessionLocal() as db:
        category = CategoriaMaterial(
            nombre_categoria="VIDRIO",
            peso_minimo=Decimal("0.100"),
            peso_maximo=Decimal("1.000"),
            puntos_otorgados=10,
        )
        session = SesionAnonima()
        db.add_all([category, session])
        db.flush()

        with pytest.raises(RecyclingValidationError):
            create_recycling_transaction(
                db,
                id_usuario=None,
                id_sesion_anonima=session.id_sesion_anonima,
                detalles=[
                    {
                        "id_categoria": category.id_categoria,
                        "cantidad_categoria": 1,
                        "peso_promedio_categoria": Decimal("2.000"),
                    }
                ],
            )

        assert db.scalar(select(func.count()).select_from(HistorialReciclaje)) == 0
        assert db.scalar(select(func.count()).select_from(DetalleTransaccion)) == 0
