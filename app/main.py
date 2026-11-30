
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.database import get_connection

from app.auth_service import register_customer as create_auth_customer
from app.auth import (
    get_current_user,
    get_admin_user,
    login_customer
)

from app.cart_service import (
    create_cart,
    get_cart,
    add_to_cart,
    update_cart_item,
    remove_from_cart
)

from app.ai_service import (
    get_ai_response,
    extract_order_items,
    understand_cart_action
)

from app.order_service import (
    checkout_cart,
    get_order,
    get_customer_orders,
    update_order_status
)

from app.inventory_service import (
    get_all_inventory,
    get_low_stock_inventory,
    get_product_inventory,
    update_product_inventory
)


# REQUEST MODELS

class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=20)


class LoginRequest(BaseModel):
    email: str
    password: str


class CartItemRequest(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=100)
    customization: str | None = None


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(gt=0, le=100)


class OrderMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class OrderStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=20)


class InventoryUpdateRequest(BaseModel):
    stock_quantity: int = Field(ge=0)
    reorder_level: int = Field(ge=0)


# FASTAPI APPLICATION

app = FastAPI(
    title="Bean & Bloom API",
    description="AI-powered cafe ordering system",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# OWNERSHIP VALIDATION

def verify_cart_owner(cart_id, current_user):
    connection = get_connection()

    try:
        cart = connection.execute(
            """
            SELECT id, customer_id
            FROM carts
            WHERE id = ?
            """,
            (cart_id,)
        ).fetchone()

        if cart is None:
            raise HTTPException(
                status_code=404,
                detail="Cart not found."
            )

        if (
            cart["customer_id"] != current_user["id"]
            and current_user["role"] != "admin"
        ):
            raise HTTPException(
                status_code=403,
                detail="You cannot access this cart."
            )

        return cart

    finally:
        connection.close()


def verify_order_owner(order_id, current_user):
    connection = get_connection()

    try:
        order = connection.execute(
            """
            SELECT id, customer_id
            FROM orders
            WHERE id = ?
            """,
            (order_id,)
        ).fetchone()

        if order is None:
            raise HTTPException(
                status_code=404,
                detail="Order not found."
            )

        if (
            order["customer_id"] != current_user["id"]
            and current_user["role"] != "admin"
        ):
            raise HTTPException(
                status_code=403,
                detail="You cannot access this order."
            )

        return order

    finally:
        connection.close()


# HOME AND HEALTH

@app.get("/")
def home():
    return {
        "message": "Welcome to Bean & Bloom!",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "Bean & Bloom"
    }


# AUTHENTICATION APIs

@app.post("/auth/register")
def register(request: RegisterRequest):

    try:
        customer = create_auth_customer(
            request.name,
            request.email,
            request.password,
            request.phone
        )

        return {
            "message": "Customer registered successfully.",
            "customer": customer
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        print("REGISTRATION ERROR:", repr(error))

        raise HTTPException(
            status_code=409,
            detail="Registration failed. Email or phone may already exist."
        )


@app.post("/auth/login")
def login(request: LoginRequest):

    result = login_customer(
        request.email,
        request.password
    )

    if result is None:
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password."
        )

    return result


@app.get("/auth/me")
def current_customer(
    current_user: dict = Depends(get_current_user)
):
    return {
        "customer": current_user
    }


# CATEGORY API

@app.get("/categories")
def get_categories():
    connection = get_connection()

    try:
        rows = connection.execute(
            "SELECT id, name FROM categories ORDER BY id"
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# MENU APIs

@app.get("/menu")
def get_menu():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                p.id,
                p.name,
                p.description,
                c.name AS category,
                p.price_paise,
                p.is_available,
                p.extra_flag
            FROM products p
            JOIN categories c ON p.category_id = c.id
            ORDER BY p.id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


@app.get("/menu/{product_id}")
def get_product(product_id: int):
    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT
                p.id,
                p.name,
                p.description,
                c.name AS category,
                p.price_paise,
                p.is_available,
                p.extra_flag
            FROM products p
            JOIN categories c ON p.category_id = c.id
            WHERE p.id = ?
        """, (product_id,)).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Product not found."
            )

        return dict(row)

    finally:
        connection.close()


@app.get("/menu/search/{query}")
def search_menu(query: str):
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                id,
                name,
                description,
                price_paise,
                is_available
            FROM products
            WHERE name LIKE ?
            ORDER BY name
        """, (f"%{query}%",)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# INVENTORY APIs

@app.get("/inventory")
def inventory_details():
    return get_all_inventory()


@app.get("/inventory/low-stock")
def low_stock_inventory():
    return get_low_stock_inventory()


@app.get("/inventory/{product_id}")
def product_inventory_details(product_id: int):
    inventory = get_product_inventory(product_id)

    if inventory is None:
        raise HTTPException(
            status_code=404,
            detail="Inventory record not found."
        )

    return inventory


@app.put("/inventory/{product_id}")
def update_inventory(
    product_id: int,
    request: InventoryUpdateRequest,
    admin: dict = Depends(get_admin_user)
):
    try:
        updated_inventory = update_product_inventory(
            product_id,
            request.stock_quantity,
            request.reorder_level
        )

        return {
            "message": "Inventory updated successfully.",
            "inventory": updated_inventory
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        print("INVENTORY UPDATE ERROR:", repr(error))

        raise HTTPException(
            status_code=500,
            detail="Could not update inventory."
        )


# CUSTOMER APIs

@app.get("/customers/{customer_id}")
def customer_details(
    customer_id: int,
    current_user: dict = Depends(get_current_user)
):
    if (
        customer_id != current_user["id"]
        and current_user["role"] != "admin"
    ):
        raise HTTPException(
            status_code=403,
            detail="You cannot access this customer."
        )

    connection = get_connection()

    try:
        customer = connection.execute(
            """
            SELECT id, name, phone, email, role, created_at
            FROM customers
            WHERE id = ?
            """,
            (customer_id,)
        ).fetchone()

        if customer is None:
            raise HTTPException(
                status_code=404,
                detail="Customer not found."
            )

        return dict(customer)

    finally:
        connection.close()


# CART APIs

@app.post("/carts")
def register_cart(
    current_user: dict = Depends(get_current_user)
):
    cart = create_cart(current_user["id"])

    if cart is None:
        raise HTTPException(
            status_code=400,
            detail="Could not create cart."
        )

    return cart


@app.get("/carts/{cart_id}")
def cart_details(
    cart_id: int,
    current_user: dict = Depends(get_current_user)
):
    verify_cart_owner(cart_id, current_user)

    return get_cart(cart_id)


# ADD PRODUCT TO CART

@app.post("/carts/{cart_id}/items")
def add_cart_item(
    cart_id: int,
    item: CartItemRequest,
    current_user: dict = Depends(get_current_user)
):
    verify_cart_owner(cart_id, current_user)

    result = add_to_cart(
        cart_id,
        item.product_id,
        item.quantity,
        item.customization
    )

    if result is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid cart, unavailable product, or inactive cart."
        )

    return {
        "message": "Product added to cart successfully.",
        "cart": get_cart(cart_id)
    }


# UPDATE CART ITEM QUANTITY

@app.put("/carts/{cart_id}/items/{item_id}")
def update_cart_quantity(
    cart_id: int,
    item_id: int,
    request: CartItemUpdateRequest,
    current_user: dict = Depends(get_current_user)
):
    verify_cart_owner(cart_id, current_user)

    result = update_cart_item(
        cart_id,
        item_id,
        request.quantity
    )

    if result is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid cart or cart item."
        )

    return {
        "message": "Cart item quantity updated successfully.",
        "cart": get_cart(cart_id)
    }


# REMOVE PRODUCT FROM CART

@app.delete("/carts/{cart_id}/items/{item_id}")
def delete_cart_item(
    cart_id: int,
    item_id: int,
    current_user: dict = Depends(get_current_user)
):
    verify_cart_owner(cart_id, current_user)

    result = remove_from_cart(cart_id, item_id)

    if result is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid cart or cart item."
        )

    return {
        "message": "Product removed from cart successfully.",
        "cart": get_cart(cart_id)
    }


# GENERAL AI CHAT

@app.post("/chat")
def chat(message: str):

    if not message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    answer = get_ai_response(message.strip())

    return {
        "user_message": message,
        "ai_response": answer
    }


# CONVERSATIONAL CART ASSISTANT

@app.post("/carts/{cart_id}/chat")
def conversational_order(
    cart_id: int,
    request: OrderMessageRequest,
    current_user: dict = Depends(get_current_user)
):
    verify_cart_owner(cart_id, current_user)

    message = request.message.strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    cart = get_cart(cart_id)

    if cart["status"] != "active":
        raise HTTPException(
            status_code=400,
            detail="This cart is not active."
        )

    try:
        command = understand_cart_action(message)

    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        )

    if not isinstance(command, dict):
        raise HTTPException(
            status_code=503,
            detail="Invalid AI response."
        )

    action = command.get("action")

    if action == "show":
        return {
            "message": "Here is your current cart.",
            "cart": get_cart(cart_id)
        }

    if action == "clarify":
        return {
            "message": command.get(
                "message",
                "Could you clarify what you would like to do?"
            ),
            "cart": get_cart(cart_id)
        }

    if action == "other":
        answer = get_ai_response(message)

        return {
            "message": answer,
            "cart": get_cart(cart_id)
        }

    if action == "add":

        try:
            order = extract_order_items(message)

        except RuntimeError as error:
            raise HTTPException(
                status_code=503,
                detail=str(error)
            )

        if not isinstance(order, dict):
            raise HTTPException(
                status_code=503,
                detail="Invalid order extraction response."
            )

        if order.get("needs_clarification"):
            return {
                "message": order.get(
                    "message",
                    "Please clarify which products you want."
                ),
                "cart": get_cart(cart_id)
            }

        items = order.get("items", [])

        if not isinstance(items, list) or not items:
            return {
                "message": "I couldn't identify any products to add.",
                "cart": get_cart(cart_id)
            }

        if len(items) > 10:
            raise HTTPException(
                status_code=400,
                detail="Too many different products in one request."
            )

        connection = get_connection()

        try:
            for item in items:

                if not isinstance(item, dict):
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid product information."
                    )

                product_id = item.get("product_id")
                quantity = item.get("quantity")
                customization = item.get("customization")

                if (
                    type(product_id) is not int
                    or type(quantity) is not int
                    or product_id <= 0
                    or quantity <= 0
                    or quantity > 20
                    or (
                        customization is not None
                        and not isinstance(customization, str)
                    )
                    or (
                        isinstance(customization, str)
                        and len(customization) > 200
                    )
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid product, quantity, or customization."
                    )

                product = connection.execute(
                    """
                    SELECT id, is_available
                    FROM products
                    WHERE id = ?
                    """,
                    (product_id,)
                ).fetchone()

                if product is None or not product["is_available"]:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Product ID {product_id} is unavailable."
                    )

        finally:
            connection.close()

        for item in items:

            result = add_to_cart(
                cart_id,
                item["product_id"],
                item["quantity"],
                item.get("customization")
            )

            if result is None:
                raise HTTPException(
                    status_code=400,
                    detail="Could not add product to cart."
                )

        return {
            "message": "Your requested products have been added to the cart.",
            "added_items": items,
            "cart": get_cart(cart_id)
        }

    if action in {"update", "remove"}:

        product_id = command.get("product_id")
        customization = command.get("customization")

        if (
            type(product_id) is not int
            or product_id <= 0
        ):
            return {
                "message": "I couldn't identify the product. Please specify its name.",
                "cart": get_cart(cart_id)
            }

        if (
            customization is not None
            and not isinstance(customization, str)
        ):
            raise HTTPException(
                status_code=400,
                detail="Invalid customization."
            )

        current_cart = get_cart(cart_id)
        cart_items = current_cart.get("items", [])

        matching_items = [
            item for item in cart_items
            if item.get("product_id") == product_id
        ]

        if customization is not None:
            matching_items = [
                item for item in matching_items
                if item.get("customization") == customization
            ]

        if not matching_items:
            return {
                "message": "That product was not found in your cart.",
                "cart": current_cart
            }

        if len(matching_items) > 1:
            return {
                "message": (
                    "You have multiple versions of that product in your cart. "
                    "Please specify the customization you want to change."
                ),
                "cart": current_cart
            }

        cart_item = matching_items[0]
        item_id = cart_item.get("item_id")

        if type(item_id) is not int:
            raise HTTPException(
                status_code=500,
                detail="Could not identify the cart item."
            )

        if action == "update":

            quantity = command.get("quantity")

            if (
                type(quantity) is not int
                or quantity <= 0
                or quantity > 100
            ):
                return {
                    "message": "Please specify a quantity between 1 and 100.",
                    "cart": current_cart
                }

            result = update_cart_item(
                cart_id,
                item_id,
                quantity
            )

            if result is None:
                raise HTTPException(
                    status_code=400,
                    detail="Could not update the cart item."
                )

            return {
                "message": "Cart item quantity updated successfully.",
                "cart": get_cart(cart_id)
            }

        if action == "remove":

            result = remove_from_cart(
                cart_id,
                item_id
            )

            if result is None:
                raise HTTPException(
                    status_code=400,
                    detail="Could not remove the cart item."
                )

            return {
                "message": "Product removed from your cart successfully.",
                "cart": get_cart(cart_id)
            }

    return {
        "message": "I couldn't understand that request. Please try again.",
        "cart": get_cart(cart_id)
    }


# CHECKOUT API

@app.post("/carts/{cart_id}/checkout")
def checkout(
    cart_id: int,
    current_user: dict = Depends(get_current_user)
):
    verify_cart_owner(cart_id, current_user)

    try:
        result = checkout_cart(cart_id)

        return {
            "message": "Your order has been placed successfully!",
            "order": result["order"],
            "items": result["items"]
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        print("CHECKOUT ERROR:", repr(error))

        raise HTTPException(
            status_code=500,
            detail="Checkout failed. Please try again."
        )


# ORDER DETAILS API

@app.get("/orders/{order_id}")
def order_details(
    order_id: int,
    current_user: dict = Depends(get_current_user)
):
    verify_order_owner(order_id, current_user)

    return get_order(order_id)


# CUSTOMER ORDER HISTORY API

@app.get("/customers/{customer_id}/orders")
def customer_order_history(
    customer_id: int,
    current_user: dict = Depends(get_current_user)
):
    if (
        customer_id != current_user["id"]
        and current_user["role"] != "admin"
    ):
        raise HTTPException(
            status_code=403,
            detail="You cannot access this customer's orders."
        )

    orders = get_customer_orders(customer_id)

    if orders is None:
        raise HTTPException(
            status_code=404,
            detail="Customer not found."
        )

    return {
        "customer_id": customer_id,
        "orders": orders
    }


# UPDATE ORDER STATUS API - ADMIN ONLY

@app.patch("/orders/{order_id}/status")
def change_order_status(
    order_id: int,
    request: OrderStatusRequest,
    admin: dict = Depends(get_admin_user)
):
    try:
        updated_order = update_order_status(
            order_id,
            request.status.strip().lower()
        )

        return {
            "message": "Order status updated successfully.",
            "order": updated_order
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        print("ORDER STATUS ERROR:", repr(error))

        raise HTTPException(
            status_code=500,
            detail="Could not update order status."
        )

