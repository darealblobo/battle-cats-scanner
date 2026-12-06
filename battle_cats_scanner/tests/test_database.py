from pathlib import Path

from core.cat_database import CatDatabase

ROOT = Path(__file__).resolve().parent.parent

db = CatDatabase()

db.load(ROOT / "data" / "cat_ids.csv")

print("Loaded", len(db), "cats")

print(db.name(62))
print(db.name(69))

print(db.id("Toy Machine Cat"))
print(db.id("Sleeping Beauty Punt"))