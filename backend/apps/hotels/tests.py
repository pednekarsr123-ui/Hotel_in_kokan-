from django.test import TestCase

from apps.accounts.models import User
from apps.hotels.models import Hotel


class HotelOwnershipTests(TestCase):
    def test_hotel_owner_is_nullable_and_supported(self):
        hotel = Hotel.objects.create(
            name="Unassigned Hotel",
            slug="unassigned-hotel",
            location="Test City",
            description="A hotel without an assigned owner yet.",
        )

        self.assertIsNone(hotel.owner)

    def test_hotel_can_be_assigned_to_a_user_as_owner(self):
        owner = User.objects.create_user(
            username="ownertwo",
            email="ownertwo@example.com",
            password="VeryStrongPassword123!",
        )

        hotel = Hotel.objects.create(
            name="Rajgad Resort",
            slug="rajgad-resort",
            location="Mahabaleshwar",
            description="A scenic resort for weekend stays.",
            owner=owner,
        )

        self.assertEqual(hotel.owner, owner)
        self.assertIn(hotel, owner.owned_hotels.all())
