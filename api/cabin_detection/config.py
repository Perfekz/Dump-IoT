
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = BASE_DIR / "references"

# Diferencia mínima entre píxeles.
IMAGE_THRESHOLD = 25

# Porcentaje mínimo para considerar la cabina ocupada.
CHANGE_PERCENT_THRESHOLD = 5.0

# Suavizado de imagen.
BLUR_KERNEL = (5, 5)
