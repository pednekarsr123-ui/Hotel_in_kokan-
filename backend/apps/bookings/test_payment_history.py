
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .models import Booking, Payment


class PaymentHistoryTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="historycustomer",
            email="historycustomer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.owner = User.objects.create_user(
            username="historyowner",
            email="historyowner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_customer = User.objects.create_user(
            username="otherhistorycustomer",
            email="otherhistorycustomer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_owner = User.objects.create_user(
            username="otherhistoryowner",
            email="otherhistoryowner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.admin = User.objects.create_superuser(
            username="historyadmin",
            email="historyadmin@example.com",
            password="Strong-Test-Password-123!"
        )

        self.hotel = Hotel.objects.create(
            name="History Test Hotel",
            slug="history-test-hotel",
            location="Konkan",
            description="Hotel created for payment history tests.",
            owner=self.owner
        )

        self.other_hotel = Hotel.objects.create(
            name="Other History Hotel",
            slug="other-history-test-hotel",
            location="Konkan",
            description="Second hotel created for payment history tests.",
            owner=self.other_owner
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="History Test Room",
            price_per_night=Decimal("2000.00"),
            max_guests=2,
            total_rooms=3,
            is_active=True
        )

        self.other_room = Room.objects.create(
            hotel=self.other_hotel,
            name="Other History Room",
            price_per_night=Decimal("2500.00"),
            max_guests=2,
            total_rooms=2,
            is_active=True
        )

        self.booking = self.create_booking(
            self.customer,
            self.hotel,
            self.room
        )

        self.other_booking = self.create_booking(
            self.other_customer,
            self.other_hotel,
            self.other_room
        )

        self.payment = self.create_payment(
            self.booking,
            self.customer,
            "order_history_1",
            "captured"
        )

        self.other_payment = self.create_payment(
            self.other_booking,
            self.other_customer,
            "order_history_2",
            "failed"
        )

        self.client = APIClient()

    def create_booking(self, user, hotel, room):
        return Booking.objects.create(
            user=user,
            hotel=hotel,
            room=room,
            check_in="2030-01-10",
            check_out="2030-01-12",
            guests=2,
            room_count=1,
            total_amount=Decimal("4000.00"),
            advance_amount=Decimal("2000.00"),
            balance_amount=Decimal("2000.00"),
            status="confirmed"
        )

    def create_payment(self, booking, user, order_id, payment_status):
        return Payment.objects.create(
            booking=booking,
            user=user,
            provider="razorpay",
            provider_order_id=order_id,
            amount=Decimal("2000.00"),
            currency="INR",
            status=payment_status
        )

    def get_history(self, user, params=None):
        self.client.force_authenticate(user=user)

        return self.client.get(
            "/api/payments/history/",
            params or {}
        )

    def test_customer_sees_only_own_payments(self):
        response = self.get_history(self.customer)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["id"],
            self.payment.id
        )

    def test_hotel_owner_sees_only_payments_for_own_hotel(self):
        response = self.get_history(self.owner)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["hotel_name"],
            self.hotel.name
        )

    def test_other_owner_cannot_see_another_hotels_payment(self):
        response = self.get_history(self.other_owner)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["id"],
            self.other_payment.id
        )

    def test_admin_can_see_all_payments(self):
        response = self.get_history(self.admin)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)

    def test_payment_history_includes_booking_information(self):
        response = self.get_history(self.customer)

        self.assertEqual(response.status_code, 200)

        result = response.data["results"][0]

        self.assertEqual(result["booking_id"], self.booking.id)
        self.assertEqual(result["hotel_name"], self.hotel.name)
        self.assertEqual(result["room_name"], self.room.name)
        self.assertEqual(result["amount"], "2000.00")
        self.assertEqual(result["currency"], "INR")
        self.assertEqual(result["status"], "captured")

    def test_status_filter_returns_matching_payments(self):
        response = self.get_history(
            self.admin,
            {"status": "captured"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["status"],
            "captured"
        )

    def test_invalid_status_filter_is_rejected(self):
        response = self.get_history(
            self.admin,
            {"status": "unknown"}
        )

        self.assertEqual(response.status_code, 400)

    def test_booking_id_filter_returns_matching_payment(self):
        response = self.get_history(
            self.admin,
            {"booking_id": str(self.booking.id)}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["booking_id"],
            self.booking.id
        )

    def test_invalid_booking_id_is_rejected(self):
        response = self.get_history(
            self.admin,
            {"booking_id": "invalid"}
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_date_filter_is_rejected(self):
        response = self.get_history(
            self.admin,
            {"date_from": "not-a-date"}
        )

        self.assertEqual(response.status_code, 400)

    def test_reversed_date_range_is_rejected(self):
        today = timezone.localdate()

        response = self.get_history(
            self.admin,
            {
                "date_from": (today + timedelta(days=2)).isoformat(),
                "date_to": today.isoformat()
            }
        )

        self.assertEqual(response.status_code, 400)

    def test_pagination_limits_default_page_size(self):
        for index in range(21):
            self.create_payment(
                self.booking,
                self.customer,
                f"order_history_page_{index}",
                "created"
            )

        response = self.get_history(self.customer)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 22)
        self.assertEqual(len(response.data["results"]), 20)
        self.assertIsNotNone(response.data["next"])

    def test_customer_cannot_use_booking_filter_to_view_other_payment(self):
        response = self.get_history(
            self.customer,
            {"booking_id": str(self.other_booking.id)}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
