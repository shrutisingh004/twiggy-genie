import hashlib
import hmac
import secrets
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from db import connect

bearer = HTTPBearer()

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1)
    return f"{salt}:{digest.hex()}"

def check_password(password, stored):
    salt = stored.split(":")[0]
    return hmac.compare_digest(hash_password(password, salt), stored)

def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()

def create_token(conn, user_id):
    token = secrets.token_urlsafe(32)  #long random string
    conn.execute(
        "INSERT INTO tokens VALUES (%s, %s, now() + interval '45 days')",
        (hash_token(token), user_id),
    )
    return token

def user_from_token(token):
    """Returns the user who owns this token, or None. The MCP server will use this too."""
    with connect() as conn:
        return conn.execute(
            """SELECT u.id, u.email, u.address, u.city, u.lat, u.lng,
                      u.diet, u.allergens, u.budget
               FROM tokens t JOIN users u ON u.id = t.user_id
               WHERE t.token_hash = %s AND t.expires_at > now()""",
            (hash_token(token),),
        ).fetchone()

def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    """Add this to any route that needs a logged-in user."""
    user = user_from_token(credentials.credentials)
    if user is None:
        raise HTTPException(401, "Invalid or expired token")
    return user