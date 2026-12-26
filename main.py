from contextlib import asynccontextmanager
import json
import logging
from typing import Literal
import psycopg
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from starlette.routing import Route
from auth import bearer, check_password, create_token, current_user, hash_password
import agent
import services
from db import connect
from mcp_server import mcp, mcp_endpoint

@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():  # the MCP server starts and stops with the web server
        yield

app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.router.routes.append(Route("/mcp", endpoint=mcp_endpoint))

CITY_CENTRES = {
    "Bengaluru": (12.9680, 77.5871),
    "Chennai": (13.0689, 80.2747),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Mumbai": (19.0590, 72.8782),
    "Pune": (18.5116, 73.8745),
}
ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
ALIASES = {
    "peanuts": ["peanut"], "tree nuts": ["tree_nut"], "tree_nuts": ["tree_nut"],
    "nuts": ["peanut", "tree_nut"], "milk": ["dairy"], "wheat": ["gluten"],
    "eggs": ["egg"],
}

class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str
    budget: int = Field(500, gt=0)
    address: str = ""
    lat: float | None = None
    lng: float | None = None

    @field_validator("city")
    @classmethod
    def known_city(cls, value):
        city = value.strip().title()
        if city not in CITY_CENTRES:
            raise ValueError(f"city must be one of {list(CITY_CENTRES)}")
        return city

    @field_validator("allergens")
    @classmethod
    def known_allergens(cls, values):
        result = set()
        for value in values:
            name = value.strip().lower()
            for allergen in ALIASES.get(name, [name]):
                # Silently ignoring an allergy is dangerous
                if allergen not in ALLERGENS:
                    raise ValueError(f"unknown allergen '{value}', use {sorted(ALLERGENS)}")
                result.add(allergen)
        return sorted(result)

    def columns(self):
        """Values in the same order as the profile columns in our SQL."""
        lat, lng = self.lat, self.lng
        if lat is None or lng is None:
            lat, lng = CITY_CENTRES[self.city]
        return (self.address, self.city, lat, lng, self.diet, self.allergens, self.budget)

class Login(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=100)

class Signup(Login, Profile):
    pass

def insert_user(conn, profile, email=None, password_hash=None):
    row = conn.execute(
        """INSERT INTO users (email, password_hash, address, city, lat, lng,
                              diet, allergens, budget)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (email, password_hash, *profile.columns()),
    ).fetchone()
    return row["id"]

@app.post("/api/auth/signup")
def signup(data: Signup):
    try:
        with connect() as conn:
            user_id = insert_user(conn, data, data.email.lower(), hash_password(data.password))
            return {"token": create_token(conn, user_id)}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Email already registered")

@app.post("/api/auth/login")
def login(data: Login):
    with connect() as conn:
        user = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = %s", (data.email.lower(),)
        ).fetchone()
        if not user or not check_password(data.password, user["password_hash"]):
            raise HTTPException(401, "Wrong email or password")
        return {"token": create_token(conn, user["id"])}

@app.get("/api/profile")
def get_profile(user=Depends(current_user)):
    return user

@app.put("/api/profile")
def update_profile(profile: Profile, user=Depends(current_user)):
    with connect() as conn:
        conn.execute(
            """UPDATE users SET address=%s, city=%s, lat=%s, lng=%s,
                      diet=%s, allergens=%s, budget=%s
               WHERE id=%s""",
            (*profile.columns(), user["id"]),
        )
    return {"message": "Profile updated"}

@app.post("/api/eval/token")
def eval_token(profile: Profile):
    """Used by the hackathon's automated tests: creates a fresh user."""
    with connect() as conn:
        user_id = insert_user(conn, profile)
        return {"token": create_token(conn, user_id)}

# COMMERCE API
@app.exception_handler(services.CommerceError)
def commerce_error(request, error):
    return JSONResponse({"detail": str(error)}, status_code=400)

class CartItem(BaseModel):
    dish_id: str
    quantity: int = 1

class PlaceOrder(BaseModel):
    confirmation_id: str
    confirm_large_order: bool = False

@app.get("/api/restaurants")
def search(query: str | None = None, cuisine: str | None = None, veg_only: bool = False,
           max_price: int | None = None, min_rating: float | None = None,
           max_eta: int | None = None, min_spice: int | None = None,
           max_spice: int | None = None, user=Depends(current_user)):
    return services.search_restaurants(user, query, cuisine, veg_only, max_price, min_rating, max_eta, min_spice, max_spice)

@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, user=Depends(current_user)):
    return services.get_menu(user, restaurant_id)

@app.get("/api/cart")
def cart(user=Depends(current_user)):
    return services.view_cart(user)

@app.post("/api/cart/items")
def add_item(item: CartItem, user=Depends(current_user)):
    return services.add_to_cart(user, item.dish_id, item.quantity)

@app.post("/api/orders/preview")
def preview(user=Depends(current_user)):
    return services.preview_order(user)

@app.post("/api/orders")
def place(order: PlaceOrder, user=Depends(current_user)):
    return services.place_order(user, order.confirmation_id, order.confirm_large_order)

@app.get("/api/orders/{order_id}")
def track(order_id: int, user=Depends(current_user)):
    return services.track_order(user, order_id)

@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id: int, user=Depends(current_user)):
    return services.cancel_order(user, order_id)

# GENIE WEB APP
class Message(BaseModel):
    message: str = Field(min_length=1, max_length=500)

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.post("/api/chat")
def chat(body: Message, user=Depends(current_user),
         credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    async def events():
        try:
            async for event in agent.chat(credentials.credentials, user, body.message):
                yield json.dumps(event) + "\n"
        except Exception:
            logging.exception("chat failed")  # full error appears in the server log
            text = "Genie hit a problem (possibly the AI rate limit). Please try again shortly."
            yield json.dumps({"type": "text", "text": text}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")