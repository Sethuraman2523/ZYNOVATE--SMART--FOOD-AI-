import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers.donations import router


app = FastAPI()
app.include_router(router, prefix="/api")

client = TestClient(app)


class TestMLDonationAPI(unittest.TestCase):

    def setUp(self):

        self.product = {
            "product_id": "PROD-101",
            "product_category": "Bakery",
            "stock_quantity": 50,
            "selling_price": 30,
            "hour": 18,
            "day_of_week": "Sunday",
            "sales_last_1h": 5,
            "sales_last_24h": 35,
            "hours_to_expiry": 8
        }

    def test_ml_donation_preview(self):

        response = client.post(
            "/api/donations/ml-preview",
            json=self.product
        )

        self.assertEqual(response.status_code, 200)

        result = response.json()

        self.assertEqual(
            result["prediction_source"],
            "XGBoost"
        )

        self.assertTrue(result["preview_only"])

        self.assertGreaterEqual(
            result["expected_surplus"],
            0
        )

    def test_invalid_stock(self):

        self.product["stock_quantity"] = -10

        response = client.post(
            "/api/donations/ml-preview",
            json=self.product
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()