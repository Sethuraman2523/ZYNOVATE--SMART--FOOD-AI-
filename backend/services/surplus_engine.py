import math


def calculate_surplus(current_stock, predicted_demand):

    if current_stock < 0 or predicted_demand < 0:
        raise ValueError("Stock and demand cannot be negative")

    if not math.isfinite(predicted_demand):
        raise ValueError("Invalid demand prediction")

    predicted_demand = math.ceil(predicted_demand)

    surplus = max(0, current_stock - predicted_demand)

    return surplus


if __name__ == "__main__":

    current_stock = 50
    predicted_demand = 30

    surplus = calculate_surplus(
        current_stock,
        predicted_demand
    )

    print("Current stock:", current_stock)
    print("Predicted demand:", predicted_demand)
    print("Expected surplus:", surplus)