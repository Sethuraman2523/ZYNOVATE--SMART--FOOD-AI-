import unittest
from unittest.mock import patch

from backend.services.ml_integration import (
    predict_surplus_for_planning
)


class TestMLIntegration(unittest.TestCase):

    @patch("backend.services.ml_integration.predict_demand")
    def test_surplus_prediction(self, mock_predict):

        mock_predict.return_value = {
            "product_id": "PROD-101",
            "stock_quantity": 50,
            "predicted_demand": 30,
            "prediction_horizon": "Next 6 hours"
        }

        result = predict_surplus_for_planning({})

        self.assertEqual(result["expected_surplus"], 20)
        self.assertEqual(result["status"], "SURPLUS_EXPECTED")

    @patch("backend.services.ml_integration.predict_demand")
    def test_no_surplus(self, mock_predict):

        mock_predict.return_value = {
            "product_id": "PROD-102",
            "stock_quantity": 20,
            "predicted_demand": 30,
            "prediction_horizon": "Next 6 hours"
        }

        result = predict_surplus_for_planning({})

        self.assertEqual(result["expected_surplus"], 0)
        self.assertEqual(result["status"], "NO_SURPLUS")

    @patch("backend.services.ml_integration.predict_demand")
    def test_donation_verification_required(self, mock_predict):

        mock_predict.return_value = {
            "product_id": "PROD-103",
            "stock_quantity": 50,
            "predicted_demand": 20,
            "prediction_horizon": "Next 6 hours"
        }

        result = predict_surplus_for_planning({})

        self.assertTrue(result["requires_donation_verification"])

    def test_actual_ml_model(self):

        product = {
            "product_id": "PROD-101",
            "product_category": "Bakery",
            "stock_quantity": 50,
            "selling_price": 30.0,
            "hour": 18,
            "day_of_week": "Sunday",
            "sales_last_1h": 5,
            "sales_last_24h": 35,
            "hours_to_expiry": 8.0
        }

        result = predict_surplus_for_planning(product)

        self.assertGreaterEqual(result["predicted_demand"], 0)
        self.assertGreaterEqual(result["expected_surplus"], 0)
        self.assertLessEqual(result["expected_surplus"], 50)
        self.assertEqual(result["prediction_source"], "XGBoost")


if __name__ == "__main__":
    unittest.main()