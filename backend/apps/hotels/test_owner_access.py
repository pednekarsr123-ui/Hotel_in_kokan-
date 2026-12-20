from datetime import date, timedelta

from django.contrib.auth import get_user_model

from rest_framework.test import APITestCase

from apps.hotels.models import Hotel, Room
from apps.bookings.models import Booking


User = get_user_model()


class HotelOwnerBookingAccessTests(APITestCase):
    def setUp(self):
        self.owner_one = User.objects.create_user(
            username="owner_one",
            email="owner_one@example.com",
            password="TestPassword123!"
        )

        self.owner_two = User.objects.create_user(
            username="owner_two",
            email="owner_two@example.com",
            password="TestPassword123!"
        )

        self.customer = User.objects.create_user(
            username="access_customer",
            email="access_customer@example.com",
            password="TestPassword123!"
        )

        self.hotel_one = Hotel.objects.create(
            owner=self.owner_one,
            name="Owner One Hotel",
            slug="owner-one-hotel",
            location="Shiroda",
            description="First owner test hotel"
        )

        self.hotel_two = Hotel.objects.create(
            owner=self.owner_two,
            name="Owner Two Hotel",
            slug="owner-two-hotel",
            location="Sawantwadi",
            description="Second owner test hotel"
        )

        self.room_one = Room.objects.create(
            hotel=self.hotel_one,
            name="Room One",
            price_per_night=1500,
            max_guests=2,
            total_rooms=1
        )

        self.room_two = Room.objects.create(
            hotel=self.hotel_two,
            name="Room Two",
            price_per_night=1800,
            max_guests=2,
            total_rooms=1
        )

        check_in = date.today() + timedelta(days=15)
        check_out = check_in + timedelta(days=2)

        self.booking_one = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel_one,
            room=self.room_one,
            check_in=check_in,
            check_out=check_out,
            guests=2,
            status="pending"
        )

        self.booking_two = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel_two,
            room=self.room_two,
            check_in=check_in,
            check_out=check_out,
            guests=2,
            status="pending"
        )

    def test_owner_cannot_approve_another_owners_booking(self):
        self.client.force_authenticate(self.owner_one)

        response = self.client.post(
            f"/api/bookings/{self.booking_two.id}/approve/"
        )

        self.assertEqual(response.status_code, 404)

        self.booking_two.refresh_from_db()
        self.assertEqual(self.booking_two.status, "pending")

    def test_owner_can_approve_own_hotel_booking(self):
        self.client.force_authenticate(self.owner_one)

        response = self.client.post(
            f"/api/bookings/{self.booking_one.id}/approve/"
        )

        self.assertEqual(response.status_code, 200)

        self.booking_one.refresh_from_db()

        self.assertEqual(
            self.booking_one.status,
            "awaiting_payment"
        )
        self.assertIsNotNone(self.booking_one.hold_expires_at)

    def test_customer_cannot_approve_own_booking(self):
        self.client.force_authenticate(self.customer)

        response = self.client.post(
            f"/api/bookings/{self.booking_one.id}/approve/"
        )

        self.assertEqual(response.status_code, 403)

        self.booking_one.refresh_from_db()
        self.assertEqual(self.booking_one.status, "pending")


    def test_owner_can_create_room_for_own_hotel(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.post(
            "/api/rooms/",
            {
                "hotel": self.hotel_one.id,
                "name": "New Garden Room",
                "description": "A new room for owner one",
                "price_per_night": "2200.00",
                "max_guests": 3,
                "total_rooms": 2,
                "amenities": ["Wi-Fi", "Hot Water"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            Room.objects.filter(
                hotel=self.hotel_one,
                name="New Garden Room",
                total_rooms=2,
            ).exists()
        )

    def test_owner_cannot_create_room_for_another_owners_hotel(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.post(
            "/api/rooms/",
            {
                "hotel": self.hotel_two.id,
                "name": "Unauthorized Room",
                "price_per_night": "2000.00",
                "max_guests": 2,
                "total_rooms": 1,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Room.objects.filter(name="Unauthorized Room").exists())

    def test_owner_cannot_edit_another_owners_room(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.patch(
            f"/api/rooms/{self.room_two.id}/",
            {"name": "Unauthorized Edit"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.room_two.refresh_from_db()
        self.assertEqual(self.room_two.name, "Room Two")

    def test_owner_can_edit_own_room_inventory(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.patch(
            f"/api/rooms/{self.room_one.id}/",
            {"total_rooms": 4, "price_per_night": "1750.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.room_one.refresh_from_db()
        self.assertEqual(self.room_one.total_rooms, 4)
        self.assertEqual(str(self.room_one.price_per_night), "1750.00")

    def test_customer_cannot_create_room(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post(
            "/api/rooms/",
            {
                "hotel": self.hotel_one.id,
                "name": "Customer Room",
                "price_per_night": "1500.00",
                "max_guests": 2,
                "total_rooms": 1,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Room.objects.filter(name="Customer Room").exists())

    def test_deactivating_room_preserves_existing_booking(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.patch(
            f"/api/rooms/{self.room_one.id}/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.room_one.refresh_from_db()
        self.booking_one.refresh_from_db()
        self.assertFalse(self.room_one.is_active)
        self.assertEqual(self.booking_one.room_id, self.room_one.id)
