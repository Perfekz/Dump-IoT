from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from app.services.classification_input import ValidatedImage, validate_image
from app.services.image_storage import ImageStorageConflictError, LocalImageStorage


def create_validated_png(color: str) -> ValidatedImage:
    image = Image.new("RGB", (20, 10), color=color)
    output = BytesIO()
    image.save(output, format="PNG")
    return validate_image(output.getvalue(), "image/png")


def test_local_image_storage_writes_image_and_returns_reference(tmp_path: Path) -> None:
    event_id = uuid4()
    image = create_validated_png("white")
    storage = LocalImageStorage(tmp_path / "captures")

    reference = storage.store(event_id, image)

    assert reference.storage_key == event_id.hex
    assert reference.media_type == "image/png"
    assert reference.sha256
    assert reference.size_bytes == len(image.content)
    assert (tmp_path / "captures" / reference.storage_key).read_bytes() == image.content
    assert list((tmp_path / "captures").glob("*.tmp")) == []


def test_local_image_storage_is_idempotent_for_same_event_and_content(
    tmp_path: Path,
) -> None:
    event_id = uuid4()
    image = create_validated_png("white")
    storage = LocalImageStorage(tmp_path)

    first_reference = storage.store(event_id, image)
    second_reference = storage.store(event_id, image)

    assert second_reference == first_reference
    assert len(list(tmp_path.iterdir())) == 1


def test_local_image_storage_rejects_different_content_for_same_event(
    tmp_path: Path,
) -> None:
    event_id = uuid4()
    storage = LocalImageStorage(tmp_path)
    first_image = create_validated_png("white")
    different_image = create_validated_png("black")

    storage.store(event_id, first_image)

    with pytest.raises(ImageStorageConflictError):
        storage.store(event_id, different_image)

    assert (tmp_path / event_id.hex).read_bytes() == first_image.content
