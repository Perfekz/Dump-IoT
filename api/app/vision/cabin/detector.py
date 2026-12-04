"""Detección de cabina vacía u ocupada por diferencia de imágenes (OpenCV).

Compara cada captura contra todas las fotografías de la cabina vacía y usa la
referencia más parecida. Si el porcentaje de píxeles distintos alcanza el
umbral configurado, la cabina se considera ocupada.

El algoritmo y los valores por defecto provienen del prototipo inicial
(``api/cabin_detection`` en versiones anteriores). No identifica materiales:
solo responde si hay algo en la cabina.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


logger = logging.getLogger(__name__)

DEFAULT_REFERENCE_DIR = Path(__file__).resolve().parent / "references"
DEFAULT_PIXEL_THRESHOLD = 25
DEFAULT_CHANGE_PERCENT_THRESHOLD = 5.0
DEFAULT_BLUR_KERNEL = 5
DEFAULT_NORMALIZE_BRIGHTNESS = False
REFERENCE_EXTENSIONS = (".jpg", ".jpeg", ".png")


class CabinDetectionUnavailableError(RuntimeError):
    """El detector no está configurado o no tiene referencias válidas."""


class CabinImageError(ValueError):
    """La imagen recibida no se pudo decodificar."""


@dataclass(frozen=True)
class CabinDetectorSettings:
    reference_dir: Path = DEFAULT_REFERENCE_DIR
    pixel_threshold: int = DEFAULT_PIXEL_THRESHOLD
    change_percent_threshold: float = DEFAULT_CHANGE_PERCENT_THRESHOLD
    blur_kernel: int = DEFAULT_BLUR_KERNEL
    # Ajusta brillo y contraste de la captura a cada referencia antes de
    # comparar. Compensa la exposición automática de la cámara; desactivado
    # por defecto hasta validarlo con fotos reales de objetos.
    normalize_brightness: bool = DEFAULT_NORMALIZE_BRIGHTNESS

    def __post_init__(self) -> None:
        if not 0 <= self.pixel_threshold <= 255:
            raise ValueError("pixel_threshold debe estar entre 0 y 255.")
        if not 0 < self.change_percent_threshold < 100:
            raise ValueError("change_percent_threshold debe estar entre 0 y 100.")
        if self.blur_kernel < 1 or self.blur_kernel % 2 == 0:
            raise ValueError("blur_kernel debe ser un entero impar positivo.")

    @classmethod
    def from_env(cls) -> "CabinDetectorSettings":
        return cls(
            reference_dir=Path(
                os.getenv("CABIN_REFERENCE_DIR") or DEFAULT_REFERENCE_DIR
            ),
            pixel_threshold=int(
                os.getenv("CABIN_PIXEL_THRESHOLD") or DEFAULT_PIXEL_THRESHOLD
            ),
            change_percent_threshold=float(
                os.getenv("CABIN_CHANGE_PERCENT_THRESHOLD")
                or DEFAULT_CHANGE_PERCENT_THRESHOLD
            ),
            blur_kernel=int(os.getenv("CABIN_BLUR_KERNEL") or DEFAULT_BLUR_KERNEL),
            normalize_brightness=(
                os.getenv("CABIN_NORMALIZE_BRIGHTNESS", "").strip().lower() == "true"
            ),
        )


@dataclass(frozen=True)
class CabinDetectionResult:
    occupied: bool
    change_percent: float
    change_percent_threshold: float
    closest_reference: str

    @property
    def chamber_state(self) -> str:
        return "OCCUPIED" if self.occupied else "EMPTY"


class CabinDetector:
    """Detector reutilizable; se crea una vez al iniciar la API."""

    def __init__(self, settings: CabinDetectorSettings | None = None) -> None:
        self.settings = settings or CabinDetectorSettings()
        self._kernel = np.ones((3, 3), np.uint8)
        self._references, self._target_size = self._load_references()

    @property
    def reference_names(self) -> list[str]:
        return [name for name, _ in self._references]

    def _prepare(self, image: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        size = self.settings.blur_kernel
        return cv2.GaussianBlur(gray, (size, size), 0)

    def _load_references(self) -> tuple[list[tuple[str, np.ndarray]], tuple[int, int]]:
        reference_dir = Path(self.settings.reference_dir)
        paths = sorted(
            path
            for path in reference_dir.glob("*")
            if path.is_file() and path.suffix.lower() in REFERENCE_EXTENSIONS
        )
        if not paths:
            raise CabinDetectionUnavailableError(
                f"No se encontraron referencias de cabina vacía en {reference_dir}."
            )

        references: list[tuple[str, np.ndarray]] = []
        target_size: tuple[int, int] | None = None
        for path in paths:
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if image is None:
                logger.warning("No se pudo leer la referencia de cabina %s", path.name)
                continue
            if target_size is None:
                target_size = (image.shape[1], image.shape[0])
            elif (image.shape[1], image.shape[0]) != target_size:
                image = cv2.resize(image, target_size)
            references.append((path.name, self._prepare(image)))

        if not references or target_size is None:
            raise CabinDetectionUnavailableError(
                f"Ninguna referencia de cabina vacía en {reference_dir} es válida."
            )
        logger.info("Referencias de cabina cargadas: %d", len(references))
        return references, target_size

    @staticmethod
    def decode(image_bytes: bytes) -> np.ndarray:
        array = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(array, cv2.IMREAD_COLOR) if array.size else None
        if image is None:
            raise CabinImageError("No se pudo decodificar la imagen de la cabina.")
        return image

    def detect_array(self, image: np.ndarray) -> CabinDetectionResult:
        if (image.shape[1], image.shape[0]) != self._target_size:
            image = cv2.resize(image, self._target_size)
        return self._compare(self._prepare(image))

    def _compare(
        self,
        current: np.ndarray,
        references: list[tuple[str, np.ndarray]] | None = None,
    ) -> CabinDetectionResult:
        best_percent = float("inf")
        best_reference = ""
        for name, reference in references or self._references:
            candidate = (
                self._match_brightness(current, reference)
                if self.settings.normalize_brightness
                else current
            )
            difference = cv2.absdiff(reference, candidate)
            _, mask = cv2.threshold(
                difference,
                self.settings.pixel_threshold,
                255,
                cv2.THRESH_BINARY,
            )
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._kernel)
            percent = np.count_nonzero(mask) / mask.size * 100
            if percent < best_percent:
                best_percent = percent
                best_reference = name

        threshold = self.settings.change_percent_threshold
        return CabinDetectionResult(
            occupied=bool(best_percent >= threshold),
            change_percent=round(float(best_percent), 2),
            change_percent_threshold=threshold,
            closest_reference=best_reference,
        )

    def detect(self, image_bytes: bytes) -> CabinDetectionResult:
        return self.detect_array(self.decode(image_bytes))

    @staticmethod
    def _match_brightness(current: np.ndarray, reference: np.ndarray) -> np.ndarray:
        current_f = current.astype(np.float32)
        mean, std = float(current_f.mean()), float(current_f.std())
        ref_mean, ref_std = float(reference.mean()), float(reference.std())
        scale = ref_std / std if std > 1e-6 else 1.0
        adjusted = (current_f - mean) * scale + ref_mean
        return np.clip(adjusted, 0, 255).astype(np.uint8)

    def evaluate_references(self) -> list[CabinDetectionResult]:
        """Compara cada referencia contra las demás (dejando una fuera).

        Una referencia vacía debería salir por debajo del umbral aunque no
        forme parte del conjunto; si no, las capturas reales vacías también
        se marcarán como ocupadas.
        """
        if len(self._references) < 2:
            raise CabinDetectionUnavailableError(
                "Se necesitan al menos dos referencias para evaluarlas."
            )
        return [
            self._compare(
                prepared,
                [item for i, item in enumerate(self._references) if i != index],
            )
            for index, (_, prepared) in enumerate(self._references)
        ]


class UnavailableCabinDetector:
    """Sustituto cuando no hay referencias; nunca confirma una cabina vacía."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def detect(self, image_bytes: bytes) -> CabinDetectionResult:
        raise CabinDetectionUnavailableError(self.reason)


def build_cabin_detector_from_env() -> CabinDetector | UnavailableCabinDetector:
    try:
        return CabinDetector(CabinDetectorSettings.from_env())
    except (CabinDetectionUnavailableError, ValueError) as exc:
        logger.error("Detector de cabina no disponible: %s", exc)
        return UnavailableCabinDetector(
            f"El detector de cabina no está disponible: {exc}"
        )
