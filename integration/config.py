from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "models" / "best.pt"
CLASS_NAMES_PATH = BASE_DIR / "classes.txt"

IMAGE_SIZE = 320
