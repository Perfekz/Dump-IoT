from io import BytesIO

import pytest
from PIL import Image

from app.services import classification_input
from app.services.classification_input import (
    MAX_IMAGE_BYTES,
    MAX_IMAGE_PIXELS,
    InvalidImageError,
    ValidatedImage,
    validate_image,
)


def create_png() -> bytes:
    image = Image.new("RGB", (20, 10), color="white")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def create_jpeg() -> bytes:
    image = Image.new("RGB", (20, 10), color="white")
    output = BytesIO()
    image.save(output, format="JPEG")
    return output.getvalue()


def test_validate_image_rejects_file_over_size_limit() -> None:
    with pytest.raises(InvalidImageError) as error:
        validate_image(b"x" * (MAX_IMAGE_BYTES + 1), "image/png")

    assert error.value.code == "IMAGE_TOO_LARGE"
    assert str(error.value) == f"La imagen no debe superar {MAX_IMAGE_BYTES} bytes."
    assert error.value.status_code == 413


def test_validate_image_rejects_dimensions_over_pixel_limit(monkeypatch) -> None:
    class OversizedImage:
        size = (MAX_IMAGE_PIXELS + 1, 1)
        format = "PNG"

        def __enter__(self):
            return self

        def __exit__(
            self,
            _exc_type: object,
            _exc_value: object,
            _traceback: object,
        ) -> bool:
            return (
                _exc_type is None
                and _exc_value is None
                and _traceback is None
            )

        def verify(self) -> None:
            return None

    def open_oversized_image(content: BytesIO) -> OversizedImage:
        assert content.getvalue() == b"image-bytes"
        return OversizedImage()

    monkeypatch.setattr(classification_input.Image, "open", open_oversized_image)

    with pytest.raises(InvalidImageError) as error:
        validate_image(b"image-bytes", "image/png")

    assert error.value.code == "IMAGE_DIMENSIONS_TOO_LARGE"
    assert str(error.value) == (
        f"La imagen no debe superar {MAX_IMAGE_PIXELS} píxeles."
    )
    assert error.value.status_code == 413


@pytest.mark.parametrize(
    ("content", "content_type", "expected_code", "expected_message"),
    [
        (b"", "image/png", "EMPTY_IMAGE", "La imagen enviada está vacía."),
        (
            b"not an image",
            "image/png",
            "INVALID_IMAGE",
            "El archivo enviado no es una imagen válida.",
        ),
        (
            create_png(),
            "image/gif",
            "UNSUPPORTED_IMAGE_TYPE",
            "Solo se admiten imágenes JPEG o PNG.",
        ),
    ],
)
def test_validate_image_rejects_invalid_input(
    content: bytes,
    content_type: str,
    expected_code: str,
    expected_message: str,
) -> None:
    with pytest.raises(InvalidImageError) as error:
        validate_image(content, content_type)

    assert error.value.code == expected_code
    assert str(error.value) == expected_message


def test_validate_image_returns_verified_media_type_and_dimensions() -> None:
    validated = validate_image(create_png(), "image/png")

    assert validated.media_type == "image/png"
    assert (validated.width, validated.height) == (20, 10)


def test_validate_image_accepts_jpeg_from_camera() -> None:
    validated: ValidatedImage = validate_image(create_jpeg(), "image/jpeg")

    assert validated.media_type == "image/jpeg"
    assert (validated.width, validated.height) == (20, 10)

