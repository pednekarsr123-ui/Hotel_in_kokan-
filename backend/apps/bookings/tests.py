from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.hotels.models import Hotel, Room
from .models import Booking


User = get_user_model()


class BookingInventoryTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="inventorycustomer",
            email="inventorycustomer@example.com",
            password="TestPassword123!"
        )

        self.hotel = Hotel.objects.create(
            name="Inventory Test Hotel",
            slug="inventory-test-hotel",
            location="Test Location",
            description="Hotel used for inventory tests."
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Test AC Room",
            price_per_night="2000.00",
            max_guests=2,
            total_rooms=1,
            is_active=True
        )

        self.check_in = date.today() + timedelta(days=10)
        self.check_out = self.check_in + timedelta(days=3)

        self.client.force_authenticate(user=self.user)

    def create_booking(
        self,
        check_in=None,
        check_out=None,
        status="pending",
        hold_expires_at=None
    ):
        return Booking.objects.create(
            user=self.user,
            hotel=self.hotel,
            room=self.room,
            check_in=check_in or self.check_in,
            check_out=check_out or self.check_out,
            guests=2,
            status=status,
            hold_expires_at=hold_expires_at
        )

    def booking_payload(self, check_in=None, check_out=None, guests=2):
        return {
            "hotel": self.hotel.id,
            "room": self.room.id,
            "check_in": (check_in or self.check_in).isoformat(),
            "check_out": (check_out or self.check_out).isoformat(),
            "guests": guests,
            "customer_note": "Inventory test booking"
        }

    def availability(self, check_in=None, check_out=None):
        return self.client.get(
            "/api/bookings/availability/",
            {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": (check_in or self.check_in).isoformat(),
                "check_out": (check_out or self.check_out).isoformat()
            }
        )

    def test_pending_booking_does_not_block_inventory(self):
        self.create_booking(status="pending")

        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 1)

    def test_overlapping_pending_request_can_be_submitted(self):
        self.create_booking(status="pending")

        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(),
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )
        self.assertEqual(Booking.objects.count(), 2)

    def test_confirmed_booking_blocks_overlapping_inventory(self):
        self.create_booking(status="confirmed")

        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 0)

    def test_unexpired_payment_hold_blocks_inventory(self):
        self.create_booking(
            status="awaiting_payment",
            hold_expires_at=timezone.now() + timedelta(minutes=30)
        )

        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 0)

    def test_expired_payment_hold_does_not_block_inventory(self):
        self.create_booking(
            status="awaiting_payment",
            hold_expires_at=timezone.now() - timedelta(minutes=1)
        )

        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["available"])

    def test_customer_booking_list_expires_overdue_payment_hold(self):
        booking = self.create_booking(
            status="awaiting_payment",
            hold_expires_at=timezone.now() - timedelta(minutes=1)
        )

        response = self.client.get("/api/bookings/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        self.assertEqual(booking.status, "expired")

    def test_non_overlapping_booking_is_allowed(self):
        self.create_booking(status="confirmed")

        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(
                self.check_out,
                self.check_out + timedelta(days=2)
            ),
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

    def test_cancelled_booking_does_not_block_inventory(self):
        self.create_booking(status="cancelled")

        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(),
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

    def test_guest_limit_is_enforced(self):
        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(guests=3),
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_invalid_checkout_date_is_rejected(self):
        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(
                self.check_in,
                self.check_in
            ),
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_availability_endpoint_reports_full_inventory(self):
        self.create_booking(status="confirmed")

        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 0)

    def test_availability_endpoint_reports_available_inventory(self):
        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 1)

    def test_multiple_room_inventory_allows_bookings_until_full(self):
        self.room.total_rooms = 2
        self.room.save(update_fields=["total_rooms"])

        self.create_booking(status="confirmed")
        self.create_booking(status="confirmed")

        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["available"])
        self.assertEqual(response.data["booked_rooms"], 2)
        self.assertEqual(response.data["available_rooms"], 0)

    def test_checkout_date_can_be_another_booking_checkin_date(self):
        self.create_booking(status="confirmed")

        response = self.availability(
            self.check_out,
            self.check_out + timedelta(days=2)
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 1)

    def test_availability_uses_maximum_simultaneous_occupancy(self):
        self.room.total_rooms = 2
        self.room.save(update_fields=["total_rooms"])

        middle_date = self.check_in + timedelta(days=1)
        self.create_booking(
            check_in=self.check_in,
            check_out=middle_date,
            status="confirmed"
        )
        self.create_booking(
            check_in=middle_date,
            check_out=self.check_out,
            status="confirmed"
        )

        response = self.availability()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["booked_rooms"], 1)
        self.assertEqual(response.data["available_rooms"], 1)
        self.assertTrue(response.data["available"])

    def test_cancelled_booking_releases_inventory(self):
        booking = self.create_booking(status="confirmed")

        self.assertFalse(self.availability().data["available"])

        booking.status = "cancelled"
        booking.save(update_fields=["status"])

        response = self.availability()

        self.assertTrue(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 1)

    def test_admin_cannot_update_confirmed_booking_into_full_dates(self):
        self.create_booking(status="confirmed")

        second_booking = self.create_booking(
            check_in=self.check_out,
            check_out=self.check_out + timedelta(days=2),
            status="confirmed"
        )

        admin = User.objects.create_superuser(
            username="inventoryadmin",
            email="inventoryadmin@example.com",
            password="AdminPassword123!"
        )

        self.client.force_authenticate(user=admin)

        response = self.client.patch(
            f"/api/bookings/{second_booking.id}/",
            {
                "check_in": self.check_in.isoformat(),
                "check_out": self.check_out.isoformat()
            },
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        second_booking.refresh_from_db()
        self.assertEqual(second_booking.check_in, self.check_out)

    def test_booking_create_with_past_check_in_rejected(self):
        past_date = date.today() - timedelta(days=1)
        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(
                check_in=past_date,
                check_out=past_date + timedelta(days=2),
            ),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_booking_create_with_same_check_in_and_check_out_rejected(self):
        same_date = date.today() + timedelta(days=5)
        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(
                check_in=same_date,
                check_out=same_date,
            ),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_booking_create_with_check_out_before_check_in_rejected(self):
        future = date.today() + timedelta(days=10)
        response = self.client.post(
            "/api/bookings/",
            self.booking_payload(
                check_in=future + timedelta(days=2),
                check_out=future,
            ),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_booking_room_count_exceeds_inventory_rejected(self):
        response = self.client.post(
            "/api/bookings/",
            {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": self.check_in.isoformat(),
                "check_out": self.check_out.isoformat(),
                "guests": 2,
                "room_count": 999,
                "customer_note": "Too many rooms",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_customer_can_view_own_bookings_only(self):
        self.create_booking()
        other_user = User.objects.create_user(
            username="othercustomer",
            email="other@example.com",
            password="TestPassword123!"
        )

        Booking.objects.create(
            user=other_user,
            hotel=self.hotel,
            room=self.room,
            check_in=self.check_in,
            check_out=self.check_out,
            guests=1,
            status="pending",
        )

        response = self.client.get("/api/bookings/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["customer_name"], self.user.username)


@skipUnless(
    connection.vendor == "postgresql",
    "Concurrent row-locking test requires PostgreSQL."
)
class ConcurrentBookingTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.user_one = User.objects.create_user(
            username="concurrentuser1",
            email="concurrentuser1@example.com",
            password="TestPassword123!"
        )

        self.user_two = User.objects.create_user(
            username="concurrentuser2",
            email="concurrentuser2@example.com",
            password="TestPassword123!"
        )

        self.hotel = Hotel.objects.create(
            name="Concurrent Test Hotel",
            slug="concurrent-test-hotel",
            location="Test Location",
            description="Hotel used for concurrency tests."
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Last Available Room",
            price_per_night="2000.00",
            max_guests=2,
            total_rooms=1,
            is_active=True
        )

        self.check_in = date.today() + timedelta(days=15)
        self.check_out = self.check_in + timedelta(days=2)

    def submit_booking(self, user_id, barrier):
        close_old_connections()

        try:
            user = User.objects.get(pk=user_id)

            client = APIClient()
            client.force_authenticate(user=user)

            payload = {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": self.check_in.isoformat(),
                "check_out": self.check_out.isoformat(),
                "guests": 2,
                "customer_note": "Concurrent booking test"
            }

            barrier.wait(timeout=15)

            response = client.post(
                "/api/bookings/",
                payload,
                format="json"
            )

            return response.status_code

        finally:
            connections.close_all()

    def test_simultaneous_pending_requests_can_be_submitted(self):
        barrier = Barrier(2)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    self.submit_booking,
                    self.user_one.id,
                    barrier
                ),
                executor.submit(
                    self.submit_booking,
                    self.user_two.id,
                    barrier
                )
            ]

            results = [
                future.result(timeout=30)
                for future in futures
            ]

        self.assertEqual(
            results.count(status.HTTP_201_CREATED),
            2,
            msg=f"Expected two pending requests, got: {results}"
        )

        self.assertEqual(
            Booking.objects.filter(
                room=self.room,
                status="pending",
                check_in__lt=self.check_out,
                check_out__gt=self.check_in
            ).count(),
            2
        )