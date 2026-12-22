import csv
import json
from pathlib import Path

from sqlalchemy import func, select

from app.database import SessionLocal, engine
from app.database import Base
from app.models import Dish, Restaurant


def load_json(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, list):
        raise ValueError(f"{path.name} must contain a JSON array")
    return value


def validate_dataset(dataset_dir: Path) -> dict:
    restaurants = load_json(dataset_dir / "restaurants.json")
    dishes = load_json(dataset_dir / "dishes.json")
    intents = load_json(dataset_dir / "intents.json")
    restaurant_ids = [row["id"] for row in restaurants]
    dish_ids = [row["id"] for row in dishes]
    if len(restaurants) != 120 or len(set(restaurant_ids)) != 120:
        raise ValueError("Expected 120 unique restaurants")
    if len(dishes) != 3000 or len(set(dish_ids)) != 3000:
        raise ValueError("Expected 3000 unique dishes")
    if len(intents) != 40:
        raise ValueError("Expected 40 evaluation intents")
    restaurant_id_set = set(restaurant_ids)
    missing_refs = [row["id"] for row in dishes if row["restaurant_id"] not in restaurant_id_set]
    if missing_refs:
        raise ValueError(f"Missing restaurant references: {missing_refs[:5]}")
    with (dataset_dir / "restaurants.csv").open("r", encoding="utf-8", newline="") as handle:
        restaurant_csv_count = sum(1 for _ in csv.DictReader(handle))
    with (dataset_dir / "dishes.csv").open("r", encoding="utf-8", newline="") as handle:
        dish_csv_count = sum(1 for _ in csv.DictReader(handle))
    if restaurant_csv_count != 120 or dish_csv_count != 3000:
        raise ValueError("JSON/CSV record counts are inconsistent")
    return {"restaurants": 120, "dishes": 3000, "intents": 40, "missing_references": 0}


def seed_database(dataset_dir: Path) -> dict:
    result = validate_dataset(dataset_dir)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        restaurants = load_json(dataset_dir / "restaurants.json")
        dishes = load_json(dataset_dir / "dishes.json")
        for row in restaurants:
            existing = db.get(Restaurant, row["id"])
            values = {
                "name": row["name"],
                "city": row["city"],
                "cuisine": row["cuisine"],
                "description": row["description"],
                "lat": float(row["lat"]),
                "lng": float(row["lng"]),
                "rating": float(row["rating"]),
                "open_hours": row["open_hours"],
                "is_open": bool(row["is_open"]),
                "price_band": int(row["price_band"]),
            }
            if existing:
                for key, value in values.items():
                    setattr(existing, key, value)
            else:
                db.add(Restaurant(id=row["id"], **values))
        db.commit()
        for row in dishes:
            existing = db.get(Dish, row["id"])
            allergens = json.dumps(row["allergens"], ensure_ascii=False)
            values = {
                "restaurant_id": row["restaurant_id"],
                "name": row["name"],
                "veg_type": row["veg_type"],
                "jain_friendly": bool(row["jain_friendly"]),
                "spice_level": int(row["spice_level"]),
                "allergens": allergens,
                "price": float(row["price"]),
                "prep_minutes": int(row["prep_minutes"]),
                "rating": float(row["rating"]),
            }
            if existing:
                for key, value in values.items():
                    setattr(existing, key, value)
            else:
                db.add(Dish(id=row["id"], **values))
        db.commit()
        result["restaurant_count"] = db.scalar(select(func.count()).select_from(Restaurant))
        result["dish_count"] = db.scalar(select(func.count()).select_from(Dish))
        return result
    finally:
        db.close()
