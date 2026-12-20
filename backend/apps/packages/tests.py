from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.hotels.models import Hotel
from .models import TourPackage


User = get_user_model()


class TourPackageAccessTests(APITestCase):
    endpoint = "/api/packages/"

    def setUp(self):
        self.owner_one = User.objects.create_user(username="package_owner_one", password="test-password")
        self.owner_two = User.objects.create_user(username="package_owner_two", password="test-password")
        self.customer = User.objects.create_user(username="package_customer", password="test-password")
        self.admin = User.objects.create_superuser(username="package_admin", email="admin@example.test", password="test-password")

        self.hotel_one = Hotel.objects.create(
            name="Package Hotel One", slug="package-hotel-one",
            location="Shiroda", description="Test hotel one", owner=self.owner_one,
        )
        self.hotel_two = Hotel.objects.create(
            name="Package Hotel Two", slug="package-hotel-two",
            location="Malewad", description="Test hotel two", owner=self.owner_two,
        )
        self.legacy = TourPackage.objects.create(
            name="Existing Public Package", slug="existing-public-package",
            duration="2 Days / 1 Night", price="4999.00",
            description="Legacy package; it must remain unassigned.",
        )
        self.owner_one_package = TourPackage.objects.create(
            hotel=self.hotel_one, name="Owner One Package",
            slug="owner-one-package", duration="1 Day",
            price="1500.00", description="Owner one package.",
        )
        self.owner_one_inactive = TourPackage.objects.create(
            hotel=self.hotel_one, name="Inactive Owner Package",
            slug="inactive-owner-package", duration="1 Day",
            price="1200.00", description="Inactive package.", is_active=False,
        )
        self.owner_two_package = TourPackage.objects.create(
            hotel=self.hotel_two, name="Owner Two Package",
            slug="owner-two-package", duration="1 Day",
            price="1800.00", description="Owner two package.",
        )

    def test_anonymous_public_list_contains_only_active_packages(self):
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.legacy.id, ids)
        self.assertIn(self.owner_one_package.id, ids)
        self.assertNotIn(self.owner_one_inactive.id, ids)

    def test_anonymous_user_cannot_create(self):
        response = self.client.post(self.endpoint, {
            "name": "Blocked Package", "slug": "blocked-package",
            "duration": "1 Day", "price": "1000.00",
            "description": "Must not be created.",
        }, format="json")
        self.assertEqual(response.status_code, 403)

    def test_owner_sees_only_own_packages_including_inactive(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.owner_one_package.id, ids)
        self.assertIn(self.owner_one_inactive.id, ids)
        self.assertNotIn(self.owner_two_package.id, ids)
        self.assertNotIn(self.legacy.id, ids)

    def test_owner_create_is_bound_to_own_hotel_even_if_spoofed(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.post(self.endpoint, {
            "hotel": self.hotel_two.id,
            "name": "New Owner Package", "slug": "new-owner-package",
            "duration": "2 Days", "price": "2500.00",
            "description": "Created by owner one.",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        package = TourPackage.objects.get(slug="new-owner-package")
        self.assertEqual(package.hotel_id, self.hotel_one.id)

    def test_owner_cannot_access_another_hotels_package(self):
        self.client.force_authenticate(self.owner_one)
        response = self.client.patch(
            f"{self.endpoint}{self.owner_two_package.id}/",
            {"name": "Attempted takeover"}, format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_customer_cannot_create_package(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post(self.endpoint, {
            "name": "Customer Package", "slug": "customer-package",
            "duration": "1 Day", "price": "1000.00",
            "description": "Not allowed.",
        }, format="json")
        self.assertEqual(response.status_code, 403)

    def test_admin_can_view_packages_for_both_hotels(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.owner_one_package.id, ids)
        self.assertIn(self.owner_two_package.id, ids)
        self.assertIn(self.legacy.id, ids)

    def test_existing_unassigned_package_remains_unassigned(self):
        self.legacy.refresh_from_db()
        self.assertIsNone(self.legacy.hotel_id)
