from dataclasses import dataclass
from io import BytesIO

from PIL import Image, UnidentifiedImageError


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
ALLOWED_IMAGE_FORMATS = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
}


class InvalidImageError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 415) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedImage:
    content: bytes
    media_type: str
    width: int
    height: int


def validate_image(content: bytes, content_type: str | None) -> ValidatedImage:
    if not content:
        raise InvalidImageError("EMPTY_IMAGE", "La imagen enviada está vacía.")

    if len(content) > MAX_IMAGE_BYTES:
        raise InvalidImageError(
            "IMAGE_TOO_LARGE",
            f"La imagen no debe superar {MAX_IMAGE_BYTES} bytes.",
            status_code=413,
        )

    media_type = content_type or ""
    expected_format = ALLOWED_IMAGE_FORMATS.get(media_type)
    if expected_format is None:
        raise InvalidImageError(
            "UNSUPPORTED_IMAGE_TYPE",
            "Solo se admiten imágenes JPEG o PNG.",
        )

    try:
        with Image.open(BytesIO(content)) as image:
            width, height = image.size
            actual_format = image.format
            image.verify()
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError) as exc:
        raise InvalidImageError(
            "INVALID_IMAGE",
            "El archivo enviado no es una imagen válida.",
        ) from exc

    if actual_format != expected_format:
        raise InvalidImageError(
            "IMAGE_TYPE_MISMATCH",
            "El contenido de la imagen no coincide con el tipo MIME declarado.",
        )

    if width * height > MAX_IMAGE_PIXELS:
        raise InvalidImageError(
            "IMAGE_DIMENSIONS_TOO_LARGE",
            f"La imagen no debe superar {MAX_IMAGE_PIXELS} píxeles.",
            status_code=413,
        )

    return ValidatedImage(
        content=content,
        media_type=media_type,
        width=width,
        height=height,
    )
