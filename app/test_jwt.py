

from app.auth import create_access_token
import jwt
import os

secret = os.getenv("BEAN_BLOOM_SECRET_KEY")

test_customer = {
    "id": 999,
    "name": "Test Customer",
    "email": "test@example.com",
    "role": "customer"
}

token = create_access_token(test_customer)

print("Token generated:", bool(token))

payload = jwt.decode(
    token,
    secret,
    algorithms=["HS256"]
)

print("Customer ID:", payload["sub"])
print("Role:", payload["role"])
print("Token expiration exists:", "exp" in payload)
