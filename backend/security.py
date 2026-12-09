"""Password hashing and signed HS256 JWTs."""
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from datetime import datetime, timedelta, timezone

import jwt


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1, dklen=64)
    return f"scrypt${salt}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        algorithm, salt, digest = stored.split("$")
        if algorithm != "scrypt" or len(bytes.fromhex(digest)) != 64:
            return False
        actual = hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1, dklen=64)
        return hmac.compare_digest(actual, bytes.fromhex(digest))
    except (ValueError, TypeError, OverflowError):
        return False


def persistent_jwt_secret(db_path: str) -> str:
    """Create a private signing key once beside the persistent SQLite database.

    The database and this file share the same Docker volume. Creating with
    O_EXCL prevents independent workers from generating different signing keys.
    An explicit JWT_SECRET remains an override for managed deployments.
    """
    key_file = Path(db_path).resolve().parent / ".jwt-signing-key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w", encoding="ascii") as handle:
            handle.write(secrets.token_urlsafe(48) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    secret = key_file.read_text(encoding="ascii").strip()
    if len(secret) < 32 or secret.startswith("REPLACE_WITH_"):
        raise RuntimeError("Persistent JWT signing key is missing or invalid")
    return secret


def make_license_key() -> str:
    b = secrets.token_hex(12).upper()
    return f"LGS-{b[:8]}-{b[8:16]}-{b[16:24]}"


def make_token(user_id: int, email: str, secret: str, generation: int = 0) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "email": email, "lab_generation": generation, "iat": now, "exp": now + timedelta(days=1)}, secret, algorithm="HS256")


def parse_token(token: str, secret: str, expected_generation: int = 0) -> int | None:
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"],
                            options={"require": ["sub", "exp", "lab_generation"]})
        if claims.get("lab_generation", 0) != expected_generation:
            return None
        value = claims["sub"]
        return int(value) if isinstance(value, str) and value.isdecimal() else None
    except (jwt.PyJWTError, ValueError, TypeError):
        return None
