from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import TypedDict

from PIL import Image, UnidentifiedImageError
from ultralytics import YOLO

from .config import CLASS_NAMES_PATH, IMAGE_SIZE, MODEL_PATH


class YOLOClassification(TypedDict):
    class_id: int
    class_name: str
    confidence: float


class YOLOClassifier:
    def __init__(self, model_path: Path = MODEL_PATH) -> None:
        if not model_path.is_file():
            raise FileNotFoundError(f"No se encontró el modelo: {model_path}")
        if not CLASS_NAMES_PATH.is_file():
            raise FileNotFoundError(
                f"No se encontró el mapa de clases: {CLASS_NAMES_PATH}"
            )

        self._class_names = [
            line.strip()
            for line in CLASS_NAMES_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not self._class_names:
            raise ValueError("El mapa de clases está vacío.")

        self._model = YOLO(str(model_path))
        model_names = self._model.names
        if isinstance(model_names, dict):
            model_names = [
                model_names[index] for index in range(len(model_names))
            ]
        if list(model_names) != self._class_names:
            raise ValueError(
                "Las clases del modelo no coinciden con integration/classes.txt."
            )

        self._prediction_lock = Lock()

    def predict(self, image_bytes: bytes) -> YOLOClassification:
        try:
            with Image.open(BytesIO(image_bytes)) as source_image:
                image = source_image.convert("RGB")
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError("No se pudo decodificar la imagen para YOLO.") from exc

        with self._prediction_lock:
            results = self._model.predict(
                source=image,
                imgsz=IMAGE_SIZE,
                verbose=False,
            )

        if len(results) != 1 or results[0].probs is None:
            raise RuntimeError("YOLO no devolvió una clasificación para la imagen.")

        probabilities = results[0].probs
        class_id = int(probabilities.top1)
        if class_id < 0 or class_id >= len(self._class_names):
            raise RuntimeError("YOLO devolvió un identificador de clase desconocido.")

        return {
            "class_id": class_id,
            "class_name": self._class_names[class_id],
            "confidence": float(probabilities.top1conf),
        }
