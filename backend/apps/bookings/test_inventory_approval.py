from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .models import Booking


class BookingApprovalInventoryTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="inventory_overlap_customer",
            email="inventory_overlap_customer@example.com",
            password="Test-Password-123!",
        )
        self.owner = User.objects.create_user(
            username="inventory_overlap_owner",
            email="inventory_overlap_owner@example.com",
            password="Test-Password-123!",
        )
        self.hotel = Hotel.objects.create(
            name="Inventory Overlap Hotel",
            slug="inventory-overlap-hotel",
            location="Konkan",
            description="Inventory regression test hotel.",
            owner=self.owner,
        )
        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Single Inventory Room",
            price_per_night="2000.00",
            max_guests=2,
            total_rooms=2,
            is_active=True,
        )
        self.start = timezone.localdate() + timedelta(days=40)
        self.middle = self.start + timedelta(days=1)
        self.end = self.middle + timedelta(days=1)

        Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=self.start,
            check_out=self.middle,
            guests=1,
            room_count=1,
            status="confirmed",
        )
        Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=self.middle,
            check_out=self.end,
            guests=1,
            room_count=1,
            status="confirmed",
        )
        self.target = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=self.start,
            check_out=self.end,
            guests=1,
            room_count=1,
            status="pending",
        )
        self.client.force_authenticate(self.owner)

    def test_approval_accepts_sequential_reservations_with_no_nightly_conflict(self):
        response = self.client.post(
            f"/api/bookings/{self.target.pk}/approve/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.target.refresh_from_db()
        self.assertEqual(self.target.status, "awaiting_payment")
        self.assertIsNotNone(self.target.hold_expires_at)
