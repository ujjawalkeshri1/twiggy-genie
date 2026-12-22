import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.seed import validate_dataset


if __name__ == "__main__":
    result = validate_dataset(Path(__file__).resolve().parents[1] / "dataset")
    print(result)
