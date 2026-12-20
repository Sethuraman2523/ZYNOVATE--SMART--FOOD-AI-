"""
Zynovate Dynamic Pricing and Food Safety Engine package.

Expose reusable public functions so other modules (e.g., FastAPI backend)
can import directly from `dynamic_pricing`.
"""

from .config import (
    CANDIDATE_DISCOUNT_PERCENTAGES,
    DEFAULT_SAFE_CUTOFF_HOURS,
    PRICE_ELASTICITY_FACTOR,
    SAFETY_STATUS_EXPIRED,
    SAFETY_STATUS_SAFE,
    SAFETY_STATUS_UNSAFE,
    SELLING_STATUS_ALLOWED,
    SELLING_STATUS_BLOCKED,
    SELLING_STATUS_OUT_OF_STOCK,
)
from .demand_integration import (
    DemandIntegrationError,
    get_demand_from_sample,
    get_demand_from_xgboost_api,
    get_predicted_demand,
    predict_demand_with_xgboost_model,
    validate_predicted_demand,
)
from .expiry_validator import (
    calculate_remaining_time,
    calculate_time_until_safe_cutoff,
    format_remaining_time,
    format_safe_selling_time,
    parse_expiry_datetime,
    validate_food_safety,
)
from .pricing_engine import (
    calculate_expected_surplus,
    evaluate_candidate_prices,
    format_recommendation_summary,
    generate_candidate_prices,
    recommend_price,
    select_best_candidate,
    validate_pricing_inputs,
)

__all__ = [
    "CANDIDATE_DISCOUNT_PERCENTAGES",
    "DEFAULT_SAFE_CUTOFF_HOURS",
    "PRICE_ELASTICITY_FACTOR",
    "SAFETY_STATUS_EXPIRED",
    "SAFETY_STATUS_SAFE",
    "SAFETY_STATUS_UNSAFE",
    "SELLING_STATUS_ALLOWED",
    "SELLING_STATUS_BLOCKED",
    "SELLING_STATUS_OUT_OF_STOCK",
    "DemandIntegrationError",
    "get_demand_from_sample",
    "get_demand_from_xgboost_api",
    "get_predicted_demand",
    "predict_demand_with_xgboost_model",
    "validate_predicted_demand",
    "calculate_remaining_time",
    "calculate_time_until_safe_cutoff",
    "format_remaining_time",
    "format_safe_selling_time",
    "parse_expiry_datetime",
    "validate_food_safety",
    "calculate_expected_surplus",
    "evaluate_candidate_prices",
    "format_recommendation_summary",
    "generate_candidate_prices",
    "recommend_price",
    "select_best_candidate",
    "validate_pricing_inputs",
]

