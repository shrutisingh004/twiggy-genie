import math
import secrets
from psycopg.types.json import Jsonb
from db import connect

SPEED_KMPH = 20          # assumed delivery speed in city traffic
CONFIRM_ABOVE = 2000  
PREVIEW_MINUTES = 5      # how long a confirmation id stays valid
# (status, seconds after placing when it starts). Short, so it is easy to demo.
STAGES = [("PLACED", 0), ("ACCEPTED", 30), ("PREPARING", 60),
          ("OUT_FOR_DELIVERY", 180), ("DELIVERED", 300)]

# Joins each dish with its restaurant. Descriptions are deliberately NOT selected: they are untrusted text and must never reach the AI model.
DISH_SQL = """SELECT d.*, r.name AS restaurant_name, r.city, r.cuisine, r.lat, r.lng,
                     r.is_open, r.rating AS restaurant_rating
              FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id"""

class CommerceError(Exception):
    """A request that breaks a rule. The message is shown to the user."""

# RULES
def travel_minutes(lat1, lng1, lat2, lng2):
    """Straight-line (haversine) distance turned into minutes."""
    lat1, lng1, lat2, lng2 = map(math.radians, (lat1, lng1, lat2, lng2))
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    km = 2 * 6371 * math.asin(math.sqrt(a))
    return math.ceil(km / SPEED_KMPH * 60)

def eta_minutes(user, dish):
    return dish["prep_minutes"] + travel_minutes(dish["lat"], dish["lng"], user["lat"], user["lng"])

def blocked_reason(user, dish):
    """Why this user must not get this dish, or None if it is fine."""
    clash = set(dish["allergens"]) & set(user["allergens"])
    if clash:
        return f"contains your allergen: {', '.join(sorted(clash))}"
    diet = user["diet"]
    if diet == "veg" and dish["veg_type"] != "veg":
        return "not vegetarian"
    if diet == "jain" and not (dish["veg_type"] == "veg" and dish["jain_friendly"]):
        return "not Jain-friendly"
    if diet == "eggetarian" and dish["veg_type"] == "nonveg":
        return "non-veg"
    return None

def check_orderable(user, dish):
    if not dish["is_open"]:
        raise CommerceError(f"{dish['restaurant_name']} is closed")
    if dish["city"] != user["city"]:
        raise CommerceError(f"{dish['restaurant_name']} does not deliver to {user['city']}")
    reason = blocked_reason(user, dish)
    if reason:
        raise CommerceError(f"{dish['name']} {reason}")

def public_dish(user, dish):
    keys = ("id", "name", "veg_type", "jain_friendly", "spice_level", "allergens", "price", "rating")
    return {**{k: dish[k] for k in keys}, "eta_minutes": eta_minutes(user, dish)}


# SEARCH AND MENU
def search_restaurants(user, query=None, cuisine=None, veg_only=False, max_price=None,
                       min_rating=None, max_eta=None, min_spice=None, max_spice=None):
    sql = DISH_SQL + " WHERE r.city = %s AND r.is_open"
    values = [user["city"]]
    filters = [("d.name ILIKE %s", f"%{query}%" if query else None),
               ("r.cuisine ILIKE %s", cuisine),
               ("d.price <= %s", max_price),
               ("r.rating >= %s::real", min_rating),
               ("d.spice_level >= %s", min_spice),
               ("d.spice_level <= %s", max_spice)]
    for condition, value in filters:
        if value is not None:
            sql += " AND " + condition
            values.append(value)
    with connect() as conn:
        rows = conn.execute(sql + " ORDER BY d.rating DESC, d.id", values).fetchall()

    found = {}
    for d in rows:
        if blocked_reason(user, d) or (veg_only and d["veg_type"] != "veg"):
            continue
        if max_eta is not None and eta_minutes(user, d) > max_eta:
            continue
        r = found.setdefault(d["restaurant_id"], {
            "id": d["restaurant_id"], "name": d["restaurant_name"], "cuisine": d["cuisine"],
            "rating": round(d["restaurant_rating"], 1), "matching_dishes": []})
        if len(r["matching_dishes"]) < 3:
            r["matching_dishes"].append(public_dish(user, d))
    return sorted(found.values(), key=lambda r: -r["rating"])[:10]

def get_menu(user, restaurant_id):
    with connect() as conn:
        rows = conn.execute(DISH_SQL + " WHERE r.id = %s ORDER BY d.id", (restaurant_id,)).fetchall()
    if not rows:
        raise CommerceError("Restaurant not found")
    return {"restaurant_id": restaurant_id, "name": rows[0]["restaurant_name"],
            "is_open": rows[0]["is_open"],
            "dishes": [{**public_dish(user, d), "blocked_reason": blocked_reason(user, d)}
                       for d in rows]}

# CART
def cart_rows(conn, user_id):
    return conn.execute(
        DISH_SQL.replace("SELECT d.*", "SELECT c.quantity, d.*")
        + " JOIN cart_items c ON c.dish_id = d.id WHERE c.user_id = %s ORDER BY d.id",
        (user_id,)).fetchall()

def summarise(user, rows):
    items = [{"dish_id": d["id"], "name": d["name"], "price": d["price"],
              "quantity": d["quantity"]} for d in rows]
    total = sum(i["price"] * i["quantity"] for i in items)
    return {"restaurant": rows[0]["restaurant_name"] if rows else None, "items": items,
            "total": total, "over_budget": total > user["budget"],
            "eta_minutes": max((eta_minutes(user, d) for d in rows), default=None)}

def view_cart(user):
    with connect() as conn:
        return summarise(user, cart_rows(conn, user["id"]))

def add_to_cart(user, dish_id, quantity=1):
    if quantity == 0 or abs(quantity) > 50:
        raise CommerceError("Quantity must be between -50 and 50, and not 0")
    with connect() as conn:
        dish = conn.execute(DISH_SQL + " WHERE d.id = %s", (dish_id,)).fetchone()
        if not dish:
            raise CommerceError("Dish not found")
        rows = cart_rows(conn, user["id"])
        current = next((r["quantity"] for r in rows if r["id"] == dish_id), 0)
        new = current + quantity
        if new <= 0:
            conn.execute("DELETE FROM cart_items WHERE user_id=%s AND dish_id=%s",
                         (user["id"], dish_id))
        else:
            if quantity > 0:
                check_orderable(user, dish)
                if rows and rows[0]["restaurant_id"] != dish["restaurant_id"]:
                    raise CommerceError(f"Your cart has items from {rows[0]['restaurant_name']}. "
                                        "Remove them before ordering from another restaurant.")
            conn.execute(
                """INSERT INTO cart_items VALUES (%s, %s, %s)
                   ON CONFLICT (user_id, dish_id) DO UPDATE SET quantity = EXCLUDED.quantity""",
                (user["id"], dish_id, new))
        return summarise(user, cart_rows(conn, user["id"]))

# ORDERS
def preview_order(user):
    with connect() as conn:
        rows = cart_rows(conn, user["id"])
        if not rows:
            raise CommerceError("Your cart is empty")
        for dish in rows:
            check_orderable(user, dish)
        summary = summarise(user, rows)
        confirmation_id = secrets.token_urlsafe(12)
        conn.execute(
            """INSERT INTO previews (id, user_id, items, expires_at)
               VALUES (%s, %s, %s, now() + make_interval(mins => %s))""",
            (confirmation_id, user["id"], Jsonb(summary["items"]), PREVIEW_MINUTES))
    return {**summary, "confirmation_id": confirmation_id,
            "needs_extra_confirmation": summary["total"] > CONFIRM_ABOVE}

def place_order(user, confirmation_id, confirm_large_order=False):
    # If any check raises, the whole transaction is rolled back.
    with connect() as conn:
        # Marking it used in the same statement stops one id placing two orders
        preview = conn.execute(
            """UPDATE previews SET used = TRUE
               WHERE id = %s AND user_id = %s AND NOT used AND expires_at > now()
               RETURNING items""", (confirmation_id, user["id"])).fetchone()
        if not preview:
            raise CommerceError("Invalid, expired or used confirmation id. Preview the order again.")
        rows = cart_rows(conn, user["id"])
        for dish in rows:
            check_orderable(user, dish)
        summary = summarise(user, rows)
        if summary["items"] != preview["items"]:
            raise CommerceError("The cart changed after the preview. Preview the order again.")
        if summary["total"] > CONFIRM_ABOVE and not confirm_large_order:
            raise CommerceError(f"Total is Rs {summary['total']}, above Rs {CONFIRM_ABOVE}. "
                                "Ask the user again, then set confirm_large_order to true.")
        order_id = conn.execute(
            """INSERT INTO orders (user_id, items, total) VALUES (%s, %s, %s)
               RETURNING id""",
            (user["id"], Jsonb(summary["items"]), summary["total"])).fetchone()["id"]
        conn.execute("DELETE FROM cart_items WHERE user_id = %s", (user["id"],))
    return track_order(user, order_id)

def status_after(seconds):
    """Status depends only on how much time has passed."""
    return [name for name, start in STAGES if seconds >= start][-1]

def track_order(user, order_id):
    with connect() as conn:
        order = conn.execute(
            """SELECT id, items, total, cancelled,
                      EXTRACT(EPOCH FROM now() - placed_at) AS age
               FROM orders WHERE id = %s AND user_id = %s""",
            (order_id, user["id"])).fetchone()
    if not order:
        raise CommerceError("Order not found")
    status = "CANCELLED" if order["cancelled"] else status_after(order["age"])
    return {"order_id": order["id"], "status": status,
            "items": order["items"], "total": order["total"]}

def cancel_order(user, order_id):
    status = track_order(user, order_id)["status"]
    if status not in ("PLACED", "ACCEPTED"):
        raise CommerceError(f"Cannot cancel an order that is {status}")
    with connect() as conn:
        conn.execute("UPDATE orders SET cancelled = TRUE WHERE id = %s AND user_id = %s",
                     (order_id, user["id"]))
    return track_order(user, order_id)