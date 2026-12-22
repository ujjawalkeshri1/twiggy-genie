from app.database import Base, SessionLocal, engine
from app.models import User
from app.services import dietary_allowed
from app.seed import seed_database
from pathlib import Path


def test_jain_and_veg_rules():
    db = SessionLocal()
    try:
        dish = type("Dish", (), {"jain_friendly": True, "veg_type": "veg"})()
        assert dietary_allowed(dish, "jain")
        assert dietary_allowed(dish, "veg")
        dish.jain_friendly = False
        assert not dietary_allowed(dish, "jain")
        dish.veg_type = "egg"
        assert not dietary_allowed(dish, "veg")
    finally:
        db.close()
