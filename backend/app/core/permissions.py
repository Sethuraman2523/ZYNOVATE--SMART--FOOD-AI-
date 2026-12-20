"""Authentication and Role-Based Access Control (RBAC) FastAPI dependencies."""

from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.security import decode_access_token
from app.database.connection import get_db
from app.models.user import RevokedToken, RoleName, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict:
    """Validate Authorization Bearer token and ensure it has not been revoked."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    jti = payload.get("jti")
    revoked = db.scalar(select(RevokedToken.id).where(RevokedToken.jti == jti))
    if revoked is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been invalidated. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(
    payload: dict = Depends(get_current_token_payload),
    db: Session = Depends(get_db),
) -> User:
    """Load the active authenticated User with role metadata."""
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
        ) from exc

    user = db.scalar(
        select(User).options(joinedload(User.role)).where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )
    return user


def require_roles(*allowed_roles: RoleName) -> Callable:
    """Factory returning a dependency that enforces membership in allowed_roles."""
    allowed_values = {role.value for role in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.name not in allowed_values:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return current_user

    return _checker


# Commonly reused role guards
require_admin = require_roles(RoleName.ADMIN)
require_manager_or_admin = require_roles(RoleName.ADMIN, RoleName.STORE_MANAGER)
require_store_staff = require_roles(RoleName.ADMIN, RoleName.STORE_MANAGER, RoleName.STAFF)
require_donation_access = require_roles(
    RoleName.ADMIN,
    RoleName.STORE_MANAGER,
    RoleName.STAFF,
    RoleName.DONATION_PARTNER,
)


def get_client_ip(request: Request) -> str:
    """Extract client IP address safely."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_partner_for_user(db: Session, user: User):
    """Return the DonationPartner linked to a DONATION_PARTNER user, or None."""
    from app.models.partner import DonationPartner

    return db.scalar(select(DonationPartner).where(DonationPartner.user_id == user.id))


def assert_partner_owns_record(db: Session, user: User, target_partner_id: int | None) -> None:
    """Enforce object-level ownership when the caller holds DONATION_PARTNER role."""
    if user.role.name != RoleName.DONATION_PARTNER.value:
        return
    partner = get_partner_for_user(db, user)
    if partner is None or target_partner_id is None or partner.id != target_partner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access another partner's record.",
        )
