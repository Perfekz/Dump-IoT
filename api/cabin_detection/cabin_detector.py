
from pathlib import Path
import argparse
import json

import cv2
import numpy as np

from config import (
    REFERENCE_DIR,
    IMAGE_THRESHOLD,
    CHANGE_PERCENT_THRESHOLD,
    BLUR_KERNEL,
)


class CabinDetector:
    """
    Detecta si la cabina está vacía comparando una imagen
    contra todas las fotografías de referencia disponibles.
    """

    def __init__(self, reference_dir=REFERENCE_DIR):
        self.reference_dir = Path(reference_dir)
        self.references = self._load_references()

    def _prepare_image(self, image):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(gray, BLUR_KERNEL, 0)

    def _load_references(self):
        extensions = ["*.jpg", "*.jpeg", "*.png"]

        paths = []
        for extension in extensions:
            paths.extend(self.reference_dir.glob(extension))

        paths = sorted(paths)

        if not paths:
            raise FileNotFoundError(
                f"No se encontraron referencias en: {self.reference_dir}"
            )

        references = []
        target_size = None

        for path in paths:
            image = cv2.imread(str(path))

            if image is None:
                print(f"Aviso: no se pudo leer {path.name}")
                continue

            if target_size is None:
                target_size = (image.shape[1], image.shape[0])
            else:
                image = cv2.resize(image, target_size)

            references.append({
                "nombre": path.name,
                "imagen": self._prepare_image(image)
            })

        if not references:
            raise ValueError("No se pudieron cargar referencias válidas.")

        self.target_size = target_size

        print(f"Referencias cargadas: {len(references)}")

        return references

    @staticmethod
    def _load_image(image):
        if isinstance(image, bytes):
            array = np.frombuffer(image, dtype=np.uint8)
            current = cv2.imdecode(array, cv2.IMREAD_COLOR)
        else:
            current = cv2.imread(str(image))

        if current is None:
            raise ValueError("No se pudo leer la imagen recibida.")

        return current

    def detect(self, image, show=False):
        current = self._load_image(image)

        current = cv2.resize(current, self.target_size)
        current_gray = self._prepare_image(current)

        best_percentage = float("inf")
        best_mask = None
        best_reference = None

        kernel = np.ones((3, 3), np.uint8)

        # Comparar contra cada referencia vacía.
        for reference in self.references:

            difference = cv2.absdiff(
                reference["imagen"],
                current_gray
            )

            _, mask = cv2.threshold(
                difference,
                IMAGE_THRESHOLD,
                255,
                cv2.THRESH_BINARY
            )

            mask = cv2.morphologyEx(
                mask,
                cv2.MORPH_OPEN,
                kernel
            )

            changed_pixels = np.count_nonzero(mask)
            total_pixels = mask.size

            percentage = (
                changed_pixels / total_pixels
            ) * 100

            # Guardar la referencia más parecida.
            if percentage < best_percentage:
                best_percentage = percentage
                best_mask = mask
                best_reference = reference["nombre"]

        occupied = best_percentage >= CHANGE_PERCENT_THRESHOLD

        status = (
            "CABINA_OCUPADA"
            if occupied
            else "CABINA_VACIA"
        )

        result = {
            "estado": status,
            "cabina_vacia": not occupied,
            "porcentaje_cambio": round(best_percentage, 2),
            "referencia_mas_parecida": best_reference
        }

        if show:
            preview = current.copy()

            color = (0, 0, 255) if occupied else (0, 180, 0)

            cv2.putText(
                preview,
                status,
                (15, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                color,
                2
            )

            cv2.imshow("Imagen analizada", preview)
            cv2.imshow("Diferencias detectadas", best_mask)

            cv2.waitKey(0)
            cv2.destroyAllWindows()

        return result


def main():
    parser = argparse.ArgumentParser(
        description="Detector de cabina vacía mediante OpenCV."
    )

    parser.add_argument(
        "--image",
        required=True,
        help="Imagen que se desea analizar."
    )

    parser.add_argument(
        "--show",
        action="store_true",
        help="Mostrar imagen y máscara de diferencias."
    )

    args = parser.parse_args()

    detector = CabinDetector()

    result = detector.detect(
        args.image,
        show=args.show
    )

    print(json.dumps(result, indent=4, ensure_ascii=False))


if __name__ == "__main__":
    main()
