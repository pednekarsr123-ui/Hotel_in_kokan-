from datetime import date, datetime, time, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from unittest.mock import patch
from django.urls import reverse
from rest_framework.test import APIClient
from apps.hotels.models import Hotel
from .models import HallProfile, HallSlot, HallBooking
from apps.bookings.models import Payment, PaymentReceipt
from apps.bookings.payment_utils import confirm_captured_payment

User = get_user_model()


class WeddingHallAccessAndBookingTests(TestCase):
    def setUp(self):
        self.rajgad_owner = User.objects.create_user(username="rajgad_owner", email="rajgad@example.test", password="test-password-123")
        self.konkan_owner = User.objects.create_user(username="konkan_owner", email="konkan@example.test", password="test-password-123")
        self.customer = User.objects.create_user(username="hall_customer", email="customer@example.test", password="test-password-123")
        self.rajgad = Hotel.objects.create(owner=self.rajgad_owner, name="Rajgad Resort", slug="rajgad-resort", location="Malewad", description="Test hotel")
        Hotel.objects.create(owner=self.konkan_owner, name="Konkan Kinara", slug="konkan-kinara-shiroda", location="Shiroda", description="Test hotel")
        self.hall = HallProfile.objects.create(hotel=self.rajgad, is_published=True, guest_capacity=250, rental_price=Decimal("0.00"))
        self.slot = HallSlot.objects.create(hall=self.hall, date=date.today() + timedelta(days=30), start_time=time(9, 0), end_time=time(17, 0))
        self.client = APIClient()

    def test_public_listing_does_not_publish_unpublished_hall(self):
        self.hall.is_published = False
        self.hall.save()
        response = self.client.get("/api/wedding-hall/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["published"])

    def test_only_rajgad_owner_can_manage_hall(self):
        self.client.force_authenticate(self.konkan_owner)
        response = self.client.get("/api/wedding-hall/owner/")
        self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.rajgad_owner)
        response = self.client.get("/api/wedding-hall/owner/")
        self.assertEqual(response.status_code, 200)

    def test_customer_can_request_available_hall_slot(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post("/api/wedding-hall/my-bookings/", {
            "slot": self.slot.pk, "event_type": "Wedding", "expected_guests": 120,
            "customer_notes": "Please call for details.",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(HallBooking.objects.get().status, HallBooking.Status.PENDING)

    def test_second_customer_cannot_reserve_same_slot(self):
        HallBooking.objects.create(hall=self.hall, slot=self.slot, customer=self.customer, event_type="Wedding", expected_guests=100)
        other = User.objects.create_user(username="another_customer", email="another@example.test", password="test-password-123")
        self.client.force_authenticate(other)
        response = self.client.post("/api/wedding-hall/my-bookings/", {
            "slot": self.slot.pk, "event_type": "Reception", "expected_guests": 100,
        }, format="json")
        self.assertEqual(response.status_code, 409)

    def test_guest_count_cannot_exceed_owner_capacity(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post("/api/wedding-hall/my-bookings/", {
            "slot": self.slot.pk, "event_type": "Wedding", "expected_guests": 300,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(HallBooking.objects.exists())


class WeddingHallPaymentWorkflowTests(TestCase):
    def setUp(self):
        self.rajgad_owner = User.objects.create_user(username="hall_payment_owner", email="hall-owner@example.test", password="test-password-123")
        self.customer = User.objects.create_user(username="hall_payment_customer", email="hall-payment-customer@example.test", password="test-password-123")
        self.rajgad = Hotel.objects.create(owner=self.rajgad_owner, name="Rajgad Resort", slug="rajgad-resort", location="Malewad", description="Test hotel")
        self.hall = HallProfile.objects.create(hotel=self.rajgad, is_published=True, guest_capacity=250, rental_price=Decimal("50000.00"))
        self.slot = HallSlot.objects.create(hall=self.hall, date=date.today() + timedelta(days=30), start_time=time(9, 0), end_time=time(17, 0))
        self.client = APIClient()

    def make_approved_booking(self):
        return HallBooking.objects.create(
            hall=self.hall,
            slot=self.slot,
            customer=self.customer,
            event_type="Wedding",
            expected_guests=120,
            status=HallBooking.Status.APPROVED,
            approved_amount=Decimal("50000.00"),
            payment_expires_at=timezone.now() + timedelta(hours=24),
            reviewed_by=self.rajgad_owner,
            reviewed_at=timezone.now(),
        )

    def test_owner_approval_snapshots_price_and_sets_payment_deadline(self):
        self.hall.rental_price = Decimal("50000.00")
        self.hall.save(update_fields=["rental_price"])
        booking = HallBooking.objects.create(
            hall=self.hall, slot=self.slot, customer=self.customer,
            event_type="Wedding", expected_guests=120,
        )
        self.client.force_authenticate(self.rajgad_owner)
        response = self.client.post(
            f"/api/wedding-hall/owner/bookings/{booking.pk}/approve/",
            {}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, HallBooking.Status.APPROVED)
        self.assertEqual(booking.approved_amount, Decimal("50000.00"))
        self.assertEqual(booking.advance_amount, Decimal("25000.00"))
        self.assertEqual(booking.balance_amount, Decimal("25000.00"))
        self.assertEqual(response.data["advance_amount"], "25000.00")
        self.assertEqual(response.data["balance_amount"], "25000.00")
        self.assertIsNotNone(booking.payment_expires_at)

    @override_settings(
        RAZORPAY_RAJGAD_TEST_KEY_ID="rzp_test_rajgad_fixture",
        RAZORPAY_RAJGAD_TEST_KEY_SECRET="rajgad-test-secret",
    )
    @patch("apps.bookings.payment_views.create_provider_order")
    def test_hall_payment_order_uses_rajgad_merchant(self, mock_create_order):
        booking = self.make_approved_booking()
        mock_create_order.return_value = {
            "id": "order_rajgad_fixture",
            "amount": 2500000,
            "currency": "INR",
        }
        self.client.force_authenticate(self.customer)
        response = self.client.post(
            "/api/payments/create-order/",
            {"hall_booking_id": booking.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["key_id"], "rzp_test_rajgad_fixture")
        payment = Payment.objects.get(hall_booking=booking)
        self.assertEqual(payment.provider_account, "rajgad")
        self.assertEqual(payment.provider_mode, "test")
        self.assertEqual(payment.amount, Decimal("25000.00"))
        self.assertEqual(response.data["amount"], 2500000)
        original_deadline = booking.payment_expires_at
        retry_response = self.client.post(
            "/api/payments/create-order/",
            {"hall_booking_id": booking.pk},
            format="json",
        )
        self.assertEqual(retry_response.status_code, 200)
        self.assertEqual(retry_response.data["order_id"], response.data["order_id"])
        self.assertEqual(Payment.objects.filter(hall_booking=booking).count(), 1)
        booking.refresh_from_db()
        self.assertEqual(booking.payment_expires_at, original_deadline)
        mock_create_order.assert_called_once()
        self.assertEqual(payment.amount, Decimal("25000.00"))
        self.assertEqual(response.data["amount"], 2500000)

    def test_captured_hall_payment_confirms_booking_and_creates_receipt(self):
        booking = self.make_approved_booking()
        payment = Payment.objects.create(
            hall_booking=booking,
            user=self.customer,
            amount=Decimal("25000.00"),
            currency="INR",
            provider_account="rajgad",
            provider_mode="test",
            provider_order_id="order_hall_capture",
        )
        result = confirm_captured_payment(payment, {
            "id": "pay_hall_capture",
            "order_id": "order_hall_capture",
            "amount": 2500000,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        })
        booking.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(result.status, "captured")
        self.assertEqual(booking.status, HallBooking.Status.CONFIRMED)
        self.assertTrue(PaymentReceipt.objects.filter(payment=payment).exists())

    def test_underpaid_hall_capture_never_confirms_booking(self):
        booking = self.make_approved_booking()
        payment = Payment.objects.create(
            hall_booking=booking,
            user=self.customer,
            amount=Decimal("25000.00"),
            currency="INR",
            provider_account="rajgad",
            provider_mode="test",
            provider_order_id="order_hall_underpaid",
        )

        result = confirm_captured_payment(payment, {
            "id": "pay_hall_underpaid",
            "order_id": "order_hall_underpaid",
            "amount": 32000,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        })

        booking.refresh_from_db()
        payment.refresh_from_db()

        self.assertEqual(result.status, "amount_mismatch_review")
        self.assertEqual(payment.status, "amount_mismatch_review")
        self.assertEqual(payment.amount, Decimal("25000.00"))
        self.assertEqual(payment.captured_amount, Decimal("320.00"))
        self.assertEqual(payment.captured_currency, "INR")
        self.assertEqual(payment.provider_payment_id, "pay_hall_underpaid")

        self.assertEqual(booking.status, HallBooking.Status.APPROVED)
        self.assertFalse(
            PaymentReceipt.objects.filter(payment=payment).exists()
        )