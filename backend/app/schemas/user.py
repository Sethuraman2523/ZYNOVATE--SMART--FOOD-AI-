"""User management schemas (never expose hashed_password)."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from app.models.user import RoleName


class UserRead(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    phone: Optional[str] = None
    role: str
    is_active: bool
    notification_opt_in: bool
    telegram_chat_id: Optional[str] = None
    last_login_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=30)
    notification_opt_in: Optional[bool] = None
    telegram_chat_id: Optional[str] = Field(default=None, max_length=64)


class UserAdminUpdate(UserUpdate):
    role: Optional[RoleName] = None
    is_active: Optional[bool] = None


class RoleRead(BaseModel):
    id: int
    name: str
    description: Optional[str] = None

    model_config = {"from_attributes": True}
