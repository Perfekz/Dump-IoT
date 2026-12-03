from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.vision.provider import (
    UltralyticsVisionProvider,
    VisionInferenceError,
)


def create_png() -> bytes:
    image = Image.new("RGB", (37, 19), color="white")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def create_model_files(tmp_path: Path) -> Path:
    integration_dir = tmp_path / "integration"
    model_path = integration_dir / "models" / "best.pt"
    model_path.parent.mkdir(parents=True)
    model_path.write_bytes(b"test model weights")
    (integration_dir / "classes.txt").write_text(
        "BOTELLA_PLASTICA\nCARTON\nLATA\nVIDRIO\n",
        encoding="utf-8",
    )
    (integration_dir / "config.py").write_text("IMAGE_SIZE = 320\n", encoding="utf-8")
    return model_path


class FakeClassifier:
    def predict(self, image_bytes: bytes) -> dict[str, object]:
        assert image_bytes == create_png()
        return {
            "class_id": 2,
            "class_name": "LATA",
            "confidence": 0.84,
            "decision_model": "RECHAZADO_POR_MODELO",
        }


def test_ultralytics_provider_adapts_raw_classification(tmp_path: Path) -> None:
    provider = UltralyticsVisionProvider(
        create_model_files(tmp_path),
        classifier=FakeClassifier().predict,
    )

    prediction = provider.predict(create_png())

    assert prediction.class_id == 2
    assert prediction.class_name == "LATA"
    assert prediction.confidence == 0.84
    assert prediction.image_width == 37
    assert prediction.image_height == 19
    assert prediction.model_version.startswith("yolo11n-cls-sha256:")
    assert "decision_model" not in prediction.model_dump()


def test_ultralytics_provider_reports_classifier_failure(tmp_path: Path) -> None:
    class FailedClassifier:
        def predict(self, image_bytes: bytes) -> dict[str, object]:
            assert image_bytes
            raise RuntimeError("model execution failed")

    provider = UltralyticsVisionProvider(
        create_model_files(tmp_path),
        classifier=FailedClassifier().predict,
    )

    with pytest.raises(VisionInferenceError):
        provider.predict(create_png())


def test_ultralytics_provider_rejects_malformed_classifier_output(
    tmp_path: Path,
) -> None:
    class MalformedClassifier:
        def predict(self, image_bytes: bytes) -> dict[str, object]:
            assert image_bytes
            return {
                "class_id": "2",
                "class_name": "LATA",
                "confidence": 0.84,
            }

    provider = UltralyticsVisionProvider(
        create_model_files(tmp_path),
        classifier=MalformedClassifier().predict,
    )

    with pytest.raises(VisionInferenceError):
        provider.predict(create_png())
