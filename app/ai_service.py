

import json
import requests

from app.database import get_connection


OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3:8b"

CHAT_OPTIONS = {
    "num_predict": 180,
    "temperature": 0.1,
    "num_ctx": 4096
}

STRUCTURED_OPTIONS = {
    "num_predict": 256,
    "temperature": 0.1,
    "num_ctx": 4096
}

KEEP_ALIVE = "30m"
REQUEST_TIMEOUT = 120


def get_menu_context():
    connection = get_connection()

    try:
        products = connection.execute(
            """
            SELECT
                p.id,
                p.name,
                p.description,
                c.name AS category,
                p.price_paise,
                p.is_available
            FROM products p
            LEFT JOIN categories c
                ON p.category_id = c.id
            ORDER BY c.name, p.name
            """
        ).fetchall()

        menu = []

        for product in products:
            description = product["description"] or ""
            price_paise = int(product["price_paise"] or 0)

            menu.append({
                "product_id": product["id"],
                "name": product["name"],
                "category": product["category"] or "Other",
                "description": description[:120],
                "price_rupees": round(price_paise / 100, 2),
                "available": bool(product["is_available"])
            })

        return menu

    finally:
        connection.close()


def format_menu_response(menu):
    categories = {}

    for product in menu:
        category = product["category"] or "Other"
        categories.setdefault(category, []).append(product)

    lines = [
        "Here is the complete Bean & Bloom menu:"
    ]

    for category, products in categories.items():
        lines.append("")
        lines.append(f"{category}:")

        for product in products:
            price = product["price_rupees"]
            price_text = f"₹{price:,.2f}"

            availability = (
                ""
                if product["available"]
                else " (Currently unavailable)"
            )

            lines.append(
                f"- {product['name']} — {price_text}{availability}"
            )

    return "\n".join(lines)


def is_menu_request(message):
    text = message.lower()

    keywords = [
        "show menu",
        "full menu",
        "complete menu",
        "all menu",
        "all items",
        "menu items",
        "list menu",
        "what is on the menu",
        "what's on the menu",
        "what do you have",
        "show me the menu"
    ]

    return any(keyword in text for keyword in keywords)


def get_ai_response(message: str) -> str:
    menu = get_menu_context()

    if is_menu_request(message):
        return format_menu_response(menu)

    system_prompt = f"""
You are Bean & Bloom Cafe's AI assistant.

Help customers browse the menu, understand products,
get recommendations and discuss orders.

IMPORTANT MENU AND PRICE RULES:

1. Use ONLY products in the supplied menu.
2. Use ONLY the exact price_rupees value supplied.
3. All prices are in Indian Rupees (INR).
4. price_rupees is ALREADY converted into rupees.
5. NEVER divide a price by 100.
6. NEVER invent, estimate or modify prices.
7. NEVER recommend unavailable products.
8. If a product is unavailable, say so clearly.
9. Never invent descriptions or ingredients.
10. Never claim an order has been placed unless
    the backend confirms it.
11. Keep responses concise and conversational.
12. Respect the exact database categories.

PRICE EXAMPLES:
- Chocolate Cake: 625.00 means ₹625.
- Burrata & Heirloom Tomato: 1250.00 means ₹1,250.
- Espresso: 325.00 means ₹325.

When recommending products, select only available
products from the supplied menu.

CAFE MENU:
{json.dumps(menu, ensure_ascii=False)}
"""

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": message
            }
        ],
        "stream": False,
        "think": False,
        "options": CHAT_OPTIONS,
        "keep_alive": KEEP_ALIVE
    }

    try:
        response = requests.post(
            OLLAMA_URL,
            json=payload,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        return data["message"]["content"].strip()

    except requests.RequestException as error:
        print("AI CONNECTION ERROR:", repr(error))

        return (
            "I'm having trouble connecting right now. "
            "Please try again."
        )

    except (KeyError, ValueError, TypeError) as error:
        print("AI RESPONSE ERROR:", repr(error))

        return (
            "I couldn't process that response. "
            "Please try again."
        )


def extract_order_items(message: str):
    menu = get_menu_context()

    system_prompt = f"""
You are an order-understanding system for Bean & Bloom Cafe.

Extract products and quantities from the customer's message.

Return ONLY valid JSON in this exact structure:

{{
    "items": [
        {{
            "product_id": 1,
            "quantity": 2,
            "customization": null
        }}
    ],
    "needs_clarification": false,
    "message": "Order understood."
}}

Rules:
1. Use only product IDs from the supplied menu.
2. Never invent product IDs.
3. Never include unavailable products.
4. Quantity must be a positive integer.
5. If a product is ambiguous or not found, set
   needs_clarification to true.
6. If the message is not an ordering request,
   return an empty items list.
7. Do not calculate prices.
8. Do not claim an order has been placed.
9. Preserve requested customizations as short text.
10. Do not interpret unrelated conversation as an order.

AVAILABLE MENU:
{json.dumps(menu, ensure_ascii=False)}
"""

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": message
            }
        ],
        "format": "json",
        "stream": False,
        "think": False,
        "options": STRUCTURED_OPTIONS,
        "keep_alive": KEEP_ALIVE
    }

    try:
        response = requests.post(
            OLLAMA_URL,
            json=payload,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        result = json.loads(
            data["message"]["content"]
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid order response")

        if not isinstance(result.get("items"), list):
            raise ValueError("Invalid items list")

        return result

    except Exception as error:
        print("ORDER EXTRACTION ERROR:", repr(error))

        raise RuntimeError(
            "Could not understand the order. Please try again."
        )


def understand_cart_action(message: str):
    menu = get_menu_context()

    system_prompt = f"""
You are the cart command understanding system
for Bean & Bloom Cafe.

Identify what the customer wants to do with their cart.

Return ONLY valid JSON in this structure:

{{
    "action": "add",
    "product_id": 1,
    "quantity": 2,
    "customization": null,
    "needs_clarification": false,
    "message": "Understood."
}}

Allowed actions:

1. add:
   Customer wants to add a product.

2. update:
   Customer wants to change an existing product quantity.
   Return the NEW desired quantity, not the difference.

3. remove:
   Customer wants to remove a product.

4. show:
   Customer wants to see their cart.

5. other:
   Customer is asking something unrelated to cart operations.

6. clarify:
   The requested action or product is ambiguous.

Rules:
- Use only product IDs from the available menu.
- Never invent product IDs.
- Never invent products.
- Never select unavailable products.
- Quantity must be a positive integer for add and update.
- For remove, quantity can be null.
- For show and other, product_id and quantity must be null.
- If the customer says "change quantity to two",
  return quantity 2.
- If the customer says "remove one",
  understand whether they mean reducing quantity
  or removing the entire product. If unclear, clarify.
- Do not calculate prices.
- Do not claim that an action was completed.
- Preserve customizations when supplied.
- If the product is ambiguous, use clarify.
- If the message is not a cart command, use other.

AVAILABLE MENU:
{json.dumps(menu, ensure_ascii=False)}
"""

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": message
            }
        ],
        "format": "json",
        "stream": False,
        "think": False,
        "options": STRUCTURED_OPTIONS,
        "keep_alive": KEEP_ALIVE
    }

    try:
        response = requests.post(
            OLLAMA_URL,
            json=payload,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        result = json.loads(
            data["message"]["content"]
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid cart action response")

        allowed_actions = {
            "add",
            "update",
            "remove",
            "show",
            "other",
            "clarify"
        }

        if result.get("action") not in allowed_actions:
            raise ValueError("Invalid cart action")

        return result

    except Exception as error:
        print("CART ACTION ERROR:", repr(error))

        raise RuntimeError(
            "Could not understand the cart request. Please try again."
        )
