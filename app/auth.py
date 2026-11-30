
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.auth_service import authenticate_customer
from app.database import get_connection


# Load the persistent environment configuration.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_FILE)

SECRET_KEY = os.getenv("BEAN_BLOOM_SECRET_KEY")

if not SECRET_KEY or len(SECRET_KEY) < 32:
    raise RuntimeError(
        "BEAN_BLOOM_SECRET_KEY must be configured "
        "with at least 32 characters."
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

bearer_scheme = HTTPBearer(auto_error=False)


def create_access_token(customer):
    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    payload = {
        "sub": str(customer["id"]),
        "role": customer["role"],
        "exp": expires_at
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


def authenticate_token_customer(customer_id):
    connection = get_connection()

    try:
        customer = connection.execute(
            """
            SELECT id, name, email, role, is_active
            FROM customers
            WHERE id = ?
            """,
            (int(customer_id),)
        ).fetchone()

        if customer is None or not customer["is_active"]:
            return None

        return dict(customer)

    finally:
        connection.close()

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if credentials is None:
        raise credentials_error

    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        customer_id = payload.get("sub")

        if customer_id is None:
            raise credentials_error

        customer = authenticate_token_customer(customer_id)

        if customer is None:
            raise credentials_error

        return customer

    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_error


    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_error


def get_admin_user(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required."
        )

    return current_user


def login_customer(email, password):
    customer = authenticate_customer(email, password)

    if customer is None:
        return None

    token = create_access_token(customer)

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "customer": customer
    }
