
import hashlib
import hmac
import secrets
import re

from app.database import get_connection


def hash_password(password):
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")

    salt = secrets.token_bytes(16)

    password_hash = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1
    )

    return salt.hex() + "$" + password_hash.hex()


def verify_password(password, stored_hash):
    try:
        salt_hex, hash_hex = stored_hash.split("$")

        salt = bytes.fromhex(salt_hex)
        expected_hash = bytes.fromhex(hash_hex)

        actual_hash = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1
        )

        return hmac.compare_digest(
            actual_hash,
            expected_hash
        )

    except (ValueError, TypeError, AttributeError):
        return False


def register_customer(name, email, password, phone=None):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Name cannot be empty.")

    if not isinstance(email, str):
        raise ValueError("Invalid email address.")

    name = name.strip()
    email = email.strip().lower()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Invalid email address.")

    if phone is not None:
        if not isinstance(phone, str):
            raise ValueError("Invalid phone number.")
        phone = phone.strip() or None

    password_hash = hash_password(password)

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO customers (
                name,
                phone,
                email,
                password_hash,
                role,
                is_active
            )
            VALUES (?, ?, ?, ?, 'customer', 1)
            """,
            (
                name,
                phone,
                email,
                password_hash
            )
        )

        connection.commit()

        customer = connection.execute(
            """
            SELECT id, name, phone, email, role, created_at
            FROM customers
            WHERE id = ?
            """,
            (cursor.lastrowid,)
        ).fetchone()

        return dict(customer)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def authenticate_customer(email, password):
    if not isinstance(email, str) or not isinstance(password, str):
        return None

    email = email.strip().lower()

    connection = get_connection()

    try:
        customer = connection.execute(
            """
            SELECT *
            FROM customers
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

        if customer is None:
            return None

        if not customer["is_active"]:
            return None

        if not customer["password_hash"]:
            return None

        if not verify_password(
            password,
            customer["password_hash"]
        ):
            return None

        return {
            "id": customer["id"],
            "name": customer["name"],
            "email": customer["email"],
            "role": customer["role"]
        }

    finally:
        connection.close()
