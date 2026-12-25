from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room
from apps.waterpark.models import WaterparkBooking

from .models import Booking, Payment, RefundRequest


class RefundRequestAPITests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="refund_customer",
            email="refund_customer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.owner = User.objects.create_user(
            username="refund_owner",
            email="refund_owner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_customer = User.objects.create_user(
            username="refund_other_customer",
            email="refund_other_customer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_owner = User.objects.create_user(
            username="refund_other_owner",
            email="refund_other_owner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.hotel = Hotel.objects.create(
            name="Refund Test Hotel",
            location="Konkan",
            owner=self.owner
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Refund Test Room",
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
            check_out="2030-01-13",
            guests=2,
            room_count=2,
            total_amount=Decimal("12000.00"),
            advance_amount=Decimal("6000.00"),
            balance_amount=Decimal("6000.00"),
            status="confirmed",
            hold_expires_at=timezone.now() + timedelta(minutes=30),
        )

        self.payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider_order_id="refund_order_123",
            provider_payment_id="refund_payment_123",
            amount=Decimal("6000.00"),
            currency="INR",
            receipt="refund-test-receipt",
            status="captured",
        )

        self.client = APIClient()
        self.client.force_authenticate(self.customer)

        self.url = "/api/payments/refunds/"

    def request_refund(self, payment_id=None, amount="1000.00", reason=None):
        return self.client.post(
            self.url,
            {
                "payment_id": payment_id or self.payment.id,
                "amount": amount,
                "reason": reason or "Requesting refund for my booking.",
            },
            format="json"
        )

    def test_customer_can_request_refund_for_captured_payment(self):
        response = self.request_refund()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["refund"]["status"], "pending")
        self.assertEqual(
            Decimal(response.data["refund"]["amount"]),
            Decimal("1000.00")
        )

        refund = RefundRequest.objects.get()
        self.assertEqual(refund.payment, self.payment)
        self.assertEqual(refund.requester, self.customer)
        self.assertEqual(refund.status, "pending")

    def test_customer_cannot_request_refund_for_another_users_payment(self):
        other_booking = Booking.objects.create(
            user=self.other_customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-02-10",
            check_out="2030-02-11",
            guests=1,
            room_count=1,
            total_amount=Decimal("2000.00"),
            advance_amount=Decimal("1000.00"),
            balance_amount=Decimal("1000.00"),
            status="confirmed",
        )

        other_payment = Payment.objects.create(
            booking=other_booking,
            user=self.other_customer,
            provider_order_id="refund_order_other",
            amount=Decimal("1000.00"),
            currency="INR",
            status="captured",
        )

        response = self.request_refund(payment_id=other_payment.id)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_refund_rejected_for_uncaptured_payment(self):
        payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider_order_id="refund_order_uncaptured",
            amount=Decimal("6000.00"),
            currency="INR",
            status="created",
        )

        response = self.request_refund(payment_id=payment.id)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_refund_amount_cannot_exceed_payment_amount(self):
        response = self.request_refund(amount="6000.01")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_invalid_refund_amount_is_rejected(self):
        invalid_amounts = [
            "0",
            "-100",
            "invalid",
            "100.999",
        ]

        for amount in invalid_amounts:
            with self.subTest(amount=amount):
                response = self.request_refund(amount=amount)
                self.assertEqual(response.status_code, 400)

        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_refund_amount_below_one_rupee_is_rejected(self):
        response = self.request_refund(amount="0.50")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_short_reason_is_rejected(self):
        response = self.request_refund(reason="Too short")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_pending_refund_reserves_refundable_balance(self):
        first_response = self.request_refund(amount="4000.00")

        self.assertEqual(first_response.status_code, 201)

        second_response = self.request_refund(amount="2500.00")

        self.assertEqual(second_response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 1)

        third_response = self.request_refund(amount="2000.00")

        self.assertEqual(third_response.status_code, 201)
        self.assertEqual(RefundRequest.objects.count(), 2)

    def test_customer_can_see_own_refund_requests(self):
        self.request_refund(amount="1000.00")

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["payment_id"], self.payment.id)

    def test_customer_refund_list_includes_completion_message_only_after_success(self):
        refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Completed refund message test.",
            status="succeeded",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        matching = next(item for item in response.data if item["id"] == refund.pk)
        self.assertEqual(
            matching["completion_message"],
            "Amount will be credited to your bank account within 5–7 working days "
            "after the refund has processed.",
        )

        refund.status = "processing"
        refund.save(update_fields=["status"])
        response = self.client.get(self.url)
        matching = next(item for item in response.data if item["id"] == refund.pk)
        self.assertEqual(matching["completion_message"], "")

    def test_hotel_owner_can_see_refunds_for_owned_hotel(self):
        RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Testing hotel owner refund visibility.",
            status="succeeded",
        )

        self.client.force_authenticate(self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["hotel_name"], self.hotel.name)
        self.assertEqual(
            response.data[0]["completion_message"],
            "Amount will be credited to your bank account within 5–7 working days "
            "after the refund has processed.",
        )

    def test_other_hotel_owner_cannot_see_refunds(self):
        RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Testing owner access restrictions.",
            status="pending",
        )

        self.client.force_authenticate(self.other_owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_refund_request_is_rejected_after_five_days(self):
        old_booking_date = timezone.now() - timedelta(days=5, seconds=1)
        Booking.objects.filter(pk=self.booking.pk).update(
            created_at=old_booking_date
        )

        response = self.request_refund()

        self.assertEqual(response.status_code, 400)
        self.assertIn("within 5 days", response.data["detail"])
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_refund_request_is_allowed_within_five_days(self):
        recent_booking_date = timezone.now() - timedelta(
            days=4,
            hours=23,
        )
        Booking.objects.filter(pk=self.booking.pk).update(
            created_at=recent_booking_date
        )

        response = self.request_refund()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(RefundRequest.objects.count(), 1)


class WaterparkRefundRequestAPITests(TestCase):
    def setUp(self):
        from datetime import time

        from apps.waterpark.models import (
            WaterparkBooking,
            WaterparkPackage,
            WaterparkSlot,
        )

        self.customer = User.objects.create_user(
            username="waterpark_refund_customer",
            email="waterpark_refund_customer@example.com",
            password="Strong-Test-Password-123!",
        )

        self.manager = User.objects.create_user(
            username="waterpark_refund_manager",
            email="waterpark_refund_manager@example.com",
            password="Strong-Test-Password-123!",
        )

        self.other_owner = User.objects.create_user(
            username="waterpark_refund_other_owner",
            email="waterpark_refund_other_owner@example.com",
            password="Strong-Test-Password-123!",
        )

        Hotel.objects.create(
            name="Konkan Kinara Waterpark Refund Test",
            slug="konkan-kinara-shiroda",
            location="Shiroda",
            owner=self.manager,
        )

        self.package = WaterparkPackage.objects.create(
            name="Waterpark Refund Test Package",
            slug="waterpark-refund-test-package",
            description="Refund integration test package",
            price_per_person=Decimal("500.00"),
            is_active=True,
        )

        self.slot = WaterparkSlot.objects.create(
            date=timezone.localdate() + timedelta(days=2),
            start_time=time(10, 0),
            end_time=time(12, 0),
            max_people=20,
            max_groups=8,
            is_active=True,
        )

        self.booking = WaterparkBooking.objects.create(
            customer=self.customer,
            package=self.package,
            slot=self.slot,
            ticket_count=1,
            unit_price=Decimal("500.00"),
            total_amount=Decimal("500.00"),
            status=WaterparkBooking.Status.CONFIRMED,
        )

        self.payment = Payment.objects.create(
            waterpark_booking=self.booking,
            user=self.customer,
            provider_order_id="wp_refund_order_123",
            provider_payment_id="wp_refund_payment_123",
            amount=Decimal("500.00"),
            currency="INR",
            receipt="waterpark-refund-test",
            status="captured",
        )

        self.client = APIClient()
        self.url = "/api/payments/refunds/"

    def test_customer_can_request_refund_for_captured_waterpark_payment(self):
        self.client.force_authenticate(self.customer)

        response = self.client.post(
            self.url,
            {
                "payment_id": self.payment.pk,
                "amount": "250.00",
                "reason": "Requesting refund for my waterpark booking.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        refund = RefundRequest.objects.get(
            payment=self.payment,
            requester=self.customer,
        )

        self.assertEqual(refund.status, "pending")
        self.assertEqual(refund.amount, Decimal("250.00"))
        self.assertEqual(refund.payment.waterpark_booking, self.booking)

    def test_waterpark_refund_is_rejected_after_five_days(self):
        WaterparkBooking.objects.filter(pk=self.booking.pk).update(
            created_at=timezone.now() - timedelta(days=5, seconds=1)
        )

        self.client.force_authenticate(self.customer)

        response = self.client.post(
            self.url,
            {
                "payment_id": self.payment.pk,
                "amount": "250.00",
                "reason": "Requesting refund for my waterpark booking.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_waterpark_refund_is_allowed_at_five_day_boundary(self):
        # Freeze the view's clock so the exact five-day deadline is stable.
        boundary_time = timezone.now()
        WaterparkBooking.objects.filter(pk=self.booking.pk).update(
            created_at=boundary_time - timedelta(days=5)
        )

        self.client.force_authenticate(self.customer)

        with patch(
            "apps.bookings.refund_views.timezone.now",
            return_value=boundary_time,
        ):
            response = self.client.post(
                self.url,
                {
                    "payment_id": self.payment.pk,
                    "amount": "250.00",
                    "reason": "Requesting refund for my waterpark booking.",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(RefundRequest.objects.count(), 1)

    def test_waterpark_manager_can_see_waterpark_refund(self):
        refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("250.00"),
            reason="Requesting refund for my waterpark booking.",
            status="pending",
        )

        self.client.force_authenticate(self.manager)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        matching = [
            item for item in response.data
            if item["id"] == refund.pk
        ]

        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["booking_type"], "waterpark")
        self.assertEqual(
            matching[0]["waterpark_booking_id"],
            self.booking.pk,
        )
        self.assertEqual(
            matching[0]["waterpark_reference"],
            str(self.booking.reference),
        )

    def test_unrelated_hotel_owner_cannot_see_waterpark_refund(self):
        Hotel.objects.create(
            name="Unrelated Refund Test Hotel",
            slug="unrelated-refund-test-hotel",
            location="Konkan",
            owner=self.other_owner,
        )

        RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("250.00"),
            reason="Requesting refund for my waterpark booking.",
            status="pending",
        )

        self.client.force_authenticate(self.other_owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])
