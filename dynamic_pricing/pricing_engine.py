"""
Core Dynamic Pricing and Food Safety Engine for the Zynovate project.

Workflow:
1. Validate product inputs (name, original price, cost price, available stock).
2. Retrieve or validate predicted demand from demand_integration (no randomness).
3. Calculate expected surplus quantity (never negative).
4. Validate food safety using expiry_validator.
   - EXPIRED or UNSAFE products are strictly blocked (DO_NOT_SELL).
   - Food safety is NEVER overridden to increase revenue.
5. Check stock availability.
   - Zero-stock products are marked OUT_OF_STOCK.
6. Generate candidate prices across discount percentages.
   - Reject any candidate price below cost price (minimum price restriction).
7. Estimate expected sales, remaining stock, and revenue for each valid candidate
   using the clearly documented price-elasticity formula.
8. Select the most suitable price and return a structured, readable result.
"""

import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import (
    CANDIDATE_DISCOUNT_PERCENTAGES,
    DEFAULT_SAFE_CUTOFF_HOURS,
    ML_API_TIMEOUT_SECONDS,
    PRICE_DECIMAL_PLACES,
    PRICE_ELASTICITY_FACTOR,
    SELLING_STATUS_ALLOWED,
    SELLING_STATUS_BLOCKED,
    SELLING_STATUS_OUT_OF_STOCK,
)
from .demand_integration import get_predicted_demand
from .expiry_validator import DateTimeLike, validate_food_safety


def _is_valid_number(value: Any) -> bool:
    """Return True if value is a finite int/float (and not a bool)."""
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(float(value))


def _format_quantity(value: float):
    """Return an int when value is exact whole number, otherwise a 2-decimal float."""
    rounded = round(float(value), 2)
    if rounded.is_integer():
        return int(rounded)
    return rounded


def validate_pricing_inputs(
    product_name: Any,
    original_price: Any,
    cost_price: Any,
    available_stock: Any,
) -> Tuple[str, float, float, int]:
    """
    Validate core product inputs and reject invalid prices or stock values.
    """
    if not isinstance(product_name, str) or not product_name.strip():
        raise ValueError("product_name must be a non-empty string.")

    if not _is_valid_number(original_price) or float(original_price) <= 0:
        raise ValueError("original_price must be a finite number greater than 0.")

    if not _is_valid_number(cost_price) or float(cost_price) < 0:
        raise ValueError("cost_price must be a finite number greater than or equal to 0.")

    original_price_f = round(float(original_price), PRICE_DECIMAL_PLACES)
    cost_price_f = round(float(cost_price), PRICE_DECIMAL_PLACES)

    if original_price_f < cost_price_f:
        raise ValueError(
            "Invalid prices: original_price ({:.2f}) cannot be below cost_price ({:.2f}).".format(
                original_price_f, cost_price_f
            )
        )

    if isinstance(available_stock, bool) or not isinstance(available_stock, int):
        raise ValueError("available_stock must be a non-negative integer.")
    if available_stock < 0:
        raise ValueError("available_stock cannot be negative.")

    return product_name.strip(), original_price_f, cost_price_f, available_stock


def calculate_expected_surplus(available_stock: int, predicted_demand: float):
    """
    Calculate baseline expected surplus before applying any discount.

    Formula:
        expected_surplus = max(0, available_stock - predicted_demand)

    Never returns a negative value.
    """
    if isinstance(available_stock, bool) or not isinstance(available_stock, int) or available_stock < 0:
        raise ValueError("available_stock must be a non-negative integer.")
    if not _is_valid_number(predicted_demand) or float(predicted_demand) < 0:
        raise ValueError("predicted_demand must be a non-negative finite number.")

    surplus = max(0.0, float(available_stock) - float(predicted_demand))
    return _format_quantity(surplus)


def generate_candidate_prices(
    original_price: float,
    cost_price: float,
    discount_percentages: Optional[List[float]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Generate candidate selling prices from discount percentages and enforce
    the minimum price restriction (candidate_price >= cost_price).

    Returns:
        (valid_candidates, rejected_candidates)
    """
    discounts = (
        CANDIDATE_DISCOUNT_PERCENTAGES
        if discount_percentages is None
        else discount_percentages
    )
    if not discounts:
        raise ValueError("discount_percentages cannot be empty.")

    valid_candidates: List[Dict[str, Any]] = []
    rejected_candidates: List[Dict[str, Any]] = []

    for raw_discount in discounts:
        if not _is_valid_number(raw_discount):
            raise ValueError("Each discount percentage must be a finite number.")
        discount_pct = float(raw_discount)
        if discount_pct < 0 or discount_pct >= 100:
            raise ValueError(
                "Invalid discount percentage: {}. Must be >= 0 and < 100.".format(discount_pct)
            )

        candidate_price = round(
            original_price * (1.0 - discount_pct / 100.0),
            PRICE_DECIMAL_PLACES,
        )

        if candidate_price < cost_price:
            rejected_candidates.append(
                {
                    "discount_percentage": discount_pct,
                    "candidate_price": candidate_price,
                    "reason": (
                        "Rejected: candidate price {:.2f} is below cost price {:.2f}."
                    ).format(candidate_price, cost_price),
                }
            )
        else:
            valid_candidates.append(
                {
                    "discount_percentage": discount_pct,
                    "candidate_price": candidate_price,
                }
            )

    return valid_candidates, rejected_candidates


def evaluate_candidate_prices(
    original_price: float,
    cost_price: float,
    available_stock: int,
    predicted_demand: float,
    discount_percentages: Optional[List[float]] = None,
    elasticity_factor: float = PRICE_ELASTICITY_FACTOR,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Evaluate each valid candidate price by estimating expected sales, revenue,
    profit, and remaining stock.

    Clearly documented assumptions:
    1. Demand lift follows a linear price-elasticity model:
           estimated_demand = predicted_demand * (1 + (discount_pct / 100) * elasticity_factor)
    2. Expected sales cannot exceed available stock or be negative:
           expected_sales = min(available_stock, max(0, round(estimated_demand)))
    3. Remaining stock cannot be negative:
           remaining_stock = max(0, available_stock - expected_sales)
    4. Revenue is expected_sales * candidate_price.
    """
    if not _is_valid_number(elasticity_factor) or float(elasticity_factor) < 0:
        raise ValueError("elasticity_factor must be a non-negative finite number.")

    valid_candidates, rejected_candidates = generate_candidate_prices(
        original_price=original_price,
        cost_price=cost_price,
        discount_percentages=discount_percentages,
    )

    evaluated: List[Dict[str, Any]] = []
    for candidate in valid_candidates:
        discount_pct = candidate["discount_percentage"]
        price = candidate["candidate_price"]

        demand_multiplier = 1.0 + (discount_pct / 100.0) * float(elasticity_factor)
        estimated_demand = round(float(predicted_demand) * demand_multiplier, 9)
        expected_sales = min(available_stock, max(0, int(round(estimated_demand))))
        remaining_stock = max(0, available_stock - expected_sales)
        expected_revenue = round(expected_sales * price, PRICE_DECIMAL_PLACES)
        expected_profit = round(expected_sales * (price - cost_price), PRICE_DECIMAL_PLACES)

        evaluated.append(
            {
                "discount_percentage": discount_pct,
                "candidate_price": price,
                "demand_multiplier": round(demand_multiplier, 4),
                "estimated_demand": round(estimated_demand, 2),
                "expected_sales": expected_sales,
                "remaining_stock": remaining_stock,
                "expected_revenue": expected_revenue,
                "expected_profit": expected_profit,
            }
        )

    return evaluated, rejected_candidates


def select_best_candidate(evaluated_candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Select the best candidate price using deterministic ranking:
    1. Highest expected revenue
    2. Lowest remaining stock (reduces surplus / waste on revenue ties)
    3. Lowest discount percentage (preserves price/margin on full ties)
    """
    if not evaluated_candidates:
        raise ValueError(
            "No valid candidate prices satisfy the minimum price restriction (price >= cost_price)."
        )

    return max(
        evaluated_candidates,
        key=lambda c: (
            c["expected_revenue"],
            -c["remaining_stock"],
            -c["discount_percentage"],
        ),
    )


def _build_recommendation_reason(
    best: Dict[str, Any],
    available_stock: int,
    predicted_demand: float,
    expected_surplus,
    cost_price: float,
    rejected_count: int,
    safety_reason: str,
) -> str:
    """Create a clear, human-readable explanation for the recommended price."""
    parts = [safety_reason]

    if predicted_demand >= available_stock and available_stock > 0:
        parts.append(
            "Predicted demand ({}) meets or exceeds available stock ({}), "
            "so no discount is needed; selling at {:.2f} maximizes revenue ({:.2f}).".format(
                _format_quantity(predicted_demand),
                available_stock,
                best["candidate_price"],
                best["expected_revenue"],
            )
        )
    elif best["discount_percentage"] > 0:
        parts.append(
            "Baseline surplus of {} unit(s) detected (stock: {}, predicted demand: {}). "
            "Applying a {:.0f}% discount to {:.2f} maximizes expected revenue ({:.2f}) "
            "with estimated sales of {} unit(s) and {} remaining.".format(
                expected_surplus,
                available_stock,
                _format_quantity(predicted_demand),
                best["discount_percentage"],
                best["candidate_price"],
                best["expected_revenue"],
                best["expected_sales"],
                best["remaining_stock"],
            )
        )
    else:
        parts.append(
            "Baseline surplus is {} unit(s), but keeping the full price ({:.2f}) "
            "achieves the best expected revenue ({:.2f}) with {} unit(s) expected to sell.".format(
                expected_surplus,
                best["candidate_price"],
                best["expected_revenue"],
                best["expected_sales"],
            )
        )

    if rejected_count > 0:
        parts.append(
            "{} deeper discount candidate(s) were rejected to respect the minimum cost price ({:.2f}).".format(
                rejected_count, cost_price
            )
        )

    return " ".join(parts)


def recommend_price(
    product_name: str,
    original_price: float,
    cost_price: float,
    available_stock: int,
    expiry_datetime: DateTimeLike,
    predicted_demand: Optional[float] = None,
    current_time: Optional[DateTimeLike] = None,
    safe_cutoff_hours: float = DEFAULT_SAFE_CUTOFF_HOURS,
    discount_percentages: Optional[List[float]] = None,
    elasticity_factor: float = PRICE_ELASTICITY_FACTOR,
    product_id: Optional[str] = None,
    ml_api_url: Optional[str] = None,
    ml_features: Optional[Dict[str, Any]] = None,
    ml_timeout: int = ML_API_TIMEOUT_SECONDS,
    ml_http_post: Optional[Callable[[str, Dict[str, Any], int], Dict[str, Any]]] = None,
    demand_source: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Main entry point for the Dynamic Pricing and Food Safety Engine.

    Returns a JSON-serializable dictionary containing all required output fields:
    - product_name
    - original_price
    - recommended_selling_price
    - discount_percentage
    - available_stock
    - predicted_demand
    - expected_surplus_quantity
    - remaining_expiry_time
    - food_safety_status
    - selling_status
    - reason

    Additional helpful fields are also included for transparency and debugging:
    - cost_price
    - expected_sales
    - expected_revenue
    - expected_profit
    - remaining_stock_after_pricing
    - remaining_expiry_hours
    - safe_cutoff_hours
    - demand_source
    - evaluated_candidates
    - rejected_candidates
    """
    # Step 1: Validate core product pricing and stock inputs.
    clean_name, orig_price, min_cost_price, stock = validate_pricing_inputs(
        product_name=product_name,
        original_price=original_price,
        cost_price=cost_price,
        available_stock=available_stock,
    )

    # Step 2: Obtain validated demand prediction (explicit value or XGBoost API).
    demand_info = get_predicted_demand(
        predicted_demand=predicted_demand,
        product_id=product_id,
        api_url=ml_api_url,
        features=ml_features,
        timeout=ml_timeout,
        http_post=ml_http_post,
        demand_source=demand_source,
    )
    demand_val = demand_info["predicted_demand"]

    # Step 3: Calculate baseline expected surplus (clamped at 0).
    expected_surplus = calculate_expected_surplus(stock, demand_val)

    # Step 4: Validate food safety FIRST. Never override safety for revenue.
    safety = validate_food_safety(
        expiry_datetime=expiry_datetime,
        safe_cutoff_hours=safe_cutoff_hours,
        current_time=current_time,
    )

    if not safety["is_safe_to_sell"]:
        return {
            "product_name": clean_name,
            "original_price": orig_price,
            "cost_price": min_cost_price,
            "recommended_selling_price": None,
            "discount_percentage": 0.0,
            "available_stock": stock,
            "predicted_demand": _format_quantity(demand_val),
            "expected_surplus_quantity": expected_surplus,
            "expected_sales": 0,
            "expected_revenue": 0.0,
            "expected_profit": 0.0,
            "remaining_stock_after_pricing": stock,
            "remaining_expiry_time": safety["remaining_time"],
            "remaining_expiry_hours": safety["remaining_hours"],
            "safe_cutoff_datetime": safety["safe_cutoff_datetime"],
            "remaining_safe_selling_time": safety["remaining_safe_selling_time"],
            "remaining_safe_selling_hours": safety["remaining_safe_selling_hours"],
            "safe_cutoff_hours": safety["safe_cutoff_hours"],
            "food_safety_status": safety["food_safety_status"],
            "selling_status": SELLING_STATUS_BLOCKED,
            "demand_source": demand_info["source"],
            "reason": safety["safety_reason"],
            "evaluated_candidates": [],
            "rejected_candidates": [],
        }

    # Step 5: Handle zero available stock.
    if stock == 0:
        return {
            "product_name": clean_name,
            "original_price": orig_price,
            "cost_price": min_cost_price,
            "recommended_selling_price": None,
            "discount_percentage": 0.0,
            "available_stock": 0,
            "predicted_demand": _format_quantity(demand_val),
            "expected_surplus_quantity": 0,
            "expected_sales": 0,
            "expected_revenue": 0.0,
            "expected_profit": 0.0,
            "remaining_stock_after_pricing": 0,
            "remaining_expiry_time": safety["remaining_time"],
            "remaining_expiry_hours": safety["remaining_hours"],
            "safe_cutoff_datetime": safety["safe_cutoff_datetime"],
            "remaining_safe_selling_time": safety["remaining_safe_selling_time"],
            "remaining_safe_selling_hours": safety["remaining_safe_selling_hours"],
            "safe_cutoff_hours": safety["safe_cutoff_hours"],
            "food_safety_status": safety["food_safety_status"],
            "selling_status": SELLING_STATUS_OUT_OF_STOCK,
            "demand_source": demand_info["source"],
            "reason": (
                "{} However, available stock is 0, so no units are available to sell."
            ).format(safety["safety_reason"]),
            "evaluated_candidates": [],
            "rejected_candidates": [],
        }

    # Step 6 & 7: Evaluate candidate prices respecting minimum price = cost_price.
    evaluated, rejected = evaluate_candidate_prices(
        original_price=orig_price,
        cost_price=min_cost_price,
        available_stock=stock,
        predicted_demand=demand_val,
        discount_percentages=discount_percentages,
        elasticity_factor=elasticity_factor,
    )

    # Step 8: Pick the best candidate price.
    best = select_best_candidate(evaluated)

    reason = _build_recommendation_reason(
        best=best,
        available_stock=stock,
        predicted_demand=demand_val,
        expected_surplus=expected_surplus,
        cost_price=min_cost_price,
        rejected_count=len(rejected),
        safety_reason=safety["safety_reason"],
    )

    return {
        "product_name": clean_name,
        "original_price": orig_price,
        "cost_price": min_cost_price,
        "recommended_selling_price": best["candidate_price"],
        "discount_percentage": best["discount_percentage"],
        "available_stock": stock,
        "predicted_demand": _format_quantity(demand_val),
        "expected_surplus_quantity": expected_surplus,
        "expected_sales": best["expected_sales"],
        "expected_revenue": best["expected_revenue"],
        "expected_profit": best["expected_profit"],
        "remaining_stock_after_pricing": best["remaining_stock"],
        "remaining_expiry_time": safety["remaining_time"],
        "remaining_expiry_hours": safety["remaining_hours"],
        "safe_cutoff_datetime": safety["safe_cutoff_datetime"],
        "remaining_safe_selling_time": safety["remaining_safe_selling_time"],
        "remaining_safe_selling_hours": safety["remaining_safe_selling_hours"],
        "safe_cutoff_hours": safety["safe_cutoff_hours"],
        "food_safety_status": safety["food_safety_status"],
        "selling_status": SELLING_STATUS_ALLOWED,
        "demand_source": demand_info["source"],
        "reason": reason,
        "evaluated_candidates": evaluated,
        "rejected_candidates": rejected,
    }


def format_recommendation_summary(result: Dict[str, Any]) -> str:
    """
    Format a recommendation dictionary into a clean, readable console report.
    """
    price_display = (
        "{:.2f}".format(result["recommended_selling_price"])
        if result["recommended_selling_price"] is not None
        else "N/A (Not for sale)"
    )
    lines = [
        "Product Name              : {}".format(result["product_name"]),
        "Original Price            : {:.2f}".format(result["original_price"]),
        "Recommended Selling Price : {}".format(price_display),
        "Discount Percentage       : {:.0f}%".format(result["discount_percentage"]),
        "Available Stock           : {}".format(result["available_stock"]),
        "Predicted Demand          : {}".format(result["predicted_demand"]),
        "Expected Surplus Quantity : {}".format(result["expected_surplus_quantity"]),
        "Remaining Expiry Time     : {}".format(result["remaining_expiry_time"]),
        "Time Until Safe Cutoff    : {}".format(result["remaining_safe_selling_time"]),
        "Food Safety Status        : {}".format(result["food_safety_status"]),
        "Selling Status            : {}".format(result["selling_status"]),
        "Reason                    : {}".format(result["reason"]),
    ]
    return "\n".join(lines)
