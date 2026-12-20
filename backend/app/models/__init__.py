"""Aggregate import of all ORM models for Alembic metadata discovery."""

from app.models.audit_log import AuditLog
from app.models.batch import Batch, BatchStatus
from app.models.category import Category
from app.models.donation import Donation, DonationStatus
from app.models.inventory import Inventory, InventoryMovement, InventoryMovementType
from app.models.notification import (
    DeliveryStatus,
    Notification,
    NotificationChannel,
    NotificationType,
)
from app.models.partner import DonationPartner
from app.models.prediction import Prediction
from app.models.price_history import PriceChangeStatus, PriceHistory
from app.models.product import Product
from app.models.sale import Sale
from app.models.sale_item import SaleItem
from app.models.surplus import SurplusRecord, SurplusStatus
from app.models.user import RevokedToken, Role, RoleName, User

__all__ = [
    "AuditLog",
    "Batch",
    "BatchStatus",
    "Category",
    "DeliveryStatus",
    "Donation",
    "DonationPartner",
    "DonationStatus",
    "Inventory",
    "InventoryMovement",
    "InventoryMovementType",
    "Notification",
    "NotificationChannel",
    "NotificationType",
    "Prediction",
    "PriceChangeStatus",
    "PriceHistory",
    "Product",
    "RevokedToken",
    "Role",
    "RoleName",
    "Sale",
    "SaleItem",
    "SurplusRecord",
    "SurplusStatus",
    "User",
]
