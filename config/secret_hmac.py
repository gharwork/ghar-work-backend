from decouple import config

HMAC_SECRET = config("HMAC_SECRET", default=None)
if not HMAC_SECRET:
    raise ValueError("HMAC_SECRET environment variable is missing. It is required.")
if len(HMAC_SECRET) < 50:
    raise ValueError(
        f"HMAC_SECRET is too weak/short ({len(HMAC_SECRET)} characters). It must be at least 50 characters long."
    )