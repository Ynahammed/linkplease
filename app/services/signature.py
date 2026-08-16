import hmac
import hashlib
from app.config import settings


def verify_signature(raw_body: bytes, signature_header: str | None, secret: str | None = None) -> bool:
    if not signature_header:
        return False
    
    secret_key = secret or settings.get_webhook_secret()
    if not secret_key:
        return False

    # Signature format: sha256=<hex_digest>
    parts = signature_header.split("=", 1)
    if len(parts) != 2 or parts[0].strip().lower() != "sha256":
        return False

    expected_hex = parts[1].strip().lower()
    computed_hex = hmac.new(
        secret_key.encode("utf-8"),
        raw_body,
        hashlib.sha256
    ).hexdigest().lower()

    return hmac.compare_digest(computed_hex, expected_hex)
