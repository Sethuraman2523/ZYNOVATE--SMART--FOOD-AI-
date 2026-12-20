"""
Comprehensive unit tests for the Zynovate Dynamic Pricing and Food Safety Engine.

Run from the project root using either:
    python -m unittest dynamic_pricing/test_pricing.py -v
or:
    python -m dynamic_pricing.test_pricing
"""

import math
import unittest
from datetime import datetime, timedelta

from dynamic_pricing import (
    DEFAULT_SAFE_CUTOFF_HOURS,
    SAFETY_STATUS_EXPIRED,
    SAFETY_STATUS_SAFE,
    SAFETY_STATUS_UNSAFE,
    SELLING_STATUS_ALLOWED,
    SELLING_STATUS_BLOCKED,
    SELLING_STATUS_OUT_OF_STOCK,
    DemandIntegrationError,
    calculate_expected_surplus,
    calculate_time_until_safe_cutoff,
    evaluate_candidate_prices,
    format_recommendation_summary,
    generate_candidate_prices,
    get_demand_from_sample,
    get_demand_from_xgboost_api,
    get_predicted_demand,
    predict_demand_with_xgboost_model,
    recommend_price,
    validate_food_safety,
)


REQUIRED_OUTPUT_KEYS = [
    "product_name",
    "original_price",
    "recommended_selling_price",
    "discount_percentage",
    "available_stock",
    "predicted_demand",
    "expected_surplus_quantity",
    "remaining_expiry_time",
    "remaining_safe_selling_time",
    "remaining_safe_selling_hours",
    "safe_cutoff_datetime",
    "food_safety_status",
    "selling_status",
    "reason",
]


class TestDynamicPricingEngine(unittest.TestCase):
    """Test suite covering pricing optimization, safety gates, ML integration, and edge cases."""

    def setUp(self):
        # Fixed reference clock keeps every test 100% deterministic.
        self.now = datetime(2026, 12, 20, 12, 0, 0)
        self.safe_expiry = self.now + timedelta(hours=24)
        self.near_expiry_safe = self.now + timedelta(hours=8)
        self.unsafe_expiry = self.now + timedelta(hours=2)
        self.cutoff_boundary_expiry = self.now + timedelta(hours=DEFAULT_SAFE_CUTOFF_HOURS)
        self.expired_time = self.now - timedelta(hours=3)

    # ------------------------------------------------------------------
    # 1. Normal product tests
    # ------------------------------------------------------------------
    def test_normal_product_returns_all_required_fields(self):
        """A safe product with healthy demand returns full price and all 11 required fields."""
        result = recommend_price(
            product_name="Fresh Whole Milk 1L",
            original_price=60.0,
            cost_price=40.0,
            available_stock=50,
            predicted_demand=48,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
        )

        for key in REQUIRED_OUTPUT_KEYS:
            self.assertIn(key, result, "Missing required output key: {}".format(key))

        self.assertEqual(result["product_name"], "Fresh Whole Milk 1L")
        self.assertEqual(result["original_price"], 60.0)
        self.assertEqual(result["recommended_selling_price"], 60.0)
        self.assertEqual(result["discount_percentage"], 0.0)
        self.assertEqual(result["available_stock"], 50)
        self.assertEqual(result["predicted_demand"], 48)
        self.assertEqual(result["expected_surplus_quantity"], 2)
        self.assertEqual(result["food_safety_status"], SAFETY_STATUS_SAFE)
        self.assertEqual(result["selling_status"], SELLING_STATUS_ALLOWED)
        self.assertGreaterEqual(result["recommended_selling_price"], result["cost_price"])
        self.assertTrue(result["reason"])

    def test_safe_product_near_expiry_still_allowed(self):
        """A product outside the 4h safe cutoff (8h left) is SAFE and can still be priced."""
        result = recommend_price(
            product_name="Greek Yogurt Cup",
            original_price=80.0,
            cost_price=45.0,
            available_stock=40,
            predicted_demand=38,
            expiry_datetime=self.near_expiry_safe,
            current_time=self.now,
        )
        self.assertEqual(result["food_safety_status"], SAFETY_STATUS_SAFE)
        self.assertEqual(result["selling_status"], SELLING_STATUS_ALLOWED)
        self.assertIn("approaching expiry", result["reason"].lower())

    # ------------------------------------------------------------------
    # 2. Surplus inventory tests
    # ------------------------------------------------------------------
    def test_surplus_inventory_selects_revenue_optimal_discount(self):
        """When stock far exceeds demand, a discount is selected to boost revenue and reduce surplus."""
        result = recommend_price(
            product_name="Sourdough Bread Loaf",
            original_price=100.0,
            cost_price=50.0,
            available_stock=100,
            predicted_demand=50,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
        )

        # With elasticity 1.5, 10% discount lifts demand from 50 -> 57.5 (58 units)
        # Revenue at 10% = 58 * 90 = 5220.0, higher than 0% revenue = 50 * 100 = 5000.0.
        self.assertEqual(result["expected_surplus_quantity"], 50)
        self.assertEqual(result["discount_percentage"], 10.0)
        self.assertEqual(result["recommended_selling_price"], 90.0)
        self.assertEqual(result["expected_revenue"], 5220.0)
        self.assertLess(
            result["remaining_stock_after_pricing"],
            result["expected_surplus_quantity"],
        )
        self.assertEqual(result["selling_status"], SELLING_STATUS_ALLOWED)

    def test_candidate_evaluation_revenue_and_stock_bounds(self):
        """Expected sales never exceed available stock and remaining stock is never negative."""
        evaluated, rejected = evaluate_candidate_prices(
            original_price=100.0,
            cost_price=60.0,
            available_stock=60,
            predicted_demand=50,
        )
        self.assertTrue(len(evaluated) > 0)
        self.assertTrue(len(rejected) > 0)  # 45% and 50% are below cost price 60.0

        for cand in evaluated:
            self.assertGreaterEqual(cand["candidate_price"], 60.0)
            self.assertGreaterEqual(cand["expected_sales"], 0)
            self.assertLessEqual(cand["expected_sales"], 60)
            self.assertGreaterEqual(cand["remaining_stock"], 0)
            self.assertEqual(
                cand["expected_revenue"],
                round(cand["expected_sales"] * cand["candidate_price"], 2),
            )

    # ------------------------------------------------------------------
    # 3. Minimum price restriction tests
    # ------------------------------------------------------------------
    def test_minimum_price_blocks_candidates_below_cost(self):
        """No candidate price below cost_price is ever accepted or recommended."""
        valid, rejected = generate_candidate_prices(original_price=100.0, cost_price=92.0)
        valid_discounts = [c["discount_percentage"] for c in valid]
        rejected_discounts = [c["discount_percentage"] for c in rejected]

        self.assertEqual(valid_discounts, [0.0, 5.0])
        self.assertIn(10.0, rejected_discounts)
        self.assertIn(50.0, rejected_discounts)

        result = recommend_price(
            product_name="Artisan Cheese Block",
            original_price=100.0,
            cost_price=92.0,
            available_stock=100,
            predicted_demand=50,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
        )
        self.assertGreaterEqual(result["recommended_selling_price"], 92.0)
        self.assertEqual(result["discount_percentage"], 5.0)
        self.assertTrue(len(result["rejected_candidates"]) > 0)

    def test_original_price_equal_to_cost_allows_only_zero_discount(self):
        """When original price equals cost price, only 0% discount is valid."""
        result = recommend_price(
            product_name="Staple Rice Pack",
            original_price=50.0,
            cost_price=50.0,
            available_stock=80,
            predicted_demand=30,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
        )
        self.assertEqual(result["recommended_selling_price"], 50.0)
        self.assertEqual(result["discount_percentage"], 0.0)

    def test_all_candidates_below_cost_raises_value_error(self):
        """If custom discount list only produces prices below cost_price, raise ValueError."""
        with self.assertRaises(ValueError):
            recommend_price(
                product_name="Low Margin Item",
                original_price=100.0,
                cost_price=95.0,
                available_stock=50,
                predicted_demand=20,
                expiry_datetime=self.safe_expiry,
                current_time=self.now,
                discount_percentages=[10, 20, 30],
            )

    # ------------------------------------------------------------------
    # 4. Expired product tests
    # ------------------------------------------------------------------
    def test_expired_product_is_strictly_blocked(self):
        """Expired products are blocked even with huge demand and high potential revenue."""
        result = recommend_price(
            product_name="Ready-to-Eat Salad",
            original_price=150.0,
            cost_price=60.0,
            available_stock=20,
            predicted_demand=100,
            expiry_datetime=self.expired_time,
            current_time=self.now,
        )
        self.assertEqual(result["food_safety_status"], SAFETY_STATUS_EXPIRED)
        self.assertEqual(result["selling_status"], SELLING_STATUS_BLOCKED)
        self.assertIsNone(result["recommended_selling_price"])
        self.assertEqual(result["expected_revenue"], 0.0)
        self.assertEqual(result["evaluated_candidates"], [])
        self.assertIn("expired", result["reason"].lower())

    def test_product_at_exact_expiry_is_blocked(self):
        """A product expiring right at current_time (0s left) is treated as EXPIRED."""
        result = validate_food_safety(
            expiry_datetime=self.now,
            safe_cutoff_hours=4.0,
            current_time=self.now,
        )
        self.assertEqual(result["food_safety_status"], SAFETY_STATUS_EXPIRED)
        self.assertFalse(result["is_safe_to_sell"])

    # ------------------------------------------------------------------
    # 5. Unsafe product (safe cutoff) tests
    # ------------------------------------------------------------------
    def test_unsafe_product_within_cutoff_is_blocked(self):
        """Products within the safe selling cutoff must never be sold for revenue."""
        result = recommend_price(
            product_name="Fresh Paneer 200g",
            original_price=120.0,
            cost_price=70.0,
            available_stock=30,
            predicted_demand=50,
            expiry_datetime=self.unsafe_expiry,
            current_time=self.now,
            safe_cutoff_hours=4.0,
        )
        self.assertEqual(result["food_safety_status"], SAFETY_STATUS_UNSAFE)
        self.assertEqual(result["selling_status"], SELLING_STATUS_BLOCKED)
        self.assertIsNone(result["recommended_selling_price"])
        self.assertEqual(result["expected_revenue"], 0.0)
        self.assertIn("cutoff", result["reason"].lower())

    def test_product_at_exact_cutoff_boundary_is_blocked(self):
        """Products with remaining time equal to safe_cutoff_hours are safely blocked."""
        result = recommend_price(
            product_name="Fruit Smoothie Bottle",
            original_price=90.0,
            cost_price=40.0,
            available_stock=15,
            predicted_demand=10,
            expiry_datetime=self.cutoff_boundary_expiry,
            current_time=self.now,
            safe_cutoff_hours=4.0,
        )
        self.assertEqual(result["food_safety_status"], SAFETY_STATUS_UNSAFE)
        self.assertEqual(result["selling_status"], SELLING_STATUS_BLOCKED)
        self.assertIsNone(result["recommended_selling_price"])

    def test_time_until_safe_cutoff_calculation(self):
        """Explicitly verify safe_cutoff_datetime and remaining safe selling time."""
        # 24h until expiry with 4h cutoff -> 20h safe selling time remaining
        safe_info = calculate_time_until_safe_cutoff(
            expiry_datetime=self.safe_expiry,
            safe_cutoff_hours=4.0,
            current_time=self.now,
        )
        self.assertEqual(safe_info["remaining_hours"], 24.0)
        self.assertEqual(safe_info["remaining_safe_selling_hours"], 20.0)
        self.assertEqual(safe_info["remaining_safe_selling_time"], "20h")
        self.assertFalse(safe_info["is_past_safe_cutoff"])

        # Exactly at 4h cutoff -> 0h safe selling time remaining (blocked)
        boundary_info = calculate_time_until_safe_cutoff(
            expiry_datetime=self.cutoff_boundary_expiry,
            safe_cutoff_hours=4.0,
            current_time=self.now,
        )
        self.assertEqual(boundary_info["remaining_safe_selling_hours"], 0.0)
        self.assertIn("reached", boundary_info["remaining_safe_selling_time"].lower())
        self.assertTrue(boundary_info["is_past_safe_cutoff"])

        # 2h until expiry with 4h cutoff -> -2h (passed cutoff 2h ago)
        unsafe_info = calculate_time_until_safe_cutoff(
            expiry_datetime=self.unsafe_expiry,
            safe_cutoff_hours=4.0,
            current_time=self.now,
        )
        self.assertEqual(unsafe_info["remaining_safe_selling_hours"], -2.0)
        self.assertIn("passed", unsafe_info["remaining_safe_selling_time"].lower())
        self.assertTrue(unsafe_info["is_past_safe_cutoff"])

    # ------------------------------------------------------------------
    # 6. Invalid input tests
    # ------------------------------------------------------------------
    def test_invalid_inputs_raise_value_error(self):
        """Invalid prices, stock, names, demand, and expiry formats are rejected."""
        base = {
            "product_name": "Test Item",
            "original_price": 100.0,
            "cost_price": 60.0,
            "available_stock": 20,
            "predicted_demand": 15,
            "expiry_datetime": self.safe_expiry,
            "current_time": self.now,
        }

        invalid_cases = [
            {"product_name": "   "},
            {"original_price": 0},
            {"original_price": -50},
            {"original_price": math.nan},
            {"original_price": True},
            {"cost_price": -10},
            {"cost_price": math.inf},
            {"original_price": 40.0, "cost_price": 60.0},  # Below cost price
            {"available_stock": -5},
            {"available_stock": 10.5},  # Fractional stock
            {"available_stock": False},
            {"predicted_demand": -1},
            {"predicted_demand": math.nan},
            {"expiry_datetime": "not-a-date"},
            {"safe_cutoff_hours": -2},
            {"discount_percentages": [0, 120]},
            {"discount_percentages": [-5, 10]},
            {"discount_percentages": []},
            {"elasticity_factor": -1},
        ]

        for override in invalid_cases:
            kwargs = dict(base)
            kwargs.update(override)
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    recommend_price(**kwargs)

    # ------------------------------------------------------------------
    # 7. Zero stock test
    # ------------------------------------------------------------------
    def test_zero_stock_product(self):
        """Zero stock products return OUT_OF_STOCK with zero surplus and no recommendation error."""
        result = recommend_price(
            product_name="Fresh Orange Juice 500ml",
            original_price=75.0,
            cost_price=40.0,
            available_stock=0,
            predicted_demand=25,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
        )
        self.assertEqual(result["available_stock"], 0)
        self.assertEqual(result["expected_surplus_quantity"], 0)
        self.assertEqual(result["food_safety_status"], SAFETY_STATUS_SAFE)
        self.assertEqual(result["selling_status"], SELLING_STATUS_OUT_OF_STOCK)
        self.assertIsNone(result["recommended_selling_price"])
        self.assertIn("0", result["reason"])

    # ------------------------------------------------------------------
    # 8. Predictions greater than available stock
    # ------------------------------------------------------------------
    def test_predicted_demand_greater_than_stock(self):
        """Surplus is clamped to 0 (never negative) and full price is kept."""
        self.assertEqual(calculate_expected_surplus(available_stock=20, predicted_demand=65), 0)

        result = recommend_price(
            product_name="Organic Eggs (6 pack)",
            original_price=95.0,
            cost_price=55.0,
            available_stock=20,
            predicted_demand=65,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
        )
        self.assertEqual(result["expected_surplus_quantity"], 0)
        self.assertEqual(result["expected_sales"], 20)
        self.assertEqual(result["remaining_stock_after_pricing"], 0)
        self.assertEqual(result["discount_percentage"], 0.0)
        self.assertEqual(result["recommended_selling_price"], 95.0)
        self.assertEqual(result["expected_revenue"], 1900.0)
        self.assertEqual(result["selling_status"], SELLING_STATUS_ALLOWED)

    # ------------------------------------------------------------------
    # 9. ML demand integration tests (no random fallback)
    # ------------------------------------------------------------------
    def test_sample_demand_integration_is_deterministic(self):
        """Sample demand returns the exact provided value with no randomness."""
        info = get_demand_from_sample(33.5)
        self.assertEqual(info["predicted_demand"], 33.5)
        self.assertEqual(info["source"], "sample_input")

    def test_xgboost_api_integration_with_mock(self):
        """External XGBoost API adapter sends expected JSON and validates response."""
        captured = {}

        def fake_post(url, payload, timeout):
            captured["url"] = url
            captured["payload"] = payload
            captured["timeout"] = timeout
            return {"predicted_demand": 42, "model_version": "xgb-v2.1"}

        info = get_demand_from_xgboost_api(
            product_id="MILK-101",
            api_url="http://ml-service.local/predict",
            features={"day_of_week": 6, "temp_c": 29},
            http_post=fake_post,
        )
        self.assertEqual(captured["url"], "http://ml-service.local/predict")
        self.assertEqual(captured["payload"]["product_id"], "MILK-101")
        self.assertEqual(info["predicted_demand"], 42.0)
        self.assertEqual(info["source"], "xgboost_api")
        self.assertEqual(info["model_version"], "xgb-v2.1")

        # Also test full end-to-end recommend_price using mock XGBoost API
        result = recommend_price(
            product_name="Pasteurized Milk",
            original_price=100.0,
            cost_price=50.0,
            available_stock=80,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
            product_id="MILK-101",
            ml_api_url="http://ml-service.local/predict",
            ml_http_post=fake_post,
        )
        self.assertEqual(result["predicted_demand"], 42)
        self.assertEqual(result["demand_source"], "xgboost_api")

    def test_missing_demand_and_api_url_raises_error_no_random_fallback(self):
        """Engine must fail explicitly instead of generating random demand predictions."""
        with self.assertRaises(DemandIntegrationError):
            get_predicted_demand()

        with self.assertRaises(DemandIntegrationError):
            get_demand_from_xgboost_api(product_id="MILK-101", api_url=None)

    def test_invalid_xgboost_api_response_raises_error(self):
        """Malformed or negative ML API responses are rejected."""
        with self.assertRaises(DemandIntegrationError):
            get_demand_from_xgboost_api(
                product_id="MILK-101",
                api_url="http://ml-service.local/predict",
                http_post=lambda u, p, t: {"wrong_key": 10},
            )

        with self.assertRaises(DemandIntegrationError):
            get_demand_from_xgboost_api(
                product_id="MILK-101",
                api_url="http://ml-service.local/predict",
                http_post=lambda u, p, t: {"predicted_demand": -5},
            )

    def test_xgboost_model_object_adapter(self):
        """Direct Python model object adapter validates .predict() output."""
        class DummyXGBoostModel:
            version = "xgb-local-1.0"

            def predict(self, features):
                return [37.0]

        info = predict_demand_with_xgboost_model(DummyXGBoostModel(), [[1, 2, 3]])
        self.assertEqual(info["predicted_demand"], 37.0)
        self.assertEqual(info["source"], "xgboost_model_object")

    def test_xgboost_model_object_invalid_outputs_raise_error(self):
        """Empty or non-numeric model predictions raise DemandIntegrationError."""
        class EmptyModel:
            def predict(self, features):
                return []

        class BadModel:
            def predict(self, features):
                return ["not-a-number"]

        with self.assertRaises(DemandIntegrationError):
            predict_demand_with_xgboost_model(EmptyModel(), [[1]])

        with self.assertRaises(DemandIntegrationError):
            predict_demand_with_xgboost_model(BadModel(), [[1]])

    # ------------------------------------------------------------------
    # 10. Expiry format flexibility tests
    # ------------------------------------------------------------------
    def test_expiry_string_formats(self):
        """Expiry validator parses standard string, ISO 8601, UTC 'Z', and date-only strings."""
        now_str = "2026-12-20 12:00:00"
        self.assertEqual(
            validate_food_safety("2026-12-21 12:00:00", current_time=now_str)["food_safety_status"],
            SAFETY_STATUS_SAFE,
        )
        self.assertEqual(
            validate_food_safety("2026-12-21T12:00:00", current_time=now_str)["food_safety_status"],
            SAFETY_STATUS_SAFE,
        )
        self.assertEqual(
            validate_food_safety("2026-12-21T12:00:00Z", current_time="2026-12-20T12:00:00Z")["food_safety_status"],
            SAFETY_STATUS_SAFE,
        )
        self.assertEqual(
            validate_food_safety("2026-12-20", current_time=now_str)["food_safety_status"],
            SAFETY_STATUS_SAFE,
        )

    def test_summary_formatter_outputs_all_sections(self):
        """Formatted report includes all required output fields for easy inspection."""
        result = recommend_price(
            product_name="Sourdough Bread Loaf",
            original_price=100.0,
            cost_price=50.0,
            available_stock=100,
            predicted_demand=50,
            expiry_datetime=self.safe_expiry,
            current_time=self.now,
        )
        report = format_recommendation_summary(result)
        for label in [
            "Product Name",
            "Original Price",
            "Recommended Selling Price",
            "Discount Percentage",
            "Available Stock",
            "Predicted Demand",
            "Expected Surplus Quantity",
            "Remaining Expiry Time",
            "Food Safety Status",
            "Selling Status",
            "Reason",
        ]:
            self.assertIn(label, report)


def _print_demo_scenarios():
    """Print sample execution output across realistic scenarios."""
    now = datetime(2026, 12, 20, 12, 0, 0)
    scenarios = [
        (
            "1. SURPLUS INVENTORY (Discount Recommended)",
            dict(
                product_name="Sourdough Bread Loaf",
                original_price=100.0,
                cost_price=50.0,
                available_stock=100,
                predicted_demand=50,
                expiry_datetime=now + timedelta(hours=24),
                current_time=now,
            ),
        ),
        (
            "2. NORMAL PRODUCT (High Demand - Keep Full Price)",
            dict(
                product_name="Fresh Whole Milk 1L",
                original_price=60.0,
                cost_price=40.0,
                available_stock=50,
                predicted_demand=48,
                expiry_datetime=now + timedelta(hours=36),
                current_time=now,
            ),
        ),
        (
            "3. UNSAFE PRODUCT (Within 4h Safe Cutoff - Blocked)",
            dict(
                product_name="Fresh Paneer 200g",
                original_price=120.0,
                cost_price=70.0,
                available_stock=30,
                predicted_demand=50,
                expiry_datetime=now + timedelta(hours=2),
                current_time=now,
            ),
        ),
        (
            "4. EXPIRED PRODUCT (Strictly Blocked)",
            dict(
                product_name="Ready-to-Eat Salad",
                original_price=150.0,
                cost_price=60.0,
                available_stock=20,
                predicted_demand=100,
                expiry_datetime=now - timedelta(hours=3),
                current_time=now,
            ),
        ),
        (
            "5. ZERO STOCK PRODUCT",
            dict(
                product_name="Fresh Orange Juice 500ml",
                original_price=75.0,
                cost_price=40.0,
                available_stock=0,
                predicted_demand=25,
                expiry_datetime=now + timedelta(hours=18),
                current_time=now,
            ),
        ),
    ]

    print("=" * 72)
    print("ZYNOVATE DYNAMIC PRICING & FOOD SAFETY ENGINE - DEMO OUTPUT")
    print("=" * 72)
    for title, params in scenarios:
        print("\n--- {} ---".format(title))
        result = recommend_price(**params)
        print(format_recommendation_summary(result))
    print("\n" + "=" * 72)


if __name__ == "__main__":
    _print_demo_scenarios()
    unittest.main(verbosity=2)

