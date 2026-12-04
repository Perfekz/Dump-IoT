"""Herramienta de calibración del detector de cabina.

Uso desde la carpeta ``api``::

    python -m app.vision.cabin.cli --image foto.jpg [--image otra.jpg] [--show]
    python -m app.vision.cabin.cli --evaluate-references

Usa los mismos umbrales y variables de entorno que la API
(``CABIN_REFERENCE_DIR``, ``CABIN_PIXEL_THRESHOLD``,
``CABIN_CHANGE_PERCENT_THRESHOLD`` y ``CABIN_BLUR_KERNEL``).
``--show`` abre ventanas de OpenCV; no funciona dentro de Docker.
"""

import argparse
import json
from pathlib import Path

from app.vision.cabin.detector import CabinDetector, CabinDetectorSettings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analiza imágenes con el detector de cabina vacía."
    )
    parser.add_argument(
        "--image",
        action="append",
        default=[],
        help="Imagen a analizar. Puede repetirse.",
    )
    parser.add_argument(
        "--evaluate-references",
        action="store_true",
        help=(
            "Compara cada referencia contra las demás. Una referencia vacía "
            "debería quedar por debajo del umbral."
        ),
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Mostrar la imagen con su estado (requiere entorno gráfico).",
    )
    args = parser.parse_args()
    if not args.image and not args.evaluate_references:
        parser.error("indica --image o --evaluate-references")

    detector = CabinDetector(CabinDetectorSettings.from_env())
    print(f"Referencias: {', '.join(detector.reference_names)}")
    print(
        "Umbral: {}% | normalizar brillo: {}".format(
            detector.settings.change_percent_threshold,
            detector.settings.normalize_brightness,
        )
    )

    if args.evaluate_references:
        print("\nEvaluación dejando una referencia fuera:")
        for name, result in zip(
            detector.reference_names, detector.evaluate_references()
        ):
            verdict = "OK" if not result.occupied else "FALSO OCUPADO"
            print(
                f"  {name}: {result.change_percent:.2f}% "
                f"(más parecida: {result.closest_reference}) -> {verdict}"
            )

    for image_path in args.image:
        content = Path(image_path).read_bytes()
        result = detector.detect(content)
        print(
            json.dumps(
                {
                    "imagen": image_path,
                    "estado_camara": result.chamber_state,
                    "porcentaje_cambio": result.change_percent,
                    "umbral_porcentaje": result.change_percent_threshold,
                    "referencia_mas_parecida": result.closest_reference,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        if args.show:
            import cv2

            preview = detector.decode(content)
            color = (0, 0, 255) if result.occupied else (0, 180, 0)
            cv2.putText(
                preview,
                f"{result.chamber_state} {result.change_percent:.2f}%",
                (15, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                color,
                2,
            )
            cv2.imshow(image_path, preview)
            cv2.waitKey(0)
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
