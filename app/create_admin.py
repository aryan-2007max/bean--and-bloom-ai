
import sqlite3

from app.auth_service import hash_password
from app.database import get_connection


def create_admin():
    print("\nBean & Bloom - Admin Account Setup\n")

    name = input("Admin name: ").strip()
    email = input("Admin email: ").strip().lower()
    password = input("Admin password: ")
    confirm_password = input("Confirm password: ")

    if not name or not email:
        print("Name and email are required.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    try:
        password_hash = hash_password(password)
    except ValueError as error:
        print("Error:", error)
        return

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO customers (
                name,
                email,
                password_hash,
                role,
                is_active
            )
            VALUES (?, ?, ?, 'admin', 1)
            """,
            (name, email, password_hash)
        )

        connection.commit()

        print("\nAdmin account created successfully.")
        print("Admin ID:", cursor.lastrowid)

    except sqlite3.IntegrityError:
        connection.rollback()
        print("Error: This email may already be registered.")

    finally:
        connection.close()


if __name__ == "__main__":
    create_admin()
