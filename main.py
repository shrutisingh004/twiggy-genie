from typing import Literal
import psycopg
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator
from auth import check_password, create_token, current_user, hash_password
from db import connect

app = FastAPI(title="Twiggy Genie")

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
                # Reject unknown words: silently ignoring an allergy is dangerous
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
    with connect() as conn:
        user_id = insert_user(conn, profile)
        return {"token": create_token(conn, user_id)}