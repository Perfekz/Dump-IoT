from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.usuario import Usuario
from app.security import create_access_token, hash_password
from app.vision.cabin import (
    CabinDetectionUnavailableError,
    CabinDetector,
    CabinDetectorSettings,
    CabinImageError,
    UnavailableCabinDetector,
    build_cabin_detector_from_env,
)
from app.vision.cabin.detector import DEFAULT_REFERENCE_DIR


REFERENCES = sorted(
    path
    for path in DEFAULT_REFERENCE_DIR.iterdir()
    if path.suffix.lower() in {".jpg", ".jpeg", ".png"}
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


@pytest.fixture(scope="module")
def detector() -> CabinDetector:
    return CabinDetector()


def empty_cabin_jpeg() -> bytes:
    return REFERENCES[0].read_bytes()


def occupied_cabin_jpeg() -> bytes:
    """Referencia vacía con un objeto simulado que cubre ~20 % de la imagen."""
    image = cv2.imread(str(REFERENCES[0]))
    height, width = image.shape[:2]
    cv2.rectangle(
        image,
        (width // 3, height // 4),
        (width // 3 + width // 4, height // 4 + int(height * 0.8)),
        (255, 255, 255),
        thickness=-1,
    )
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


# --- Detector -----------------------------------------------------------------


def test_references_are_bundled_with_the_api() -> None:
    assert len(REFERENCES) >= 2


def test_empty_reference_is_detected_as_empty(detector: CabinDetector) -> None:
    result = detector.detect(empty_cabin_jpeg())
    assert result.occupied is False
    assert result.chamber_state == "EMPTY"
    assert result.change_percent == 0.0
    assert result.closest_reference == REFERENCES[0].name


def test_object_in_cabin_is_detected_as_occupied(detector: CabinDetector) -> None:
    result = detector.detect(occupied_cabin_jpeg())
    assert result.occupied is True
    assert result.chamber_state == "OCCUPIED"
    assert result.change_percent >= result.change_percent_threshold


def test_capture_with_different_resolution_is_resized(detector: CabinDetector) -> None:
    image = cv2.imread(str(REFERENCES[1]))
    smaller = cv2.resize(image, (image.shape[1] // 2, image.shape[0] // 2))
    ok, encoded = cv2.imencode(".png", smaller)
    assert ok
    assert detector.detect(encoded.tobytes()).occupied is False


def test_undecodable_image_is_an_error_not_an_empty_cabin(detector: CabinDetector) -> None:
    with pytest.raises(CabinImageError):
        detector.detect(b"no es una imagen")
    with pytest.raises(CabinImageError):
        detector.detect(b"")


def test_missing_references_make_detector_unavailable(tmp_path: Path) -> None:
    with pytest.raises(CabinDetectionUnavailableError):
        CabinDetector(CabinDetectorSettings(reference_dir=tmp_path))


def test_invalid_settings_are_rejected() -> None:
    with pytest.raises(ValueError):
        CabinDetectorSettings(blur_kernel=4)
    with pytest.raises(ValueError):
        CabinDetectorSettings(change_percent_threshold=0)
    with pytest.raises(ValueError):
        CabinDetectorSettings(pixel_threshold=300)


def test_settings_are_read_from_environment(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CABIN_CHANGE_PERCENT_THRESHOLD", "7.5")
    monkeypatch.setenv("CABIN_PIXEL_THRESHOLD", "30")
    monkeypatch.setenv("CABIN_BLUR_KERNEL", "7")
    settings = CabinDetectorSettings.from_env()
    assert settings.change_percent_threshold == 7.5
    assert settings.pixel_threshold == 30
    assert settings.blur_kernel == 7

    monkeypatch.setenv("CABIN_REFERENCE_DIR", str(tmp_path))
    unavailable = build_cabin_detector_from_env()
    assert isinstance(unavailable, UnavailableCabinDetector)
    with pytest.raises(CabinDetectionUnavailableError):
        unavailable.detect(empty_cabin_jpeg())


# --- Endpoint -------------------------------------------------------------------


def setup_function() -> None:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db


def teardown_function() -> None:
    app.dependency_overrides.pop(get_db, None)
    if hasattr(app.state, "cabin_detector"):
        del app.state.cabin_detector


def start_session(monkeypatch, detector: CabinDetector | None) -> tuple[str, str]:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)
    monkeypatch.delenv("CHAMBER_EMPTY_REQUIRES_CAMERA", raising=False)
    if detector is not None:
        app.state.cabin_detector = detector
    with TestSessionLocal() as db:
        user = Usuario(
            nombre="Camara",
            correo=f"{uuid4().hex}@example.com",
            contrasena_hash=hash_password("password-123"),
            rol="registrado",
            puntos_acumulados=0,
            puntos_canjeados=0,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_access_token(user.id_usuario)
    started = client.post(
        "/api/v1/machine-sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"machine_id": "RVM-01"},
    )
    assert started.status_code == 201
    return started.json()["id_sesion_maquina"], token


def post_image(content: bytes, sensor_ocupado: bool, media_type: str = "image/jpeg"):
    return client.post(
        "/api/v1/machines/RVM-01/chamber-image",
        data={"sensor_ocupado": "true" if sensor_ocupado else "false"},
        files={"image": ("cabina.jpg", content, media_type)},
    )


def test_camera_and_sensor_empty_marks_chamber_empty_and_allows_finish(
    monkeypatch, detector: CabinDetector
) -> None:
    session_id, token = start_session(monkeypatch, detector)

    response = post_image(empty_cabin_jpeg(), sensor_ocupado=False)

    assert response.status_code == 200
    body = response.json()
    assert body["estado_camara"] == "EMPTY"
    assert body["id_sesion_maquina"] == session_id
    assert body["sensor_ocupado"] is False
    assert body["deteccion_camara"]["estado"] == "EMPTY"
    assert body["deteccion_camara"]["umbral_porcentaje"] == 5.0
    assert body["deteccion_camara"]["referencia_mas_parecida"].startswith("cabin_empty_")

    finished = client.post(
        f"/api/v1/machine-sessions/{session_id}/finish",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert finished.status_code == 200
    assert finished.json()["estado"] == "FINISHED"


def test_camera_sees_object_even_if_scale_reads_empty(
    monkeypatch, detector: CabinDetector
) -> None:
    session_id, token = start_session(monkeypatch, detector)

    response = post_image(occupied_cabin_jpeg(), sensor_ocupado=False)

    assert response.status_code == 200
    assert response.json()["estado_camara"] == "OCCUPIED"
    assert response.json()["deteccion_camara"]["estado"] == "OCCUPIED"
    not_ready = client.post(
        f"/api/v1/machine-sessions/{session_id}/finish",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert not_ready.status_code == 409
    assert not_ready.json()["detail"]["code"] == "MACHINE_NOT_READY"


def test_scale_occupied_overrides_empty_camera(monkeypatch, detector: CabinDetector) -> None:
    start_session(monkeypatch, detector)

    response = post_image(empty_cabin_jpeg(), sensor_ocupado=True)

    assert response.status_code == 200
    assert response.json()["estado_camara"] == "OCCUPIED"
    assert response.json()["deteccion_camara"]["estado"] == "EMPTY"


def test_json_empty_report_requires_camera_by_default(
    monkeypatch, detector: CabinDetector
) -> None:
    start_session(monkeypatch, detector)

    rejected = client.post(
        "/api/v1/machines/RVM-01/chamber-state",
        json={"estado_camara": "EMPTY"},
    )
    assert rejected.status_code == 409
    assert rejected.json()["detail"]["code"] == "CAMERA_CONFIRMATION_REQUIRED"

    occupied = client.post(
        "/api/v1/machines/RVM-01/chamber-state",
        json={"estado_camara": "OCCUPIED"},
    )
    assert occupied.status_code == 200

    monkeypatch.setenv("CHAMBER_EMPTY_REQUIRES_CAMERA", "false")
    allowed = client.post(
        "/api/v1/machines/RVM-01/chamber-state",
        json={"estado_camara": "EMPTY"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["estado_camara"] == "EMPTY"


def test_chamber_image_without_active_session_returns_409(
    monkeypatch, detector: CabinDetector
) -> None:
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)
    app.state.cabin_detector = detector

    response = post_image(empty_cabin_jpeg(), sensor_ocupado=False)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "MACHINE_SESSION_NOT_ACTIVE"


def test_unavailable_detector_never_reports_empty(monkeypatch) -> None:
    start_session(monkeypatch, None)  # sin detector en app.state

    response = post_image(empty_cabin_jpeg(), sensor_ocupado=False)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "CABIN_DETECTION_UNAVAILABLE"
    state = client.get("/api/v1/machines/RVM-01/session-state")
    assert state.json()["estado_camara"] == "UNKNOWN"


def test_invalid_chamber_image_is_rejected(monkeypatch, detector: CabinDetector) -> None:
    start_session(monkeypatch, detector)

    response = post_image(b"no-es-jpeg", sensor_ocupado=False)

    assert response.status_code == 415
    state = client.get("/api/v1/machines/RVM-01/session-state")
    assert state.json()["estado_camara"] == "UNKNOWN"


def test_chamber_image_requires_machine_key(monkeypatch, detector: CabinDetector) -> None:
    start_session(monkeypatch, detector)
    monkeypatch.setenv("MACHINE_API_KEY", "clave-de-prueba")

    without_key = post_image(empty_cabin_jpeg(), sensor_ocupado=False)
    assert without_key.status_code == 401

    with_key = client.post(
        "/api/v1/machines/RVM-01/chamber-image",
        headers={"X-Machine-Key": "clave-de-prueba"},
        data={"sensor_ocupado": "false"},
        files={"image": ("cabina.jpg", empty_cabin_jpeg(), "image/jpeg")},
    )
    assert with_key.status_code == 200
    assert with_key.json()["estado_camara"] == "EMPTY"


def test_detector_result_is_not_affected_by_numpy_view(detector: CabinDetector) -> None:
    # La API decodifica bytes; también debe aceptar un arreglo ya decodificado.
    image = cv2.imdecode(np.frombuffer(empty_cabin_jpeg(), np.uint8), cv2.IMREAD_COLOR)
    assert detector.detect_array(image).occupied is False


def test_reference_evaluation_reports_one_result_per_reference(
    detector: CabinDetector,
) -> None:
    results = detector.evaluate_references()
    assert len(results) == len(REFERENCES)
    for name, result in zip(detector.reference_names, results):
        assert result.closest_reference != name


def test_brightness_normalization_compensates_exposure_change() -> None:
    image = cv2.imread(str(REFERENCES[1]))
    darker = cv2.convertScaleAbs(image, alpha=0.75, beta=0)
    ok, encoded = cv2.imencode(".png", darker)
    assert ok

    plain = CabinDetector(CabinDetectorSettings(normalize_brightness=False))
    normalized = CabinDetector(CabinDetectorSettings(normalize_brightness=True))

    assert plain.detect(encoded.tobytes()).occupied is True
    assert normalized.detect(encoded.tobytes()).occupied is False
    assert normalized.detect(occupied_cabin_jpeg()).occupied is True


def test_calibration_capture_is_saved_only_when_configured(
    monkeypatch, detector: CabinDetector, tmp_path: Path
) -> None:
    start_session(monkeypatch, detector)
    assert post_image(empty_cabin_jpeg(), sensor_ocupado=False).status_code == 200
    assert list(tmp_path.iterdir()) == []

    capture_dir = tmp_path / "capturas"
    monkeypatch.setenv("CABIN_CAPTURE_DIR", str(capture_dir))
    assert post_image(occupied_cabin_jpeg(), sensor_ocupado=True).status_code == 200

    saved = list(capture_dir.iterdir())
    assert len(saved) == 1
    assert "_RVM-01_OCCUPIED_" in saved[0].name
    assert saved[0].name.endswith("_sensor-ocupado.jpg")
    assert saved[0].read_bytes() == occupied_cabin_jpeg()
