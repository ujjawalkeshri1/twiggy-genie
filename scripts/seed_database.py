import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.seed import seed_database


if __name__ == "__main__":
    result = seed_database(Path(__file__).resolve().parents[1] / "dataset")
    print(result)
