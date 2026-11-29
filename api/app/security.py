from datetime import datetime, timedelta, timezone
import os

import jwt
from pwdlib import PasswordHash


password_hash = PasswordHash.recommended()


class JWTConfigurationError(RuntimeError):
    pass


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(user_id: int) -> str:
    secret = get_jwt_secret()
    expires_minutes = int(os.getenv("JWT_ACCESS_TOKEN_MINUTES", "30"))
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(minutes=expires_minutes),
        },
        secret,
        algorithm="HS256",
    )


def decode_access_token(token: str) -> int:
    payload = jwt.decode(token, get_jwt_secret(), algorithms=["HS256"])
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.isdigit():
        raise jwt.InvalidTokenError("Invalid token subject")
    return int(subject)


def get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret or len(secret) < 32:
        raise JWTConfigurationError(
            "JWT_SECRET_KEY debe configurarse con al menos 32 caracteres."
        )
    return secret
