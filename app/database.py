
import sqlite3
from pathlib import Path

DATABASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "bean_bloom.db"
)


def get_connection():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database():
    connection = get_connection()

    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY,
                category_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                price_paise INTEGER NOT NULL CHECK(price_paise >= 0),
                is_available INTEGER NOT NULL DEFAULT 1,
                extra_flag INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (category_id)
                    REFERENCES categories(id)
            );

            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT UNIQUE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS carts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id)
                    REFERENCES customers(id)
            );

            CREATE TABLE IF NOT EXISTS cart_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cart_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                customization TEXT,
                FOREIGN KEY (cart_id)
                    REFERENCES carts(id),
                FOREIGN KEY (product_id)
                    REFERENCES products(id)
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                status TEXT NOT NULL DEFAULT 'pending',
                subtotal_paise INTEGER NOT NULL DEFAULT 0,
                discount_paise INTEGER NOT NULL DEFAULT 0,
                tax_paise INTEGER NOT NULL DEFAULT 0,
                total_paise INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id)
                    REFERENCES customers(id)
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                unit_price_paise INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                line_total_paise INTEGER NOT NULL,
                customization TEXT,
                FOREIGN KEY (order_id)
                    REFERENCES orders(id)
            );

            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL UNIQUE,
                stock_quantity INTEGER NOT NULL DEFAULT 0
                    CHECK(stock_quantity >= 0),
                reorder_level INTEGER NOT NULL DEFAULT 10
                    CHECK(reorder_level >= 0),
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id)
                    REFERENCES products(id)
            );

            CREATE TABLE IF NOT EXISTS inventory_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                order_id INTEGER,
                movement_type TEXT NOT NULL CHECK(
                    movement_type IN (
                        'initial_stock',
                        'manual_adjustment',
                        'order_deduction',
                        'cancellation_restoration'
                    )
                ),
                quantity_change INTEGER NOT NULL,
                reason TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id)
                    REFERENCES products(id),
                FOREIGN KEY (order_id)
                    REFERENCES orders(id)
            );
        """)

        # Migrate existing order_items table.

        columns = connection.execute(
            "PRAGMA table_info(order_items)"
        ).fetchall()

        column_names = [column["name"] for column in columns]

        if "customization" not in column_names:
            connection.execute(
                "ALTER TABLE order_items ADD COLUMN customization TEXT"
            )

        # Migrate existing orders table.

        order_columns = connection.execute(
            "PRAGMA table_info(orders)"
        ).fetchall()

        order_column_names = [
            column["name"] for column in order_columns
        ]

        if "stock_restored" not in order_column_names:
            connection.execute("""
                ALTER TABLE orders
                ADD COLUMN stock_restored INTEGER NOT NULL DEFAULT 0
                CHECK(stock_restored IN (0, 1))
            """)

        # Add authentication fields to existing customers.

        customer_columns = connection.execute(
            "PRAGMA table_info(customers)"
        ).fetchall()

        customer_column_names = [
            column["name"] for column in customer_columns
        ]

        if "email" not in customer_column_names:
            connection.execute(
                "ALTER TABLE customers ADD COLUMN email TEXT"
            )

        if "password_hash" not in customer_column_names:
            connection.execute(
                "ALTER TABLE customers ADD COLUMN password_hash TEXT"
            )

        if "role" not in customer_column_names:
            connection.execute("""
                ALTER TABLE customers
                ADD COLUMN role TEXT NOT NULL DEFAULT 'customer'
            """)

        if "is_active" not in customer_column_names:
            connection.execute("""
                ALTER TABLE customers
                ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1
                CHECK(is_active IN (0, 1))
            """)

        # Enforce case-insensitive email uniqueness.

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_customers_email_unique
            ON customers (lower(email))
            WHERE email IS NOT NULL
        """)

        connection.commit()

        print("Database initialized successfully!")
        print("Authentication migration completed successfully.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def rupees_to_paise(rupee_price):
    return round(float(rupee_price) * 100)


def import_menu(categories, menu_items):
    connection = get_connection()

    try:
        connection.executemany(
            """
            INSERT INTO categories (id, name)
            VALUES (?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name
            """,
            categories
        )

        connection.executemany(
            """
            INSERT INTO products (
                id, name, description, category_id,
                price_paise, is_available, extra_flag
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                description = excluded.description,
                category_id = excluded.category_id,
                price_paise = excluded.price_paise,
                is_available = excluded.is_available,
                extra_flag = excluded.extra_flag
            """,
            [
                (
                    item["id"],
                    item["name"],
                    item["description"],
                    item["category_id"],
                    rupees_to_paise(item["price"]),
                    item["is_available"],
                    item["extra_flag"]
                )
                for item in menu_items
            ]
        )

        # Seed inventory only for products without inventory records.

        for item in menu_items:
            product_id = item["id"]

            initial_stock = 50 if item["is_available"] else 0

            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO inventory (
                    product_id,
                    stock_quantity,
                    reorder_level
                )
                VALUES (?, ?, 10)
                """,
                (product_id, initial_stock)
            )

            if cursor.rowcount == 1:
                connection.execute(
                    """
                    INSERT INTO inventory_movements (
                        product_id,
                        movement_type,
                        quantity_change,
                        reason
                    )
                    VALUES (?, 'initial_stock', ?, ?)
                    """,
                    (
                        product_id,
                        initial_stock,
                        "Initial inventory setup"
                    )
                )

        connection.commit()

        print(
            f"Imported {len(menu_items)} menu items successfully!"
        )
        print("Inventory initialized without resetting existing stock.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
