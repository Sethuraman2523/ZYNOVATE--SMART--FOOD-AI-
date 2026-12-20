def generate_customer_alert(
    product_name,
    stock,
    original_price,
    discounted_price,
    minutes_left,
    is_safe,
    is_verified
):

    if (
        stock > 0
        and 0 < minutes_left <= 120
        and 0 < discounted_price < original_price
        and is_safe
        and is_verified
    ):

        discount = (
            (original_price - discounted_price)
            / original_price
        ) * 100

        return (
            f"FLASH DEAL! {product_name}\n"
            f"Original Price: Rs.{original_price}\n"
            f"Offer Price: Rs.{discounted_price}\n"
            f"Discount: {discount:.2f}%\n"
            f"Available Stock: {stock}\n"
            f"Time Remaining: {minutes_left} minutes"
        )

    return None


def generate_ngo_alert(
    product_name,
    surplus,
    minutes_left,
    eligibility_status
):

    if (
        surplus > 0
        and 0 < minutes_left <= 90
        and eligibility_status == "ELIGIBLE"
    ):

        return (
            f"SURPLUS FOOD ALERT!\n"
            f"Product: {product_name}\n"
            f"Available Quantity: {surplus}\n"
            f"Time Remaining: {minutes_left} minutes\n"
            f"Please confirm collection availability."
        )

    return None


if __name__ == "__main__":

    customer_alert = generate_customer_alert(
        product_name="Bread",
        stock=50,
        original_price=60,
        discounted_price=30,
        minutes_left=80,
        is_safe=True,
        is_verified=True
    )

    ngo_alert = generate_ngo_alert(
        product_name="Bread",
        surplus=20,
        minutes_left=80,
        eligibility_status="ELIGIBLE"
    )

    print("CUSTOMER NOTIFICATION")
    print(customer_alert)

    print("\nNGO NOTIFICATION")
    print(ngo_alert)