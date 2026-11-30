
from app.database import get_connection


VALID_ORDER_STATUSES = {
    "pending",
    "confirmed",
    "preparing",
    "ready",
    "completed",
    "cancelled"
}


# CHECKOUT CART WITH INVENTORY DEDUCTION

def checkout_cart(cart_id):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        cart = connection.execute(
            """
            SELECT id, customer_id, status
            FROM carts
            WHERE id = ?
            """,
            (cart_id,)
        ).fetchone()

        if cart is None:
            raise ValueError("Cart not found.")

        if cart["status"] != "active":
            raise ValueError("This cart is not active.")

        items = connection.execute(
            """
            SELECT
                ci.product_id,
                ci.quantity,
                ci.customization,
                p.name AS product_name,
                p.price_paise,
                p.is_available,
                i.stock_quantity
            FROM cart_items ci
            JOIN products p ON ci.product_id = p.id
            LEFT JOIN inventory i ON i.product_id = p.id
            WHERE ci.cart_id = ?
            ORDER BY ci.id
            """,
            (cart_id,)
        ).fetchall()

        if not items:
            raise ValueError("Cannot checkout an empty cart.")

        subtotal_paise = 0

        # Validate all products before changing inventory.

        for item in items:
            if not item["is_available"]:
                raise ValueError(
                    f"{item['product_name']} is currently unavailable."
                )

            if item["quantity"] <= 0:
                raise ValueError("Invalid product quantity.")

            if item["stock_quantity"] is None:
                raise ValueError(
                    f"Inventory record missing for {item['product_name']}."
                )

            if item["stock_quantity"] < item["quantity"]:
                raise ValueError(
                    f"Insufficient stock for {item['product_name']}. "
                    f"Available: {item['stock_quantity']}, "
                    f"Requested: {item['quantity']}."
                )

            subtotal_paise += (
                item["price_paise"] * item["quantity"]
            )

        discount_paise = 0
        tax_paise = 0

        total_paise = (
            subtotal_paise - discount_paise + tax_paise
        )

        # Create order.

        cursor = connection.execute(
            """
            INSERT INTO orders (
                customer_id,
                status,
                subtotal_paise,
                discount_paise,
                tax_paise,
                total_paise
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                cart["customer_id"],
                "pending",
                subtotal_paise,
                discount_paise,
                tax_paise,
                total_paise
            )
        )

        order_id = cursor.lastrowid

        for item in items:
            product_id = item["product_id"]
            quantity = item["quantity"]

            line_total = (
                item["price_paise"] * quantity
            )

            # Save order item.

            connection.execute(
                """
                INSERT INTO order_items (
                    order_id,
                    product_id,
                    product_name,
                    unit_price_paise,
                    quantity,
                    line_total_paise,
                    customization
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    product_id,
                    item["product_name"],
                    item["price_paise"],
                    quantity,
                    line_total,
                    item["customization"]
                )
            )

            # Deduct stock safely.

            update_cursor = connection.execute(
                """
                UPDATE inventory
                SET
                    stock_quantity = stock_quantity - ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE product_id = ?
                AND stock_quantity >= ?
                """,
                (quantity, product_id, quantity)
            )

            if update_cursor.rowcount != 1:
                raise ValueError(
                    f"Stock deduction failed for {item['product_name']}."
                )

            # Record stock movement.

            connection.execute(
                """
                INSERT INTO inventory_movements (
                    product_id,
                    order_id,
                    movement_type,
                    quantity_change,
                    reason
                )
                VALUES (?, ?, 'order_deduction', ?, ?)
                """,
                (
                    product_id,
                    order_id,
                    -quantity,
                    f"Stock deducted for order #{order_id}"
                )
            )

        # Mark cart as checked out.

        connection.execute(
            """
            UPDATE carts
            SET status = 'checked_out'
            WHERE id = ?
            """,
            (cart_id,)
        )

        connection.commit()

        order = connection.execute(
            """
            SELECT *
            FROM orders
            WHERE id = ?
            """,
            (order_id,)
        ).fetchone()

        order_items = connection.execute(
            """
            SELECT *
            FROM order_items
            WHERE order_id = ?
            ORDER BY id
            """,
            (order_id,)
        ).fetchall()

        return {
            "order": dict(order),
            "items": [dict(item) for item in order_items]
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# GET ORDER DETAILS

def get_order(order_id):
    connection = get_connection()

    try:
        order = connection.execute(
            """
            SELECT *
            FROM orders
            WHERE id = ?
            """,
            (order_id,)
        ).fetchone()

        if order is None:
            return None

        items = connection.execute(
            """
            SELECT *
            FROM order_items
            WHERE order_id = ?
            ORDER BY id
            """,
            (order_id,)
        ).fetchall()

        return {
            "order": dict(order),
            "items": [dict(item) for item in items]
        }

    finally:
        connection.close()


# GET CUSTOMER ORDER HISTORY

def get_customer_orders(customer_id):
    connection = get_connection()

    try:
        customer = connection.execute(
            """
            SELECT id
            FROM customers
            WHERE id = ?
            """,
            (customer_id,)
        ).fetchone()

        if customer is None:
            return None

        orders = connection.execute(
            """
            SELECT
                id,
                customer_id,
                status,
                subtotal_paise,
                discount_paise,
                tax_paise,
                total_paise,
                created_at
            FROM orders
            WHERE customer_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (customer_id,)
        ).fetchall()

        return [dict(order) for order in orders]

    finally:
        connection.close()


# UPDATE ORDER STATUS WITH CANCELLATION RESTORATION

def update_order_status(order_id, new_status):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        if new_status not in VALID_ORDER_STATUSES:
            raise ValueError("Invalid order status.")

        order = connection.execute(
            """
            SELECT id, status, stock_restored
            FROM orders
            WHERE id = ?
            """,
            (order_id,)
        ).fetchone()

        if order is None:
            raise ValueError("Order not found.")

        if order["status"] in {"completed", "cancelled"}:
            raise ValueError(
                "Completed or cancelled orders cannot be modified."
            )

        allowed_transitions = {
            "pending": {"confirmed", "cancelled"},
            "confirmed": {"preparing", "cancelled"},
            "preparing": {"ready"},
            "ready": {"completed"}
        }

        if new_status not in allowed_transitions.get(
            order["status"], set()
        ):
            raise ValueError(
                f"Cannot change status from {order['status']} "
                f"to {new_status}."
            )

        # Restore stock when cancelling an order.

        if new_status == "cancelled":

            if not order["stock_restored"]:

                order_items = connection.execute(
                    """
                    SELECT product_id, quantity
                    FROM order_items
                    WHERE order_id = ?
                    """,
                    (order_id,)
                ).fetchall()

                for item in order_items:

                    if item["product_id"] is None:
                        continue

                    product_id = item["product_id"]
                    quantity = item["quantity"]

                    inventory = connection.execute(
                        """
                        SELECT id
                        FROM inventory
                        WHERE product_id = ?
                        """,
                        (product_id,)
                    ).fetchone()

                    if inventory is None:
                        raise ValueError(
                            f"Inventory record missing for product "
                            f"{product_id}."
                        )

                    connection.execute(
                        """
                        UPDATE inventory
                        SET
                            stock_quantity = stock_quantity + ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE product_id = ?
                        """,
                        (quantity, product_id)
                    )

                    connection.execute(
                        """
                        INSERT INTO inventory_movements (
                            product_id,
                            order_id,
                            movement_type,
                            quantity_change,
                            reason
                        )
                        VALUES (
                            ?, ?,
                            'cancellation_restoration',
                            ?, ?
                        )
                        """,
                        (
                            product_id,
                            order_id,
                            quantity,
                            f"Stock restored for cancelled order #{order_id}"
                        )
                    )

                connection.execute(
                    """
                    UPDATE orders
                    SET stock_restored = 1
                    WHERE id = ?
                    """,
                    (order_id,)
                )

        connection.execute(
            """
            UPDATE orders
            SET status = ?
            WHERE id = ?
            """,
            (new_status, order_id)
        )

        connection.commit()

        updated_order = connection.execute(
            """
            SELECT *
            FROM orders
            WHERE id = ?
            """,
            (order_id,)
        ).fetchone()

        return dict(updated_order)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
