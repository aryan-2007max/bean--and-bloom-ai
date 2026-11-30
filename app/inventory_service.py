
from app.database import get_connection


def get_all_inventory():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                i.product_id,
                p.name AS product_name,
                i.stock_quantity,
                i.reorder_level,
                i.updated_at,
                CASE
                    WHEN i.stock_quantity = 0 THEN 'out_of_stock'
                    WHEN i.stock_quantity <= i.reorder_level THEN 'low_stock'
                    ELSE 'in_stock'
                END AS stock_status
            FROM inventory i
            JOIN products p ON p.id = i.product_id
            ORDER BY p.name
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def get_low_stock_inventory():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                i.product_id,
                p.name AS product_name,
                i.stock_quantity,
                i.reorder_level,
                i.updated_at
            FROM inventory i
            JOIN products p ON p.id = i.product_id
            WHERE i.stock_quantity <= i.reorder_level
            ORDER BY i.stock_quantity ASC, p.name
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def get_product_inventory(product_id):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT
                i.product_id,
                p.name AS product_name,
                i.stock_quantity,
                i.reorder_level,
                i.updated_at,
                CASE
                    WHEN i.stock_quantity = 0 THEN 'out_of_stock'
                    WHEN i.stock_quantity <= i.reorder_level THEN 'low_stock'
                    ELSE 'in_stock'
                END AS stock_status
            FROM inventory i
            JOIN products p ON p.id = i.product_id
            WHERE i.product_id = ?
        """, (product_id,)).fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


def update_product_inventory(
    product_id,
    new_stock_quantity,
    new_reorder_level
):
    if new_stock_quantity < 0:
        raise ValueError("Stock quantity cannot be negative.")

    if new_reorder_level < 0:
        raise ValueError("Reorder level cannot be negative.")

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        current = connection.execute("""
            SELECT stock_quantity, reorder_level
            FROM inventory
            WHERE product_id = ?
        """, (product_id,)).fetchone()

        if current is None:
            raise ValueError("Inventory record not found.")

        old_stock = current["stock_quantity"]
        quantity_change = new_stock_quantity - old_stock

        connection.execute("""
            UPDATE inventory
            SET
                stock_quantity = ?,
                reorder_level = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE product_id = ?
        """, (
            new_stock_quantity,
            new_reorder_level,
            product_id
        ))

        if quantity_change != 0:
            connection.execute("""
                INSERT INTO inventory_movements (
                    product_id,
                    movement_type,
                    quantity_change,
                    reason
                )
                VALUES (?, 'manual_adjustment', ?, ?)
            """, (
                product_id,
                quantity_change,
                "Manual inventory adjustment"
            ))

        connection.commit()

        return get_product_inventory(product_id)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
