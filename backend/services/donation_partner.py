class DonationPartner:

    def __init__(
        self,
        partner_id,
        name,
        location,
        categories,
        is_verified,
        is_available
    ):

        self.partner_id = partner_id
        self.name = name
        self.location = location
        self.categories = categories
        self.is_verified = is_verified
        self.is_available = is_available


def find_eligible_partners(partners, food_category):

    eligible_partners = []

    for partner in partners:

        if (
            partner.is_verified
            and partner.is_available
            and food_category.lower() in
            [category.lower() for category in partner.categories]
        ):

            eligible_partners.append(partner)

    return eligible_partners


if __name__ == "__main__":

    partners = [

        DonationPartner(
            1,
            "Demo Food Bank A",
            "Chennai",
            ["Bakery", "Prepared Food"],
            True,
            True
        ),

        DonationPartner(
            2,
            "Demo NGO B",
            "Chennai",
            ["Bakery", "Dairy"],
            True,
            False
        ),

        DonationPartner(
            3,
            "Demo Foundation C",
            "Ambattur",
            ["Bakery", "Produce"],
            True,
            True
        )

    ]

    eligible = find_eligible_partners(partners, "Bakery")

    print("Eligible Donation Partners:")

    for partner in eligible:

        print(partner.name, "-", partner.location)