import unittest
from unittest.mock import patch

from backend.services.surplus_engine import calculate_surplus
from backend.services.donation_eligibility import check_donation_eligibility
from backend.services.donation_partner import (
    DonationPartner,
    find_eligible_partners
)
from backend.services.donation_service import DonationRequest
from backend.services.notification_service import (
    generate_customer_alert,
    generate_ngo_alert
)
from backend.services.telegram_service import send_telegram_message


class TestDonationWorkflow(unittest.TestCase):

    def test_surplus(self):
        self.assertEqual(calculate_surplus(50, 30), 20)

    def test_no_surplus(self):
        self.assertEqual(calculate_surplus(20, 30), 0)

    def test_negative_stock(self):
        with self.assertRaises(ValueError):
            calculate_surplus(-10, 20)

    def test_eligible(self):
        result = check_donation_eligibility(
            20, 80, True, True, 45
        )
        self.assertEqual(result, "ELIGIBLE")

    def test_expired(self):
        result = check_donation_eligibility(
            20, 0, True, True, 45
        )
        self.assertEqual(result, "EXPIRED")

    def test_unsafe(self):
        result = check_donation_eligibility(
            20, 80, False, True, 45
        )
        self.assertEqual(result, "UNSAFE")

    def test_unverified(self):
        result = check_donation_eligibility(
            20, 80, True, False, 45
        )
        self.assertEqual(result, "VERIFICATION_REQUIRED")

    def test_insufficient_time(self):
        result = check_donation_eligibility(
            20, 30, True, True, 45
        )
        self.assertEqual(result, "INSUFFICIENT_TIME")

    def test_partner_matching(self):

        partners = [
            DonationPartner(
                1, "NGO A", "Chennai",
                ["Bakery"], True, True
            ),
            DonationPartner(
                2, "NGO B", "Chennai",
                ["Bakery"], True, False
            )
        ]

        result = find_eligible_partners(
            partners, "Bakery"
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].partner_id, 1)

    def test_donation_workflow(self):

        donation = DonationRequest(
            101, 201, 1, 20, 25
        )

        donation.accept(True)
        donation.collect(True)
        donation.handover(True, True)

        self.assertEqual(
            donation.status, "HANDED_OVER"
        )

    def test_invalid_transition(self):

        donation = DonationRequest(
            101, 201, 1, 20, 25
        )

        donation.collect(True)

        self.assertEqual(donation.status, "PENDING")

    def test_excess_donation(self):

        with self.assertRaises(ValueError):
            DonationRequest(101, 201, 1, 30, 25)

    def test_unconfirmed_handover(self):

        donation = DonationRequest(
            101, 201, 1, 20, 25
        )

        donation.accept(True)
        donation.collect(True)
        donation.handover(True, False)

        self.assertEqual(donation.status, "COLLECTED")

    def test_customer_notification(self):

        result = generate_customer_alert(
            "Bread", 50, 60, 30, 80, True, True
        )

        self.assertIsNotNone(result)

    def test_expired_customer_notification(self):

        result = generate_customer_alert(
            "Bread", 50, 60, 30, 0, True, True
        )

        self.assertIsNone(result)

    def test_ngo_notification(self):

        result = generate_ngo_alert(
            "Bread", 20, 80, "ELIGIBLE"
        )

        self.assertIsNotNone(result)

    def test_invalid_ngo_notification(self):

        result = generate_ngo_alert(
            "Bread", 20, 80, "UNSAFE"
        )

        self.assertIsNone(result)

    @patch.dict("os.environ", {}, clear=True)
    def test_telegram_fallback(self):

        result = send_telegram_message("Test alert")

        self.assertEqual(
            result["status"], "SIMULATED"
        )


if __name__ == "__main__":
    unittest.main()