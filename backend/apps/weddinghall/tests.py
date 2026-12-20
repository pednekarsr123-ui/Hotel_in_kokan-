from datetime import date, datetime, time, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from apps.hotels.models import Hotel
from .models import HallProfile, HallSlot, HallBooking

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
