from typing import Protocol

from app.schemas.classification import VisionPrediction


class VisionProvider(Protocol):
    def predict(self, image_bytes: bytes) -> VisionPrediction:
        """Return visual detections for one image."""
