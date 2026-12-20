from datetime import datetime, timezone


class DonationRequest:

    def __init__(
        self,
        donation_id,
        product_id,
        partner_id,
        quantity,
        available_surplus
    ):

        if quantity <= 0:
            raise ValueError("Invalid donation quantity")

        if quantity > available_surplus:
            raise ValueError("Insufficient surplus stock")

        self.donation_id = donation_id
        self.product_id = product_id
        self.partner_id = partner_id
        self.quantity = quantity
        self.status = "PENDING"

        self.created_at = datetime.now(timezone.utc)
        self.accepted_at = None
        self.collected_at = None
        self.handed_over_at = None

    def accept(self, eligible):

        if self.status != "PENDING" or not eligible:
            return "Invalid acceptance"

        self.status = "ACCEPTED"
        self.accepted_at = datetime.now(timezone.utc)

        return "Donation accepted"

    def collect(self, eligible):

        if self.status != "ACCEPTED" or not eligible:
            return "Collection not permitted"

        self.status = "COLLECTED"
        self.collected_at = datetime.now(timezone.utc)

        return "Food collected"

    def handover(self, eligible, confirmed):

        if (
            self.status != "COLLECTED"
            or not eligible
            or not confirmed
        ):
            return "Handover not permitted"

        self.status = "HANDED_OVER"
        self.handed_over_at = datetime.now(timezone.utc)

        return "Donation completed"

    def reject(self):

        if self.status != "PENDING":
            return "Rejection not permitted"

        self.status = "REJECTED"

        return "Donation rejected"

    def display(self):

        print("Donation ID:", self.donation_id)
        print("Product ID:", self.product_id)
        print("Partner ID:", self.partner_id)
        print("Quantity:", self.quantity)
        print("Status:", self.status)


if __name__ == "__main__":

    donation = DonationRequest(
        donation_id=101,
        product_id=201,
        partner_id=1,
        quantity=20,
        available_surplus=25
    )

    donation.display()

    print(donation.accept(eligible=True))

    print(donation.collect(eligible=True))

    print(donation.handover(
        eligible=True,
        confirmed=True
    ))

    donation.display()