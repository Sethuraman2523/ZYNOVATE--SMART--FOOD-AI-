import json

from predict_demand import predict_demand
from backend.services.surplus_engine import calculate_surplus


def predict_surplus_for_planning(product_data):
    # Get actual prediction from the trained ML model
    prediction = predict_demand(product_data)

    current_stock = prediction["stock_quantity"]
    predicted_demand = prediction["predicted_demand"]

    # Calculate expected surplus for whole-unit products
    expected_surplus = calculate_surplus(
        current_stock,
        predicted_demand
    )

    return {
        "product_id": prediction["product_id"],
        "current_stock": current_stock,
        "predicted_demand": predicted_demand,
        "expected_surplus": expected_surplus,
        "prediction_horizon": prediction["prediction_horizon"],
        "prediction_source": "XGBoost",
        "status": "SURPLUS_EXPECTED" if expected_surplus > 0
                  else "NO_SURPLUS",
        "requires_donation_verification": True
    }


if __name__ == "__main__":

    sample_product = {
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

    result = predict_surplus_for_planning(sample_product)

    print("ML-POWERED SURPLUS IDENTIFICATION")
    print(json.dumps(result, indent=4))