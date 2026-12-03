import json
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4
from uuid import UUID

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from app.db.session import engine
from app.main import app
from app.routers.classifications import get_vision_provider
from app.schemas.classification import VisionPrediction


def create_png() -> bytes:
    image = Image.new("RGB", (32, 24), color="white")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def create_metadata() -> dict[str, object]:
    return {
        "event_id": str(uuid4()),
        "machine_id": "RVM-INTEGRATION",
        "weight_g": 8.25,
        "metal_detected": False,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "anonymous_session_id": None,
    }


class SimulatedVisionProvider:
    def predict(self, image_bytes: bytes) -> VisionPrediction:
        assert image_bytes
        return VisionPrediction(
            model_version="integration-test-only",
            image_width=32,
            image_height=24,
            class_id=0,
            class_name="BOTELLA_PLASTICA",
            confidence=0.91,
        )


def test_classification_flow_with_postgres_and_simulated_vision(monkeypatch) -> None:
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED_MACHINES", "true")
    monkeypatch.delenv("MACHINE_API_KEY", raising=False)
    monkeypatch.setitem(
        app.dependency_overrides,
        get_vision_provider,
        SimulatedVisionProvider,
    )

    with engine.connect() as connection:
        database_name = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()
        has_applied_migration = connection.execute(
            text("SELECT EXISTS (SELECT 1 FROM alembic_version)")
        ).scalar_one()
    assert database_name == "dump_iot_integration"
    assert has_applied_migration

    metadata = create_metadata()
    with TestClient(app) as client:
        real_prediction = app.state.vision_provider.predict(create_png())
        assert real_prediction.class_id in range(4)
        assert real_prediction.class_name in {
            "BOTELLA_PLASTICA",
            "CARTON",
            "LATA",
            "VIDRIO",
        }
        assert 0.0 <= real_prediction.confidence <= 1.0
        assert real_prediction.image_width == 32
        assert real_prediction.image_height == 24
        response = client.post(
            "/api/v1/classifications",
            data={"metadata": json.dumps(metadata)},
            files={"image": ("capture.png", create_png(), "image/png")},
        )

    assert response.status_code == 200
    result = response.json()
    assert result["event_id"] == metadata["event_id"]
    assert result["machine_id"] == "RVM-INTEGRATION"
    assert result["prediction"]["model_version"] == "integration-test-only"
    assert result["prediction"]["image_width"] == 32
    assert result["prediction"]["image_height"] == 24
    assert result["prediction"]["class_id"] == 0
    assert result["prediction"]["class_name"] == "BOTELLA_PLASTICA"
    assert result["prediction"]["confidence"] == 0.91
    assert result["decision"] == {
        "status": "ACCEPTED",
        "reason_code": "ACCEPTED",
        "destination": "BOTELLA_PLASTICA",
        "material": "BOTELLA_PLASTICA",
    }
    assert "points" not in result
    with engine.connect() as connection:
        event_count = connection.execute(
            text(
                "SELECT count(*) FROM eventos_clasificacion "
                "WHERE event_id = :event_id"
            ),
            {"event_id": UUID(metadata["event_id"])},
        ).scalar_one()
    assert event_count == 1
