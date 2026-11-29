from app.schemas.classification import VisionPrediction


class VisionUnavailableError(RuntimeError):
    pass


class UnavailableVisionProvider:
    def predict(self, image_bytes: bytes) -> VisionPrediction:
        raise VisionUnavailableError(
            "El proveedor de visión no está configurado. No se realizó ninguna clasificación."
        )
