import json
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.evento_clasificacion import EventoClasificacion
from app.routers.classifications import get_vision_provider
from app.schemas.classification import Detection, VisionPrediction
from app.services.classification_input import MAX_IMAGE_BYTES


client = TestClient(app)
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


@pytest.fixture(autouse=True)
def isolate_database(monkeypatch):
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)


def create_png() -> bytes:
    image = Image.new("RGB", (20, 10), color="white")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def create_metadata() -> dict[str, object]:
    return {
        "event_id": str(uuid4()),
        "machine_id": "RVM-01",
        "weight_g": 12.5,
        "metal_detected": False,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "anonymous_session_id": None,
    }


class FakeVisionProvider:
    def predict(self, image_bytes: bytes) -> VisionPrediction:
        assert image_bytes
        return VisionPrediction(
            model_version="fake-test-model",
            image_width=20,
            image_height=10,
            detections=[
                Detection(
                    class_id=0,
                    class_name="BOTELLA_PLASTICA",
                    confidence=0.93,
                    bbox_xyxy=(1.0, 2.0, 18.0, 9.0),
                )
            ],
        )


def set_open_development_auth(monkeypatch) -> None:
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)


def test_classification_returns_503_when_vision_is_unavailable(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(create_metadata())},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "VISION_UNAVAILABLE"
    assert response.json()["detail"]["message"].startswith(
        "El proveedor de visión no está configurado."
    )
    with TestSessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(EventoClasificacion)) == 0


def test_classification_returns_prediction_from_injected_provider(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)
    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        FakeVisionProvider,
    )

    metadata = create_metadata()
    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(metadata)},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["event_id"] == metadata["event_id"]
    assert result["machine_id"] == "RVM-01"
    assert result["prediction"]["model_version"] == "fake-test-model"
    assert result["prediction"]["detections"][0]["class_name"] == "BOTELLA_PLASTICA"
    assert "accepted" not in result
    assert "points" not in result
    with TestSessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(EventoClasificacion)) == 1


def test_classification_replays_same_event_without_repeating_inference(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    class CountingProvider(FakeVisionProvider):
        calls = 0

        def predict(self, image_bytes: bytes) -> VisionPrediction:
            self.calls += 1
            return super().predict(image_bytes)

    provider = CountingProvider()
    monkeypatch.setitem(app.dependency_overrides, get_vision_provider, lambda: provider)
    metadata = create_metadata()
    request = {
        "data": {"metadata": json.dumps(metadata)},
        "files": {"image": ("capture.png", create_png(), "image/png")},
    }

    first = client.post("/api/v1/classifications", **request)
    second = client.post("/api/v1/classifications", **request)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert provider.calls == 1


def test_classification_rejects_reuse_of_event_id_with_different_metadata(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)
    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        FakeVisionProvider,
    )
    metadata = create_metadata()
    image = create_png()

    first = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(metadata)},
        files={"image": ("capture.png", image, "image/png")},
    )
    metadata["weight_g"] = 13.0
    second = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(metadata)},
        files={"image": ("capture.png", image, "image/png")},
    )

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "EVENT_ID_CONFLICT"


def test_classification_rejects_metadata_without_timezone(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)
    metadata = create_metadata()
    metadata["captured_at"] = "2026-11-28T17:00:00"

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(metadata)},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_METADATA"
    assert response.json()["detail"]["message"] == "Los metadatos enviados no son válidos."
    assert response.json()["detail"]["errors"] == [
        {
            "field": "captured_at",
            "message": "La fecha de captura debe incluir una zona horaria.",
        }
    ]


def test_classification_localizes_malformed_metadata_json(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": "{invalid json"},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_METADATA"
    assert detail["errors"][0]["message"] == "El contenido debe ser JSON válido."


def test_classification_requires_machine_key_when_configured(monkeypatch) -> None:
    monkeypatch.setenv("MACHINE_API_KEY", "test-machine-key")
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(create_metadata())},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_MACHINE_KEY"
    assert response.json()["detail"]["message"] == (
        "La clave de máquina falta o no es válida."
    )


def test_classification_accepts_configured_machine_key(monkeypatch) -> None:
    monkeypatch.setenv("MACHINE_API_KEY", "test-machine-key")

    response = client.post(
        "/api/v1/classifications",
        headers={"X-Machine-Key": "test-machine-key"},
        data={"metadata": json.dumps(create_metadata())},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "VISION_UNAVAILABLE"


def test_classification_requires_explicit_development_open_mode(monkeypatch) -> None:
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNAUTHENTICATED_MACHINES", raising=False)

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(create_metadata())},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "MACHINE_AUTH_NOT_CONFIGURED"
    assert response.json()["detail"]["message"] == (
        "No se configuró la autenticación para las máquinas."
    )


def test_classification_localizes_missing_multipart_fields(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    response = client.post("/api/v1/classifications")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_REQUEST"
    assert detail["message"] == "La solicitud no cumple el formato requerido."
    assert detail["errors"] == [
        {"field": "metadata", "message": "Este campo es obligatorio."},
        {"field": "image", "message": "Este campo es obligatorio."},
    ]


def test_classification_openapi_descriptions_are_in_spanish() -> None:
    operation = client.get("/openapi.json").json()["paths"][
        "/api/v1/classifications"
    ]["post"]

    assert operation["summary"] == "Clasificar una imagen enviada por una máquina"
    assert "No determina aceptación ni asigna puntos." in operation["description"]
    assert operation["responses"]["401"]["description"] == (
        "La clave de máquina falta o no es válida."
    )


def test_classification_rejects_image_over_size_limit(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(create_metadata())},
        files={
            "image": (
                "capture.png",
                b"x" * (MAX_IMAGE_BYTES + 1),
                "image/png",
            )
        },
    )

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "IMAGE_TOO_LARGE"


def test_classification_rejects_content_type_that_does_not_match_image(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(create_metadata())},
        files={"image": ("capture.jpg", create_png(), "image/jpeg")},
    )

    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "IMAGE_TYPE_MISMATCH"
