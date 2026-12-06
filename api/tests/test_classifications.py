import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.categoria_material import CategoriaMaterial
from app.models.evento_clasificacion import EventoClasificacion
from app.models.historial_reciclaje import HistorialReciclaje
from app.models.usuario import Usuario
from app.routers.classifications import get_vision_provider
from app.schemas.classification import VisionPrediction
from app.services.classification_input import MAX_IMAGE_BYTES
from app.services.pending_classification_service import pending_classification_store
from app.security import create_access_token, hash_password
from app.vision.provider import VisionInferenceError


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
    pending_classification_store.clear()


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
            class_id=0,
            class_name="BOTELLA_PLASTICA",
            confidence=0.93,
        )


def set_open_development_auth(monkeypatch) -> None:
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)


def create_authenticated_user() -> tuple[int, str]:
    with TestSessionLocal() as db:
        user = Usuario(
            nombre="Test User",
            correo=f"{uuid4().hex}@example.com",
            contrasena_hash=hash_password("password-123"),
            rol="registrado",
            puntos_acumulados=0,
            puntos_canjeados=0,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id_usuario, create_access_token(user.id_usuario)


def user_auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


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
    assert result["prediction"]["class_name"] == "BOTELLA_PLASTICA"
    assert result["prediction"]["class_id"] == 0
    assert result["prediction"]["confidence"] == 0.93
    assert result["decision"] == {
        "status": "ACCEPTED",
        "reason_code": "ACCEPTED",
        "destination": "BOTELLA_PLASTICA",
        "material": "BOTELLA_PLASTICA",
    }
    assert "points" not in result
    with TestSessionLocal() as db:
        event = db.get(EventoClasificacion, UUID(str(metadata["event_id"])))
        assert event is not None
        assert event.decision == result["decision"]
        assert db.scalar(select(func.count()).select_from(EventoClasificacion)) == 1


def test_classification_returns_error_when_vision_inference_fails(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    class FailedVisionProvider:
        def predict(self, image_bytes: bytes) -> VisionPrediction:
            raise VisionInferenceError("Falló la inferencia.")

    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        FailedVisionProvider,
    )
    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(create_metadata())},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "VISION_INFERENCE_FAILED"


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
    monkeypatch.setattr(
        "app.services.classification_event_service.decide_acceptance",
        lambda *args, **kwargs: pytest.fail("No debe recalcular una decisión persistida."),
    )
    second = client.post("/api/v1/classifications", **request)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert provider.calls == 1


def test_classification_completes_legacy_event_without_persisted_decision(
    monkeypatch,
) -> None:
    set_open_development_auth(monkeypatch)
    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        FakeVisionProvider,
    )
    metadata = create_metadata()
    request = {
        "data": {"metadata": json.dumps(metadata)},
        "files": {"image": ("capture.png", create_png(), "image/png")},
    }

    first = client.post("/api/v1/classifications", **request)
    with TestSessionLocal() as db:
        event = db.get(EventoClasificacion, UUID(str(metadata["event_id"])))
        assert event is not None
        event.decision = None
        db.commit()

    replay = client.post("/api/v1/classifications", **request)

    assert first.status_code == replay.status_code == 200
    assert replay.json()["decision"] == first.json()["decision"]
    with TestSessionLocal() as db:
        event = db.get(EventoClasificacion, UUID(str(metadata["event_id"])))
        assert event is not None
        assert event.decision == replay.json()["decision"]


def test_classification_rejects_lata_when_inductive_sensor_is_off(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)

    class CanVisionProvider:
        def predict(self, image_bytes: bytes) -> VisionPrediction:
            return VisionPrediction(
                model_version="fake-test-model",
                image_width=20,
                image_height=10,
                class_id=2,
                class_name="LATA",
                confidence=0.93,
            )

    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        CanVisionProvider,
    )
    metadata = create_metadata()
    metadata["weight_g"] = 15
    metadata["metal_detected"] = False

    response = client.post(
        "/api/v1/classifications",
        data={"metadata": json.dumps(metadata)},
        files={"image": ("capture.png", create_png(), "image/png")},
    )

    assert response.status_code == 200
    assert response.json()["decision"] == {
        "status": "REJECTED",
        "reason_code": "INDUCTIVE_MISMATCH",
        "destination": "REJECT_BIN",
        "material": "LATA",
    }
    assert "points" not in response.json()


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
    assert "No crea transacciones ni asigna puntos." in operation["description"]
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


def test_pending_review_sends_confirmed_result_to_machine(monkeypatch) -> None:
    monkeypatch.setenv("CHAMBER_EMPTY_REQUIRES_CAMERA", "false")
    set_open_development_auth(monkeypatch)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")

    class LowConfidenceProvider:
        calls = 0

        def predict(self, image_bytes: bytes) -> VisionPrediction:
            self.calls += 1
            return VisionPrediction(
                model_version="fake-test-model",
                image_width=20,
                image_height=10,
                class_id=0,
                class_name="BOTELLA_PLASTICA",
                confidence=0.4,
            )

    provider = LowConfidenceProvider()
    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        lambda: provider,
    )
    user_id, token = create_authenticated_user()
    session_response = client.post(
        "/api/v1/machine-sessions",
        headers=user_auth(token),
        json={"machine_id": "RVM-01"},
    )
    assert session_response.status_code == 201
    machine_session_id = session_response.json()["id_sesion_maquina"]
    with TestSessionLocal() as db:
        db.add(
            CategoriaMaterial(
                nombre_categoria="Lata",
                puntos_otorgados=15,
            )
        )
        db.commit()

    metadata = create_metadata()
    metadata["metal_detected"] = True
    image = create_png()
    submitted = client.post(
        "/api/v1/classifications/pending",
        data={
            "machine_session_id": machine_session_id,
            "metadata": json.dumps(metadata),
        },
        files={"image": ("capture.png", image, "image/png")},
    )
    assert submitted.status_code == 202
    pending_id = submitted.json()["pending_id"]
    assert submitted.json()["prediction"]["class_name"] == "BOTELLA_PLASTICA"
    pending_item = pending_classification_store.get_for_machine(
        pending_id=UUID(pending_id),
        machine_id="RVM-01",
    )
    assert pending_item.expires_at - pending_item.created_at == timedelta(minutes=10)
    chamber_report = client.post(
        "/api/v1/machines/RVM-01/chamber-state",
        json={"estado_camara": "EMPTY"},
    )
    assert chamber_report.status_code == 200
    premature_finish = client.post(
        f"/api/v1/machine-sessions/{machine_session_id}/finish",
        headers=user_auth(token),
        json={},
    )
    assert premature_finish.status_code == 409
    assert premature_finish.json()["detail"]["code"] == (
        "PENDING_OBJECT_REVIEW_REQUIRED"
    )

    _, other_token = create_authenticated_user()
    other_session = client.post(
        "/api/v1/machine-sessions",
        headers=user_auth(other_token),
        json={"machine_id": "RVM-02"},
    )
    assert other_session.status_code == 201
    forbidden_image = client.get(
        f"/api/v1/machine-sessions/current/pending-object/{pending_id}/image",
        headers=user_auth(other_token),
    )
    assert forbidden_image.status_code == 403
    forbidden_review = client.post(
        f"/api/v1/machine-sessions/current/pending-object/{pending_id}/review",
        headers=user_auth(other_token),
        json={"material_confirmado": "LATA"},
    )
    assert forbidden_review.status_code == 403

    before_review = client.get(
        f"/api/v1/classifications/pending/{pending_id}",
        params={"machine_id": "RVM-01"},
    )
    assert before_review.status_code == 200
    assert before_review.json()["status"] == "PENDING"
    assert before_review.json()["result"] is None

    pending_for_user = client.get(
        "/api/v1/machine-sessions/current/pending-object",
        headers=user_auth(token),
    )
    assert pending_for_user.status_code == 200
    assert pending_for_user.json()["pending_id"] == pending_id
    downloaded_image = client.get(
        f"/api/v1/machine-sessions/current/pending-object/{pending_id}/image",
        headers=user_auth(token),
    )
    assert downloaded_image.status_code == 200
    assert downloaded_image.content == image

    reviewed = client.post(
        f"/api/v1/machine-sessions/current/pending-object/{pending_id}/review",
        headers=user_auth(token),
        json={"material_confirmado": "LATA"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["decision_original"]["reason_code"] == (
        "CONFIDENCE_BELOW_MINIMUM"
    )
    assert reviewed.json()["material_confirmado"] == "LATA"
    assert reviewed.json()["decision_efectiva"]["status"] == "ACCEPTED"

    machine_result = client.get(
        f"/api/v1/classifications/pending/{pending_id}",
        params={"machine_id": "RVM-01"},
    )
    assert machine_result.status_code == 200
    assert machine_result.json()["status"] == "COMPLETED"
    assert machine_result.json()["result"]["prediction"]["class_name"] == (
        "BOTELLA_PLASTICA"
    )
    assert machine_result.json()["result"]["decision"]["material"] == "LATA"

    retry = client.post(
        "/api/v1/classifications/pending",
        data={
            "machine_session_id": machine_session_id,
            "metadata": json.dumps(metadata),
        },
        files={"image": ("capture.png", image, "image/png")},
    )
    assert retry.status_code == 200
    assert retry.json()["pending_id"] == pending_id
    assert provider.calls == 1

    with TestSessionLocal() as db:
        event = db.get(EventoClasificacion, UUID(str(metadata["event_id"])))
        assert event is not None
        assert event.id_sesion_maquina == UUID(machine_session_id)
        assert event.material_confirmado == "LATA"
        assert event.decision_efectiva["status"] == "ACCEPTED"

    image_after_review = client.get(
        f"/api/v1/machine-sessions/current/pending-object/{pending_id}/image",
        headers=user_auth(token),
    )
    assert image_after_review.status_code == 410

    rejected_metadata = create_metadata()
    rejected_metadata["metal_detected"] = False
    rejected_submission = client.post(
        "/api/v1/classifications/pending",
        data={
            "machine_session_id": machine_session_id,
            "metadata": json.dumps(rejected_metadata),
        },
        files={"image": ("capture.png", image, "image/png")},
    )
    assert rejected_submission.status_code == 202
    rejected_review = client.post(
        "/api/v1/machine-sessions/current/pending-object/"
        f"{rejected_submission.json()['pending_id']}/review",
        headers=user_auth(token),
        json={"material_confirmado": "LATA"},
    )
    assert rejected_review.status_code == 200
    assert rejected_review.json()["decision_efectiva"]["status"] == "REJECTED"

    chamber_report = client.post(
        "/api/v1/machines/RVM-01/chamber-state",
        json={"estado_camara": "EMPTY"},
    )
    assert chamber_report.status_code == 200

    finished = client.post(
        f"/api/v1/machine-sessions/{machine_session_id}/finish",
        headers=user_auth(token),
        json={},
    )
    assert finished.status_code == 200
    assert finished.json()["estado"] == "FINISHED"
    with TestSessionLocal() as db:
        accepted_event = db.get(EventoClasificacion, UUID(str(metadata["event_id"])))
        rejected_event = db.get(
            EventoClasificacion,
            UUID(str(rejected_metadata["event_id"])),
        )
        transaction = db.scalar(
            select(HistorialReciclaje).where(
                HistorialReciclaje.id_usuario == user_id
            )
        )
        assert accepted_event is not None
        assert rejected_event is not None
        assert transaction is not None
        assert accepted_event.id_transaccion == transaction.id_transaccion
        assert rejected_event.id_transaccion is None
        assert transaction.puntos_totales == 15
        assert transaction.detalles[0].cantidad_categoria == 1
        assert transaction.detalles[0].puntos_generados == 15
        assert db.get(Usuario, user_id).puntos_acumulados == 15

    finish_retry = client.post(
        f"/api/v1/machine-sessions/{machine_session_id}/finish",
        headers=user_auth(token),
        json={},
    )
    assert finish_retry.status_code == 200
    with TestSessionLocal() as db:
        assert db.get(Usuario, user_id).puntos_acumulados == 15
        assert len(
            db.scalars(
                select(HistorialReciclaje).where(
                    HistorialReciclaje.id_usuario == user_id
                )
            ).all()
        ) == 1


def test_pending_review_requires_active_session_for_matching_machine(monkeypatch) -> None:
    set_open_development_auth(monkeypatch)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    _, token = create_authenticated_user()
    metadata = create_metadata()
    response = client.post(
        "/api/v1/classifications/pending",
        data={
            "machine_session_id": str(uuid4()),
            "metadata": json.dumps(metadata),
        },
        files={"image": ("capture.png", create_png(), "image/png")},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "INVALID_MACHINE_SESSION"


def test_anonymous_pending_review_finishes_without_account_history(monkeypatch) -> None:
    monkeypatch.setenv("CHAMBER_EMPTY_REQUIRES_CAMERA", "false")
    set_open_development_auth(monkeypatch)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        FakeVisionProvider,
    )

    anonymous_response = client.post("/api/v1/anonymous-sessions")
    assert anonymous_response.status_code == 201
    anonymous_session = anonymous_response.json()
    anonymous_id = anonymous_session["id_sesion_anonima"]
    guest_headers = {
        "X-Anonymous-Session-Token": anonymous_session["access_token"],
    }
    session_response = client.post(
        f"/api/v1/anonymous-sessions/{anonymous_id}/machine-sessions",
        headers=guest_headers,
        json={"machine_id": "RVM-GUEST"},
    )
    assert session_response.status_code == 201
    machine_session_id = session_response.json()["id_sesion_maquina"]

    with TestSessionLocal() as db:
        db.add(
            CategoriaMaterial(
                nombre_categoria="Botella plástica",
                puntos_otorgados=7,
            )
        )
        db.commit()

    metadata = create_metadata()
    metadata["machine_id"] = "RVM-GUEST"
    submitted = client.post(
        "/api/v1/classifications/pending",
        data={
            "machine_session_id": machine_session_id,
            "metadata": json.dumps(metadata),
        },
        files={"image": ("capture.png", create_png(), "image/png")},
    )
    assert submitted.status_code == 202, submitted.text
    pending_id = submitted.json()["pending_id"]
    pending_path = (
        f"/api/v1/anonymous-sessions/{anonymous_id}"
        f"/machine-sessions/current/pending-object"
    )

    guest_pending = client.get(pending_path, headers=guest_headers)
    assert guest_pending.status_code == 200
    assert guest_pending.json()["pending_id"] == pending_id
    image = client.get(
        f"{pending_path}/{pending_id}/image",
        headers=guest_headers,
    )
    assert image.status_code == 200
    assert image.content == create_png()

    reviewed = client.post(
        f"{pending_path}/{pending_id}/review",
        headers=guest_headers,
        json={"material_confirmado": "BOTELLA_PLASTICA"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["decision_efectiva"]["status"] == "ACCEPTED"

    client.post(
        "/api/v1/machines/RVM-GUEST/chamber-state",
        json={"estado_camara": "EMPTY"},
    )
    finished = client.post(
        f"/api/v1/anonymous-sessions/{anonymous_id}"
        f"/machine-sessions/{machine_session_id}/finish",
        headers=guest_headers,
        json={},
    )
    assert finished.status_code == 200
    assert finished.json()["resumen"] == {
        "botellas_plasticas": 1,
        "latas": 0,
        "objetos_invalidos": 0,
        "puntos_obtenidos": 7,
    }

    with TestSessionLocal() as db:
        event = db.get(EventoClasificacion, UUID(str(metadata["event_id"])))
        assert event is not None
        assert event.anonymous_session_id == anonymous_id
        assert event.id_usuario_revision is None
        assert db.scalar(select(func.count()).select_from(HistorialReciclaje)) == 0

    unauthorized = client.get(pending_path)
    assert unauthorized.status_code == 401
