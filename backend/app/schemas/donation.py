"""Donation partner and donation workflow schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class PartnerCreate(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    registration_number: str = Field(min_length=2, max_length=100)
    contact_person: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=5, max_length=32)
    address: str = Field(min_length=5, max_length=500)
    telegram_chat_id: Optional[str] = Field(default=None, max_length=64)
    notification_opt_in: bool = True
    pickup_capacity_kg: Optional[Decimal] = Field(default=None, gt=0)
    user_id: Optional[int] = Field(default=None, gt=0)


class PartnerUpdate(BaseModel):
    organization_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    contact_person: Optional[str] = Field(default=None, min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, min_length=5, max_length=32)
    address: Optional[str] = Field(default=None, min_length=5, max_length=500)
    telegram_chat_id: Optional[str] = Field(default=None, max_length=64)
    notification_opt_in: Optional[bool] = None
    pickup_capacity_kg: Optional[Decimal] = Field(default=None, gt=0)
    is_active: Optional[bool] = None


class PartnerRead(BaseModel):
    id: int
    organization_name: str
    registration_number: str
    contact_person: str
    email: EmailStr
    phone: str
    address: str
    telegram_chat_id: Optional[str] = None
    notification_opt_in: bool
    pickup_capacity_kg: Optional[Decimal] = None
    user_id: Optional[int] = None
    is_verified: bool
    verified_by_id: Optional[int] = None
    verified_at: Optional[datetime] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DonationCreate(BaseModel):
    batch_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0)
    partner_id: Optional[int] = Field(default=None, gt=0)
    surplus_record_id: Optional[int] = Field(default=None, gt=0)
    scheduled_pickup_at: Optional[datetime] = None
    handover_notes: Optional[str] = Field(default=None, max_length=500)


class DonationRequestPartnerPayload(BaseModel):
    partner_id: int = Field(gt=0)
    scheduled_pickup_at: Optional[datetime] = None


class DonationSchedulePayload(BaseModel):
    scheduled_pickup_at: datetime


class DonationReasonPayload(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class DonationHandoverPayload(BaseModel):
    handover_notes: Optional[str] = Field(default=None, max_length=500)


class DonationRead(BaseModel):
    id: int
    donation_code: str
    surplus_record_id: Optional[int] = None
    product_id: int
    product_name: Optional[str] = None
    batch_id: int
    batch_code: Optional[str] = None
    partner_id: Optional[int] = None
    partner_name: Optional[str] = None
    quantity: Decimal
    status: str
    scheduled_pickup_at: Optional[datetime] = None
    requested_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    collected_at: Optional[datetime] = None
    handed_over_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None
    staff_verified_by_id: Optional[int] = None
    handover_notes: Optional[str] = None
    created_by_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
