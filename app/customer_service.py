
from app.database import get_connection


def create_customer(name, phone=None):
    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO customers (name, phone)
            VALUES (?, ?)
            """,
            (name, phone)
        )

        connection.commit()

        customer = connection.execute(
            """
            SELECT id, name, phone, created_at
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


def get_customer(customer_id):
    connection = get_connection()

    try:
        customer = connection.execute(
            """
            SELECT id, name, phone, created_at
            FROM customers
            WHERE id = ?
            """,
            (customer_id,)
        ).fetchone()

        if customer is None:
            return None

        return dict(customer)

    finally:
        connection.close()
