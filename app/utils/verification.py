import secrets
import hashlib


def generate_verification_token():
    return secrets.token_urlsafe(32)


def hash_verification_token(token: str):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()