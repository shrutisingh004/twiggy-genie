import json
from pathlib import Path

from db import connect

ROOT = Path(__file__).parent


def load(filename):
    return json.loads((ROOT / "data" / filename).read_text(encoding="utf-8"))


def main():
    restaurants = load("restaurants.json")
    dishes = load("dishes.json")

    with connect() as conn:  # commits automatically if nothing fails
        conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
        cur = conn.cursor()

        # %(name)s is filled from the dictionary key "name"
        cur.executemany(
            """INSERT INTO restaurants VALUES (
                 %(id)s, %(name)s, %(city)s, %(cuisine)s, %(description)s,
                 %(lat)s, %(lng)s, %(rating)s, %(open_hours)s, %(is_open)s,
                 %(price_band)s)
               ON CONFLICT (id) DO NOTHING""",
            restaurants,
        )
        cur.executemany(
            """INSERT INTO dishes VALUES (
                 %(id)s, %(restaurant_id)s, %(name)s, %(veg_type)s,
                 %(jain_friendly)s, %(spice_level)s, %(allergens)s, %(price)s,
                 %(prep_minutes)s, %(rating)s)
               ON CONFLICT (id) DO NOTHING""",
            dishes,
        )

        for table in ("restaurants", "dishes"):
            count = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
            print(f"{table}: {count} rows")


if __name__ == "__main__":
    main()