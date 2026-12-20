import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.routers.donations import router


app = FastAPI()
app.include_router(router, prefix="/api")

client = TestClient(app)


class TestDonationAPI(unittest.TestCase):

    def test_eligible_surplus(self):

        response = client.post(
            "/api/donations/preview",
            json={
                "product_name": "Bread",
                "current_stock": 50,
                "predicted_demand": 30,
                "minutes_left": 80,
                "is_safe": True,
                "is_verified": True,
                "minutes_required": 45
            }
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["expected_surplus"], 20)
        self.assertEqual(data["eligibility"], "ELIGIBLE")
        self.assertIsNotNone(data["ngo_alert"])


if __name__ == "__main__":
    unittest.main()