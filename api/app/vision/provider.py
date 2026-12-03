import hashlib
import math
from io import BytesIO
from pathlib import Path
from typing import Callable, Mapping

from PIL import Image, UnidentifiedImageError

from app.schemas.classification import VisionPrediction


class VisionUnavailableError(RuntimeError):
    pass


class VisionInferenceError(RuntimeError):
    pass


class UnavailableVisionProvider:
    def predict(self, image_bytes: bytes) -> VisionPrediction:
        raise VisionUnavailableError(
            "El proveedor de visión no está configurado. No se realizó ninguna clasificación."
        )


class UltralyticsVisionProvider:
    def __init__(
        self,
        model_path: Path,
        classifier: Callable[[bytes], Mapping[str, object]] | None = None,
    ) -> None:
        self._model_path = Path(model_path)
        if not self._model_path.is_file():
            raise FileNotFoundError(
                f"No se encontró el archivo de pesos de visión: {self._model_path}"
            )

        classes_path = self._model_path.parent.parent / "classes.txt"
        self._class_names = [
            line.strip()
            for line in classes_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not self._class_names:
            raise ValueError(f"El mapa de clases está vacío: {classes_path}")

        if classifier is None:
            from integration.yolo_classifier import YOLOClassifier

            classifier = YOLOClassifier(self._model_path).predict
        self._classifier = classifier
        self._model_version = self._build_model_version()

    def _build_model_version(self) -> str:
        digest = hashlib.sha256()
        with self._model_path.open("rb") as model_file:
            for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
                digest.update(chunk)

        integration_dir = self._model_path.parent.parent
        for filename in ("classes.txt", "config.py"):
            path = integration_dir / filename
            if not path.is_file():
                raise FileNotFoundError(
                    f"No se encontró el archivo de configuración: {path}"
                )
            digest.update(filename.encode("utf-8"))
            digest.update(path.read_bytes())

        return f"yolo11n-cls-sha256:{digest.hexdigest()}"

    def predict(self, image_bytes: bytes) -> VisionPrediction:
        try:
            with Image.open(BytesIO(image_bytes)) as image:
                image_width, image_height = image.size
            result = self._classifier(image_bytes)
        except (UnidentifiedImageError, OSError, ValueError, RuntimeError) as exc:
            raise VisionInferenceError(
                "No fue posible obtener una clasificación de la imagen."
            ) from exc

        class_id = result.get("class_id")
        class_name = result.get("class_name")
        confidence = result.get("confidence")
        if (
            isinstance(class_id, bool)
            or not isinstance(class_id, int)
            or not isinstance(class_name, str)
            or isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or class_id < 0
            or class_id >= len(self._class_names)
            or class_name != self._class_names[class_id]
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise VisionInferenceError(
                "El clasificador devolvió una respuesta con formato no válido."
            )

        return VisionPrediction(
            model_version=self._model_version,
            image_width=image_width,
            image_height=image_height,
            class_id=class_id,
            class_name=class_name,
            confidence=confidence,
        )
