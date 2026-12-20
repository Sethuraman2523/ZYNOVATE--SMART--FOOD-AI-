"""
Configuration settings for the Zynovate Dynamic Pricing and Food Safety Engine.

Keep all tunable business rules and safety limits in this file so team members
can adjust thresholds without changing the core algorithm logic.
"""

# Discount percentages (%) evaluated as candidate selling prices.
# 0% represents selling at the original full price.
CANDIDATE_DISCOUNT_PERCENTAGES = [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50]

# Safe selling cutoff window (in hours) before product expiry.
# Products at or inside this window are blocked from sale for food safety.
DEFAULT_SAFE_CUTOFF_HOURS = 4.0

# Optional threshold (in hours) used for informational messaging only.
# Products between safe_cutoff_hours and near_expiry_hours are still SAFE to sell.
NEAR_EXPIRY_HOURS = 12.0

# Clearly documented price-elasticity assumption for estimating demand at a discount.
# Formula:
#     estimated_demand = baseline_predicted_demand * (1 + (discount_percent / 100) * PRICE_ELASTICITY_FACTOR)
# Example with PRICE_ELASTICITY_FACTOR = 1.5:
#     - 0% discount  -> 1.00x baseline demand
#     - 10% discount -> 1.15x baseline demand (+15%)
#     - 20% discount -> 1.30x baseline demand (+30%)
# Note: This is a transparent linear approximation until historical elasticity
# parameters are supplied by the ML/Analytics team.
PRICE_ELASTICITY_FACTOR = 1.5

# Number of decimal places for monetary values.
PRICE_DECIMAL_PLACES = 2

# Default datetime format used when formatting timestamps.
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# External XGBoost ML API settings (can be overridden by environment variable or argument).
ML_API_URL_ENV_VAR = "XGBOOST_DEMAND_API_URL"
ML_API_TIMEOUT_SECONDS = 5

# Standardized food safety statuses.
SAFETY_STATUS_SAFE = "SAFE"
SAFETY_STATUS_UNSAFE = "UNSAFE"
SAFETY_STATUS_EXPIRED = "EXPIRED"

# Standardized selling statuses.
SELLING_STATUS_ALLOWED = "SELL"
SELLING_STATUS_BLOCKED = "DO_NOT_SELL"
SELLING_STATUS_OUT_OF_STOCK = "OUT_OF_STOCK"

