"""Initial normalized schema for Zynovate FoodWise AI.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-19 17:20:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("name IN ('ADMIN', 'STORE_MANAGER', 'STAFF', 'DONATION_PARTNER')", name="ck_roles_valid_name"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_roles_name", "roles", ["name"], unique=True)

    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_categories_name", "categories", ["name"], unique=True)
    op.create_index("ix_categories_slug", "categories", ["slug"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("notification_opt_in", sa.Boolean(), nullable=False),
        sa.Column("telegram_chat_id", sa.String(length=64), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role_id", "users", ["role_id"])
    op.create_index("ix_users_role_active", "users", ["role_id", "is_active"])

    op.create_table(
        "revoked_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("jti"),
    )
    op.create_index("ix_revoked_tokens_jti", "revoked_tokens", ["jti"], unique=True)
    op.create_index("ix_revoked_tokens_user_id", "revoked_tokens", ["user_id"])
    op.create_index("ix_revoked_tokens_expires_at", "revoked_tokens", ["expires_at"])

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("original_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("min_selling_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("max_discount_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("storage_info", sa.String(length=255), nullable=True),
        sa.Column("default_safe_cutoff_minutes", sa.Integer(), nullable=False),
        sa.Column("low_stock_threshold", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("is_recalled", sa.Boolean(), nullable=False),
        sa.Column("recall_reason", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("original_price > 0", name="ck_products_original_price_positive"),
        sa.CheckConstraint("min_selling_price >= 0", name="ck_products_min_price_non_negative"),
        sa.CheckConstraint("min_selling_price <= original_price", name="ck_products_min_price_lte_original"),
        sa.CheckConstraint("max_discount_percent >= 0 AND max_discount_percent <= 100", name="ck_products_max_discount_range"),
        sa.CheckConstraint("default_safe_cutoff_minutes >= 0", name="ck_products_cutoff_non_negative"),
        sa.CheckConstraint("low_stock_threshold >= 0", name="ck_products_low_stock_non_negative"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sku"),
    )
    op.create_index("ix_products_name", "products", ["name"])
    op.create_index("ix_products_sku", "products", ["sku"], unique=True)
    op.create_index("ix_products_category_id", "products", ["category_id"])
    op.create_index("ix_products_category_active", "products", ["category_id", "is_active"])

    op.create_table(
        "inventory",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("total_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("available_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("reserved_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("low_stock_threshold", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("total_quantity >= 0", name="ck_inventory_total_non_negative"),
        sa.CheckConstraint("available_quantity >= 0", name="ck_inventory_available_non_negative"),
        sa.CheckConstraint("reserved_quantity >= 0", name="ck_inventory_reserved_non_negative"),
        sa.CheckConstraint("available_quantity + reserved_quantity <= total_quantity", name="ck_inventory_sum_valid"),
        sa.CheckConstraint("low_stock_threshold >= 0", name="ck_inventory_threshold_non_negative"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id"),
    )
    op.create_index("ix_inventory_product_id", "inventory", ["product_id"], unique=True)

    op.create_table(
        "batches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("batch_code", sa.String(length=80), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("initial_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("remaining_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("original_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("current_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("manufactured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("safe_selling_cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_safety_verified", sa.Boolean(), nullable=False),
        sa.Column("verified_by_id", sa.Integer(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_recalled", sa.Boolean(), nullable=False),
        sa.Column("is_unsafe", sa.Boolean(), nullable=False),
        sa.Column("safety_notes", sa.Text(), nullable=True),
        sa.Column("storage_location", sa.String(length=120), nullable=True),
        sa.Column("markdown_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_cutoff_alert_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_expiry_alert_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("initial_quantity > 0", name="ck_batches_initial_qty_positive"),
        sa.CheckConstraint("remaining_quantity >= 0", name="ck_batches_remaining_qty_non_negative"),
        sa.CheckConstraint("remaining_quantity <= initial_quantity", name="ck_batches_remaining_lte_initial"),
        sa.CheckConstraint("original_price > 0", name="ck_batches_original_price_positive"),
        sa.CheckConstraint("current_price >= 0", name="ck_batches_current_price_non_negative"),
        sa.CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_batches_unit_cost_non_negative"),
        sa.CheckConstraint("safe_selling_cutoff_at <= expires_at", name="ck_batches_cutoff_lte_expiry"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'NEAR_EXPIRY', 'MARKDOWN', 'CUTOFF_REACHED', 'EXPIRED', 'DEPLETED', 'RECALLED', 'UNSAFE')",
            name="ck_batches_valid_status",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_code"),
    )
    op.create_index("ix_batches_batch_code", "batches", ["batch_code"], unique=True)
    op.create_index("ix_batches_product_id", "batches", ["product_id"])
    op.create_index("ix_batches_expires_at", "batches", ["expires_at"])
    op.create_index("ix_batches_safe_selling_cutoff_at", "batches", ["safe_selling_cutoff_at"])
    op.create_index("ix_batches_product_status", "batches", ["product_id", "status"])
    op.create_index("ix_batches_expiry_cutoff", "batches", ["expires_at", "safe_selling_cutoff_at"])

    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=True),
        sa.Column("movement_type", sa.String(length=32), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("balance_after", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("reference_type", sa.String(length=50), nullable=True),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("performed_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "movement_type IN ('STOCK_IN', 'SALE', 'ADJUSTMENT', 'DONATION_HANDOVER', 'EXPIRED_DISCARD', 'RECALL_BLOCK')",
            name="ck_inventory_movements_type",
        ),
        sa.CheckConstraint("balance_after >= 0", name="ck_inventory_movements_balance_non_negative"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["performed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inventory_movements_product_id", "inventory_movements", ["product_id"])
    op.create_index("ix_inventory_movements_batch_id", "inventory_movements", ["batch_id"])
    op.create_index("ix_inv_movements_product_created", "inventory_movements", ["product_id", "created_at"])
    op.create_index("ix_inv_movements_batch_created", "inventory_movements", ["batch_id", "created_at"])

    op.create_table(
        "sales",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("sale_number", sa.String(length=64), nullable=False),
        sa.Column("cashier_id", sa.Integer(), nullable=True),
        sa.Column("customer_reference", sa.String(length=120), nullable=True),
        sa.Column("payment_method", sa.String(length=32), nullable=False),
        sa.Column("total_items", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("gross_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("markdown_revenue", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sold_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("total_items > 0", name="ck_sales_total_items_positive"),
        sa.CheckConstraint("gross_amount >= 0", name="ck_sales_gross_non_negative"),
        sa.CheckConstraint("discount_amount >= 0", name="ck_sales_discount_non_negative"),
        sa.CheckConstraint("total_amount >= 0", name="ck_sales_total_non_negative"),
        sa.CheckConstraint("markdown_revenue >= 0", name="ck_sales_markdown_rev_non_negative"),
        sa.ForeignKeyConstraint(["cashier_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sale_number"),
    )
    op.create_index("ix_sales_sale_number", "sales", ["sale_number"], unique=True)
    op.create_index("ix_sales_cashier_id", "sales", ["cashier_id"])
    op.create_index("ix_sales_sold_at", "sales", ["sold_at"])

    op.create_table(
        "sale_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("sale_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("original_unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("applied_unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount_percentage", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_markdown", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_sale_items_qty_positive"),
        sa.CheckConstraint("original_unit_price > 0", name="ck_sale_items_orig_price_positive"),
        sa.CheckConstraint("applied_unit_price >= 0", name="ck_sale_items_applied_price_non_negative"),
        sa.CheckConstraint("discount_percentage >= 0 AND discount_percentage <= 100", name="ck_sale_items_discount_range"),
        sa.CheckConstraint("line_total >= 0", name="ck_sale_items_line_total_non_negative"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_id"], ["sales.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sale_items_sale_id", "sale_items", ["sale_id"])
    op.create_index("ix_sale_items_product_id", "sale_items", ["product_id"])
    op.create_index("ix_sale_items_batch_id", "sale_items", ["batch_id"])
    op.create_index("ix_sale_items_product_created", "sale_items", ["product_id", "created_at"])
    op.create_index("ix_sale_items_batch_created", "sale_items", ["batch_id", "created_at"])

    op.create_table(
        "predictions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("predicted_demand", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("expected_surplus_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("prediction_horizon_hours", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        sa.Column("prediction_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_payload", sa.JSON(), nullable=False),
        sa.Column("raw_response", sa.JSON(), nullable=False),
        sa.Column("requested_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("predicted_demand >= 0", name="ck_predictions_demand_non_negative"),
        sa.CheckConstraint("expected_surplus_quantity >= 0", name="ck_predictions_surplus_non_negative"),
        sa.CheckConstraint("prediction_horizon_hours > 0", name="ck_predictions_horizon_positive"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_predictions_product_id", "predictions", ["product_id"])
    op.create_index("ix_predictions_batch_id", "predictions", ["batch_id"])
    op.create_index("ix_predictions_batch_ts", "predictions", ["batch_id", "prediction_timestamp"])

    op.create_table(
        "price_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("prediction_id", sa.Integer(), nullable=True),
        sa.Column("previous_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("recommended_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("approved_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("discount_percentage", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("expected_sales", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("expected_revenue", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("expected_remaining_stock", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("optimization_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("requested_by_id", sa.Integer(), nullable=True),
        sa.Column("approved_by_id", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handling_duration_seconds", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("previous_price >= 0", name="ck_price_history_prev_non_negative"),
        sa.CheckConstraint("recommended_price >= 0", name="ck_price_history_rec_non_negative"),
        sa.CheckConstraint("approved_price IS NULL OR approved_price >= 0", name="ck_price_history_app_non_negative"),
        sa.CheckConstraint("discount_percentage >= 0 AND discount_percentage <= 100", name="ck_price_history_discount_range"),
        sa.CheckConstraint(
            "status IN ('RECOMMENDED', 'APPROVED', 'REJECTED', 'AUTO_BLOCKED_SAFETY')",
            name="ck_price_history_valid_status",
        ),
        sa.ForeignKeyConstraint(["approved_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_price_history_product_id", "price_history", ["product_id"])
    op.create_index("ix_price_history_batch_id", "price_history", ["batch_id"])
    op.create_index("ix_price_history_prediction_id", "price_history", ["prediction_id"])
    op.create_index("ix_price_history_batch_created", "price_history", ["batch_id", "created_at"])
    op.create_index("ix_price_history_status", "price_history", ["status"])

    op.create_table(
        "surplus_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("prediction_id", sa.Integer(), nullable=True),
        sa.Column("recorded_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("predicted_demand", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("expected_surplus", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("sold_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("donated_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("discarded_quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("remaining_safe_hours", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("donation_eligible", sa.Boolean(), nullable=False),
        sa.Column("ineligibility_reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assessed_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("recorded_quantity >= 0", name="ck_surplus_recorded_non_negative"),
        sa.CheckConstraint("expected_surplus >= 0", name="ck_surplus_expected_non_negative"),
        sa.CheckConstraint("sold_quantity >= 0", name="ck_surplus_sold_non_negative"),
        sa.CheckConstraint("donated_quantity >= 0", name="ck_surplus_donated_non_negative"),
        sa.CheckConstraint("discarded_quantity >= 0", name="ck_surplus_discarded_non_negative"),
        sa.CheckConstraint(
            "status IN ('IDENTIFIED', 'MARKDOWN_ACTIVE', 'DONATION_ELIGIBLE', 'PARTIALLY_CLEARED', 'CLEARED', 'DISCARDED', 'BLOCKED_SAFETY')",
            name="ck_surplus_valid_status",
        ),
        sa.ForeignKeyConstraint(["assessed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_surplus_records_product_id", "surplus_records", ["product_id"])
    op.create_index("ix_surplus_records_batch_id", "surplus_records", ["batch_id"])
    op.create_index("ix_surplus_batch_assessed", "surplus_records", ["batch_id", "assessed_at"])
    op.create_index("ix_surplus_eligible_status", "surplus_records", ["donation_eligible", "status"])

    op.create_table(
        "donation_partners",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organization_name", sa.String(length=200), nullable=False),
        sa.Column("registration_number", sa.String(length=100), nullable=False),
        sa.Column("contact_person", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("telegram_chat_id", sa.String(length=64), nullable=True),
        sa.Column("notification_opt_in", sa.Boolean(), nullable=False),
        sa.Column("pickup_capacity_kg", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("verified_by_id", sa.Integer(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("pickup_capacity_kg IS NULL OR pickup_capacity_kg > 0", name="ck_partners_capacity_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("registration_number"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_donation_partners_org", "donation_partners", ["organization_name"])
    op.create_index("ix_donation_partners_reg", "donation_partners", ["registration_number"], unique=True)
    op.create_index("ix_donation_partners_email", "donation_partners", ["email"], unique=True)

    op.create_table(
        "donations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("donation_code", sa.String(length=64), nullable=False),
        sa.Column("surplus_record_id", sa.Integer(), nullable=True),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("partner_id", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("scheduled_pickup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handed_over_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("staff_verified_by_id", sa.Integer(), nullable=True),
        sa.Column("handover_notes", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_donations_qty_positive"),
        sa.CheckConstraint(
            "status IN ('AVAILABLE', 'REQUESTED', 'ACCEPTED', 'REJECTED', 'COLLECTED', 'HANDED_OVER', 'CANCELLED')",
            name="ck_donations_valid_status",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["partner_id"], ["donation_partners.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_verified_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["surplus_record_id"], ["surplus_records.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("donation_code"),
    )
    op.create_index("ix_donations_donation_code", "donations", ["donation_code"], unique=True)
    op.create_index("ix_donations_surplus_record_id", "donations", ["surplus_record_id"])
    op.create_index("ix_donations_product_id", "donations", ["product_id"])
    op.create_index("ix_donations_batch_id", "donations", ["batch_id"])
    op.create_index("ix_donations_partner_id", "donations", ["partner_id"])
    op.create_index("ix_donations_status_created", "donations", ["status", "created_at"])
    op.create_index("ix_donations_partner_status", "donations", ["partner_id", "status"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipient_user_id", sa.Integer(), nullable=True),
        sa.Column("recipient_partner_id", sa.Integer(), nullable=True),
        sa.Column("notification_type", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("external_message_id", sa.String(length=120), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "notification_type IN ('CUSTOMER_PROMO', 'NEAR_EXPIRY', 'SURPLUS_ALERT', 'DONATION_PARTNER_ALERT', 'DONATION_STATUS_UPDATE', 'SAFETY_ALERT')",
            name="ck_notifications_valid_type",
        ),
        sa.CheckConstraint("channel IN ('IN_APP', 'TELEGRAM', 'WEBSOCKET')", name="ck_notifications_valid_channel"),
        sa.CheckConstraint(
            "delivery_status IN ('PENDING', 'SENT', 'FAILED', 'SKIPPED_OPT_OUT', 'SKIPPED_DISABLED')",
            name="ck_notifications_valid_delivery_status",
        ),
        sa.ForeignKeyConstraint(["recipient_partner_id"], ["donation_partners.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_recipient_user_id", "notifications", ["recipient_user_id"])
    op.create_index("ix_notifications_recipient_partner_id", "notifications", ["recipient_partner_id"])
    op.create_index("ix_notifications_user_read", "notifications", ["recipient_user_id", "is_read"])
    op.create_index("ix_notifications_delivery_status", "notifications", ["delivery_status"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])
    op.create_index("ix_audit_logs_actor_created", "audit_logs", ["actor_id", "created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("donations")
    op.drop_table("donation_partners")
    op.drop_table("surplus_records")
    op.drop_table("price_history")
    op.drop_table("predictions")
    op.drop_table("sale_items")
    op.drop_table("sales")
    op.drop_table("inventory_movements")
    op.drop_table("batches")
    op.drop_table("inventory")
    op.drop_table("products")
    op.drop_table("revoked_tokens")
    op.drop_table("users")
    op.drop_table("categories")
    op.drop_table("roles")
