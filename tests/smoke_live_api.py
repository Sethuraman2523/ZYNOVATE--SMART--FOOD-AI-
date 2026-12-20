import requests

BASE_URL = "http://127.0.0.1:8001"


def post_api(endpoint, payload):
    response = requests.post(
        BASE_URL + endpoint,
        json=payload,
        timeout=30
    )
    response.raise_for_status()
    return response.json()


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


# Test 1: ML prediction

prediction = post_api("/predict-demand", product)

print("\n[PASS] ML Prediction API")
print("Predicted demand:", prediction["predicted_demand"])


# Test 2: Dynamic pricing

pricing = post_api(
    "/api/v1/pricing/recommend",
    {
        "product_name": "Bread",
        "original_price": 60,
        "cost_price": 25,
        "available_stock": 50,
        "expiry_datetime": "2026-12-20 22:00:00",
        "current_time": "2026-12-20 12:00:00",
        "predicted_demand": prediction["predicted_demand"]
    }
)

assert pricing["selling_status"] == "SELL"
assert pricing["recommended_selling_price"] >= 25

print("\n[PASS] Dynamic Pricing API")
print("Recommended price:", pricing["recommended_selling_price"])


# Test 3: ML donation

ml_donation = post_api(
    "/api/donations/ml-preview",
    product
)

assert ml_donation["preview_only"]

print("\n[PASS] ML Donation API")
print("Expected surplus:", ml_donation["expected_surplus"])


# Test 4: Donation eligibility preview

donation = post_api(
    "/api/donations/preview",
    {
        "product_name": "Bread",
        "current_stock": 20,
        "predicted_demand": 0,
        "minutes_left": 80,
        "is_safe": True,
        "is_verified": True,
        "minutes_required": 30
    }
)

print("\n[PASS] Donation Preview API")
print(donation)

print("\nALL FOUR LIVE API CHECKS COMPLETED")