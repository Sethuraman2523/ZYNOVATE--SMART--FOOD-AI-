from .surplus_engine import calculate_surplus
from .donation_eligibility import check_donation_eligibility
from .donation_partner import DonationPartner, find_eligible_partners
from .donation_service import DonationRequest
from .notification_service import (
    generate_customer_alert,
    generate_ngo_alert
)


def run_clearance_workflow():

    product_name = "Bread"
    current_stock = 50
    predicted_demand = 30
    original_price = 60
    discounted_price = 30
    minutes_left = 80

    # 1. Calculate expected surplus

    surplus = calculate_surplus(
        current_stock,
        predicted_demand
    )

    print("Expected surplus:", surplus)

    # 2. Check donation eligibility

    eligibility = check_donation_eligibility(
        surplus,
        minutes_left,
        True,
        True,
        45
    )

    print("Eligibility:", eligibility)

    # 3. Generate customer offer

    customer_alert = generate_customer_alert(
        product_name,
        current_stock,
        original_price,
        discounted_price,
        minutes_left,
        True,
        True
    )

    if customer_alert:
        print("\nCustomer Alert:")
        print(customer_alert)

    # 4. Identify eligible NGO

    partners = [
        DonationPartner(
            1,
            "Demo Food Bank A",
            "Chennai",
            ["Bakery"],
            True,
            True
        )
    ]

    eligible_partners = find_eligible_partners(
        partners,
        "Bakery"
    )

    # 5. Generate NGO alert and create request

    ngo_alert = generate_ngo_alert(
        product_name,
        surplus,
        minutes_left,
        eligibility
    )

    if ngo_alert and eligible_partners:

        partner = eligible_partners[0]

        print("\nSelected NGO:", partner.name)
        print(ngo_alert)

        donation = DonationRequest(
            donation_id=101,
            product_id=201,
            partner_id=partner.partner_id,
            quantity=surplus,
            available_surplus=surplus
        )

        print("\nDonation Request Created:")
        donation.display()

        print("\nAwaiting NGO acceptance")

    else:

        print("Donation request not created")


if __name__ == "__main__":
    run_clearance_workflow()