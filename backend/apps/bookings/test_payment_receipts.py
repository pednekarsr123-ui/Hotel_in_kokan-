from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .models import Booking, Payment, PaymentReceipt
from .payment_utils import confirm_captured_payment


class PaymentReceiptTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="receiptcustomer",
            email="receiptcustomer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.owner = User.objects.create_user(
            username="receiptowner",
            email="receiptowner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_customer = User.objects.create_user(
            username="otherreceiptcustomer",
            email="otherreceiptcustomer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_owner = User.objects.create_user(
            username="otherreceiptowner",
            email="otherreceiptowner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.admin = User.objects.create_superuser(
            username="receiptadmin",
            email="receiptadmin@example.com",
            password="Strong-Test-Password-123!"
        )

        self.hotel = Hotel.objects.create(
            name="Receipt Test Hotel",
            slug="receipt-test-hotel",
            location="Konkan",
            description="Hotel created for receipt tests.",
            owner=self.owner
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Receipt Test Room",
            price_per_night=Decimal("2000.00"),
            max_guests=2,
            total_rooms=3,
            is_active=True
        )

        self.booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-01-10",
            check_out="2030-01-12",
            guests=2,
            room_count=1,
            total_amount=Decimal("4000.00"),
            advance_amount=Decimal("2000.00"),
            balance_amount=Decimal("2000.00"),
            status="awaiting_payment",
            hold_expires_at=timezone.now() + timedelta(minutes=30),
        )

        self.payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider="razorpay",
            provider_order_id="order_receipt_test_123",
            amount=Decimal("2000.00"),
            currency="INR",
            receipt="razorpay-order-receipt",
            status="created",
        )

        self.provider_data = {
            "id": "pay_receipt_test_123",
            "order_id": "order_receipt_test_123",
            "amount": 200000,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        }

        self.client = APIClient()

    def capture_payment(self):
        return confirm_captured_payment(
            self.payment,
            self.provider_data
        )

    def get_receipt(self, user):
        self.client.force_authenticate(user=user)

        return self.client.get(
            f"/api/payments/{self.payment.id}/receipt/"
        )

    def test_captured_payment_creates_receipt(self):
        payment = self.capture_payment()

        self.assertEqual(payment.status, "captured")

        receipt = PaymentReceipt.objects.get(payment=payment)

        self.assertTrue(receipt.receipt_number.startswith("HIK-"))
        self.assertEqual(
            receipt.snapshot["customer_email"],
            self.customer.email
        )
        self.assertEqual(
            receipt.snapshot["hotel_name"],
            self.hotel.name
        )
        self.assertEqual(
            receipt.snapshot["amount_paid"],
            "2000.00"
        )
        self.assertEqual(
            receipt.snapshot["booking_total"],
            "4000.00"
        )

    def test_repeated_confirmation_does_not_create_duplicate_receipts(self):
        self.capture_payment()
        self.capture_payment()

        self.assertEqual(
            PaymentReceipt.objects.filter(
                payment=self.payment
            ).count(),
            1
        )

    def test_late_payment_does_not_create_receipt(self):
        self.booking.hold_expires_at = (
            timezone.now() - timedelta(minutes=1)
        )

        self.booking.save(update_fields=["hold_expires_at"])

        payment = self.capture_payment()

        self.assertEqual(payment.status, "late_paid_review")

        self.assertFalse(
            PaymentReceipt.objects.filter(
                payment=payment
            ).exists()
        )

    def test_customer_can_download_own_pdf(self):
        self.capture_payment()

        response = self.get_receipt(self.customer)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/pdf"
        )
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertIn(
            b"attachment",
            response["Content-Disposition"].encode()
        )

    def test_hotel_owner_can_download_receipt_for_own_hotel(self):
        self.capture_payment()

        response = self.get_receipt(self.owner)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/pdf"
        )

    def test_other_customer_cannot_download_receipt(self):
        self.capture_payment()

        response = self.get_receipt(self.other_customer)

        self.assertEqual(response.status_code, 404)

    def test_other_hotel_owner_cannot_download_receipt(self):
        self.capture_payment()

        response = self.get_receipt(self.other_owner)

        self.assertEqual(response.status_code, 404)

    def test_admin_can_download_receipt(self):
        self.capture_payment()

        response = self.get_receipt(self.admin)

        self.assertEqual(response.status_code, 200)

    def test_uncaptured_payment_has_no_receipt_endpoint(self):
        response = self.get_receipt(self.customer)

        self.assertEqual(response.status_code, 404)
