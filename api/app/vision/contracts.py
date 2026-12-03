from typing import Protocol

from app.schemas.classification import VisionPrediction


class VisionProvider(Protocol):
    def predict(self, image_bytes: bytes) -> VisionPrediction:
        """Clasifica una imagen y devuelve su resultado visual."""
