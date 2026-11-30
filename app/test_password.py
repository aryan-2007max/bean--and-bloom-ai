
from app.auth_service import hash_password, verify_password

password = "TestPassword123!"
hashed = hash_password(password)

print("Hash generated:", bool(hashed))
print("Correct password:", verify_password(password, hashed))
print("Wrong password:", verify_password("WrongPassword123!", hashed))

try:
    hash_password("short")
    print("Minimum length enforced:", False)
except ValueError:
    print("Minimum length enforced:", True)
