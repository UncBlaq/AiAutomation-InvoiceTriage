from datetime import datetime, timedelta, timezone
import logging
import os

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from jose import JWTError, jwt
from pydantic import BaseModel

load_dotenv()

logger = logging.getLogger(__name__)

# Environment variables (fail fast if SECRET_KEY is missing in production)
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is not set in the environment or .env file.")

ALGORITHM = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

bearer_scheme = HTTPBearer(auto_error=False)


class TokenData(BaseModel):
    email: str
    role: str = "reviewer"


def create_access_token(
    subject: str,
    role: str = "reviewer",
    expires_delta: timedelta | None = None,
) -> str:
    """Create a short-lived signed JWT access token."""
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": subject,
        "role": role,
        "type": "access",
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(subject: str, role: str = "reviewer") -> str:
    """Create a longer-lived signed JWT refresh token."""
    expire = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": subject,
        "role": role,
        "type": "refresh",
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str, expected_type: str = "access") -> TokenData:
    """Decode and validate a JWT token, checking signature, expiry, and token type."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str | None = payload.get("sub")
        role: str = payload.get("role", "reviewer")
        token_type: str | None = payload.get("type")

        if email is None or token_type != expected_type:
            raise credentials_exception

        return TokenData(email=email, role=role)
    except JWTError as exc:
        logger.warning("JWT verification failed: %s", exc)
        raise credentials_exception from exc


def get_current_reviewer(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """FastAPI dependency that replaces the dev placeholder in invoice_router."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_data = verify_token(credentials.credentials, expected_type="access")
    return token_data.email


# ---------------------------------------------------------------------------
# URL-Safe Timed Tokens (for email verification, password reset, invite links)
# ---------------------------------------------------------------------------

serializer = URLSafeTimedSerializer(SECRET_KEY, salt="email-configuration")


def create_url_safe_token(data: dict) -> str:
    return serializer.dumps(data)


def decode_url_safe_token(token: str, max_age: int = 3600) -> dict | None:
    try:
        return serializer.loads(token, max_age=max_age)
    except (SignatureExpired, BadSignature) as exc:
        logger.warning("Invalid or expired URL-safe token: %s", exc)
        return None