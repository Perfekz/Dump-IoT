"""Guardado opcional de capturas de cabina para calibrar el detector.

Solo se activa si ``CABIN_CAPTURE_DIR`` está definido. Cada imagen recibida en
``/machines/{machine_id}/chamber-image`` se guarda con la hora, la máquina,
el estado calculado y el porcentaje de cambio en el nombre del archivo. Así el
equipo puede elegir referencias reales de la cabina vacía y medir objetos.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from app.vision.cabin.detector import CabinDetectionResult


logger = logging.getLogger(__name__)
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png"}


def save_calibration_capture(
    *,
    machine_id: str,
    image_bytes: bytes,
    media_type: str,
    sensor_occupied: bool,
    result: CabinDetectionResult,
) -> Path | None:
    capture_dir = os.getenv("CABIN_CAPTURE_DIR")
    if not capture_dir:
        return None
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    filename = (
        f"{timestamp}_{machine_id}_{result.chamber_state}"
        f"_{result.change_percent:05.2f}pct"
        f"_sensor-{'ocupado' if sensor_occupied else 'vacio'}"
        f"{EXTENSIONS.get(media_type, '.img')}"
    )
    try:
        directory = Path(capture_dir)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / filename
        path.write_bytes(image_bytes)
        return path
    except OSError as exc:
        # La calibración nunca debe bloquear el reporte de estado.
        logger.warning("No se pudo guardar la captura de cabina: %s", exc)
        return None
