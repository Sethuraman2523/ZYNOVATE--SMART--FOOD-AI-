import unittest

from predict_demand import predict_demand

from dynamic_pricing.pricing_engine import recommend_price

from backend.services.surplus_engine import calculate_surplus

from backend.services.donation_eligibility import (
    check_donation_eligibility
)


class TestSystemIntegration(unittest.TestCase):

    def test_ml_to_dynamic_pricing(self):

        product = {
            "product_id": "PROD-101",
            "product_category": "Bakery",
            "stock_quantity": 50,
            "selling_price": 60,
            "hour": 12,
            "day_of_week": "Sunday",
            "sales_last_1h": 5,
            "sales_last_24h": 35,
            "hours_to_expiry": 10
        }

        # Shyamala's actual ML model
        prediction = predict_demand(product)

        # Shamitha's pricing engine
        pricing = recommend_price(
            product_name="Bread",
            original_price=60,
            cost_price=25,
            available_stock=50,
            expiry_datetime="2026-12-20 22:00:00",
            current_time="2026-12-20 12:00:00",
            predicted_demand=prediction["predicted_demand"],
            demand_source="XGBoost"
        )

        self.assertEqual(pricing["selling_status"], "SELL")

        self.assertGreaterEqual(
            pricing["recommended_selling_price"], 25
        )

        self.assertEqual(
            pricing["expected_sales"]
            + pricing["remaining_stock_after_pricing"],
            50
        )

    def test_expired_product_blocked(self):

        pricing = recommend_price(
            product_name="Bread",
            original_price=60,
            cost_price=25,
            available_stock=50,
            expiry_datetime="2026-12-20 11:00:00",
            current_time="2026-12-20 12:00:00",
            predicted_demand=20
        )

        self.assertEqual(
            pricing["selling_status"],
            "DO_NOT_SELL"
        )

        self.assertIsNone(
            pricing["recommended_selling_price"]
        )

        donation_status = check_donation_eligibility(
            30, -60, True, True, 30
        )

        self.assertEqual(donation_status, "EXPIRED")

    def test_safe_selling_cutoff(self):

        pricing = recommend_price(
            product_name="Bread",
            original_price=60,
            cost_price=25,
            available_stock=50,
            expiry_datetime="2026-12-20 15:00:00",
            current_time="2026-12-20 12:00:00",
            predicted_demand=20
        )

        self.assertEqual(
            pricing["selling_status"],
            "DO_NOT_SELL"
        )

        self.assertEqual(pricing["expected_sales"], 0)

    def test_actual_remaining_stock(self):

        initial_stock = 50
        confirmed_sales = 30

        actual_remaining_stock = (
            initial_stock - confirmed_sales
        )

        surplus = calculate_surplus(
            actual_remaining_stock, 0
        )

        self.assertEqual(surplus, 20)

    def test_insufficient_collection_time(self):

        donation_status = check_donation_eligibility(
            20, 10, True, True, 30
        )

        self.assertEqual(
            donation_status,
            "INSUFFICIENT_TIME"
        )


if __name__ == "__main__":
    unittest.main()