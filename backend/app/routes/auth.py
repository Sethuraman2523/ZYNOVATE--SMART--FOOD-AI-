"""Authentication routes: register, login, logout (token revocation), and me."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.permissions import (
    get_client_ip,
    get_current_token_payload,
    get_current_user,
)
from app.core.rate_limit import limit_auth_requests
from app.core.security import create_access_token, hash_password, verify_password
from app.database.connection import get_db
from app.models.user import RevokedToken, Role, RoleName, User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserSummary
from app.schemas.common import MessageResponse
from app.services.audit_service import record_audit_log
from app.utils.datetime_utils import utc_now

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name,
        is_active=user.is_active,
        notification_opt_in=user.notification_opt_in,
        created_at=user.created_at,
    )


def _get_or_bootstrap_role(db: Session, role_name: RoleName) -> Role:
    role = db.scalar(select(Role).where(Role.name == role_name.value))
    if role is None:
        descriptions = {
            RoleName.ADMIN.value: "Full administrative access across the platform.",
            RoleName.STORE_MANAGER.value: "Manage products, pricing approvals, inventory, and surplus.",
            RoleName.STAFF.value: "Record sales, update stock, verify batches, and handle handovers.",
            RoleName.DONATION_PARTNER.value: "View eligible donations and manage acceptance/pickups.",
        }
        role = Role(name=role_name.value, description=descriptions.get(role_name.value))
        db.add(role)
        db.flush()
    return role


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_auth_requests)],
    summary="Register a new user account",
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    if payload.role in {RoleName.ADMIN, RoleName.STORE_MANAGER}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is not permitted for privileged roles.",
        )

    normalized_email = payload.email.lower().strip()
    existing = db.scalar(select(User.id).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = _get_or_bootstrap_role(db, payload.role)
    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        phone=payload.phone,
        role_id=role.id,
        is_active=True,
        notification_opt_in=payload.notification_opt_in,
        telegram_chat_id=payload.telegram_chat_id,
        last_login_at=utc_now(),
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db,
        actor_id=user.id,
        action="USER_REGISTERED",
        entity_type="USER",
        entity_id=user.id,
        details={"role": role.name},
        ip_address=get_client_ip(request),
    )
    db.commit()

    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user.id))
    token, _, expires_at = create_access_token(subject=user.id, role=user.role.name)
    return TokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=_to_user_summary(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(limit_auth_requests)],
    summary="Authenticate and obtain a JWT access token",
)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    normalized_email = payload.email.lower().strip()
    user = db.scalar(
        select(User).options(joinedload(User.role)).where(User.email == normalized_email)
    )
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    user.last_login_at = utc_now()
    record_audit_log(
        db,
        actor_id=user.id,
        action="USER_LOGIN",
        entity_type="USER",
        entity_id=user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()

    token, _, expires_at = create_access_token(subject=user.id, role=user.role.name)
    return TokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=_to_user_summary(user),
    )


@router.post("/logout", response_model=MessageResponse, summary="Invalidate current JWT token")
def logout(
    request: Request,
    payload: dict = Depends(get_current_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    jti = payload["jti"]
    exp_ts = payload["exp"]
    expires_at = datetime.fromtimestamp(exp_ts, tz=timezone.utc)

    db.add(
        RevokedToken(
            jti=jti,
            user_id=current_user.id,
            expires_at=expires_at,
            revoked_at=utc_now(),
        )
    )
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="USER_LOGOUT",
        entity_type="USER",
        entity_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return MessageResponse(message="Successfully logged out and invalidated token.")


@router.get("/me", response_model=UserSummary, summary="Get authenticated user profile")
def read_me(current_user: User = Depends(get_current_user)) -> UserSummary:
    return _to_user_summary(current_user)
