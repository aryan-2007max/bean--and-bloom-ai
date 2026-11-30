

from app.database import get_connection


def create_cart(customer_id):
    connection = get_connection()

    try:
        customer = connection.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,)
        ).fetchone()

        if customer is None:
            return None

        cursor = connection.execute(
            """
            INSERT INTO carts (customer_id, status)
            VALUES (?, 'active')
            """,
            (customer_id,)
        )

        connection.commit()

        cart = connection.execute(
            """
            SELECT id, customer_id, status, created_at
            FROM carts
            WHERE id = ?
            """,
            (cursor.lastrowid,)
        ).fetchone()

        return dict(cart)

    finally:
        connection.close()


def get_cart(cart_id):
    connection = get_connection()

    try:
        cart = connection.execute(
            """
            SELECT id, customer_id, status, created_at
            FROM carts
            WHERE id = ?
            """,
            (cart_id,)
        ).fetchone()

        if cart is None:
            return None

        items = connection.execute(
            """
            SELECT
                ci.id AS item_id,
                p.id AS product_id,
                p.name,
                p.price_paise,
                ci.quantity,
                ci.customization,
                p.price_paise * ci.quantity AS line_total_paise
            FROM cart_items ci
            JOIN products p ON ci.product_id = p.id
            WHERE ci.cart_id = ?
            """,
            (cart_id,)
        ).fetchall()

        result = dict(cart)
        result["items"] = [dict(item) for item in items]

        result["subtotal_paise"] = sum(
            item["line_total_paise"] for item in items
        )

        return result

    finally:
        connection.close()


def add_to_cart(cart_id, product_id, quantity, customization=None):
    connection = get_connection()

    try:
        cart = connection.execute(
            "SELECT id, status FROM carts WHERE id = ?",
            (cart_id,)
        ).fetchone()

        if cart is None or cart["status"] != "active":
            return None

        product = connection.execute(
            """
            SELECT id, is_available
            FROM products
            WHERE id = ?
            """,
            (product_id,)
        ).fetchone()

        if product is None or not product["is_available"]:
            return None

        if quantity <= 0:
            return None

        existing_item = connection.execute(
            """
            SELECT id, quantity
            FROM cart_items
            WHERE cart_id = ?
            AND product_id = ?
            AND customization IS ?
            """,
            (cart_id, product_id, customization)
        ).fetchone()

        if existing_item:
            connection.execute(
                """
                UPDATE cart_items
                SET quantity = quantity + ?
                WHERE id = ?
                """,
                (quantity, existing_item["id"])
            )

        else:
            connection.execute(
                """
                INSERT INTO cart_items
                (cart_id, product_id, quantity, customization)
                VALUES (?, ?, ?, ?)
                """,
                (cart_id, product_id, quantity, customization)
            )

        connection.commit()
        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def update_cart_item(cart_id, item_id, quantity):
    connection = get_connection()

    try:
        cart = connection.execute(
            "SELECT id, status FROM carts WHERE id = ?",
            (cart_id,)
        ).fetchone()

        if cart is None or cart["status"] != "active":
            return None

        if quantity <= 0:
            return None

        item = connection.execute(
            """
            SELECT id
            FROM cart_items
            WHERE id = ? AND cart_id = ?
            """,
            (item_id, cart_id)
        ).fetchone()

        if item is None:
            return None

        connection.execute(
            """
            UPDATE cart_items
            SET quantity = ?
            WHERE id = ? AND cart_id = ?
            """,
            (quantity, item_id, cart_id)
        )

        connection.commit()
        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def remove_from_cart(cart_id, item_id):
    connection = get_connection()

    try:
        cart = connection.execute(
            "SELECT id, status FROM carts WHERE id = ?",
            (cart_id,)
        ).fetchone()

        if cart is None or cart["status"] != "active":
            return None

        item = connection.execute(
            """
            SELECT id
            FROM cart_items
            WHERE id = ? AND cart_id = ?
            """,
            (item_id, cart_id)
        ).fetchone()

        if item is None:
            return None

        connection.execute(
            """
            DELETE FROM cart_items
            WHERE id = ? AND cart_id = ?
            """,
            (item_id, cart_id)
        )

        connection.commit()
        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
