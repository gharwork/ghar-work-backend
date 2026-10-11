import secrets

hmac_secret = secrets.token_hex(32)
print(hmac_secret)