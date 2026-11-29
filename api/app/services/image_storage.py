import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from app.services.classification_input import ValidatedImage


class ImageStorageConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class StoredImage:
    storage_key: str
    media_type: str
    sha256: str
    size_bytes: int


class LocalImageStorage:
    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    def store(self, event_id: UUID, image: ValidatedImage) -> StoredImage:
        storage_key = event_id.hex
        destination = self._root / storage_key
        digest = hashlib.sha256(image.content).hexdigest()
        self._root.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{storage_key}.",
            suffix=".tmp",
            dir=self._root,
        )
        temporary_path = Path(temporary_name)

        try:
            with os.fdopen(descriptor, "wb") as temporary_file:
                temporary_file.write(image.content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            try:
                os.link(temporary_path, destination)
            except FileExistsError:
                if destination.is_symlink() or not destination.is_file():
                    raise ImageStorageConflictError(
                        f"An image already exists for event {event_id}."
                    )
                existing_digest = hashlib.sha256(destination.read_bytes()).hexdigest()
                if existing_digest != digest:
                    raise ImageStorageConflictError(
                        f"An image already exists for event {event_id} "
                        "with different content."
                    )

            return StoredImage(
                storage_key=storage_key,
                media_type=image.media_type,
                sha256=digest,
                size_bytes=len(image.content),
            )
        finally:
            if temporary_path.exists():
                temporary_path.unlink()
