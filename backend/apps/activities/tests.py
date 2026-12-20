from rest_framework.test import APITestCase

from .models import Activity


class ActivityPublicAPITests(APITestCase):
    endpoint = "/api/activities/"

    def setUp(self):
        self.public_item = Activity.objects.create(**{'name': 'Test Activity', 'location': 'Shiroda', 'description': 'An activity used for API testing.', 'price_from': '500.00'})
        self.private_item = Activity.objects.create(**{'name': 'Hidden Activity', 'location': 'Shiroda', 'description': 'Not public.', 'price_from': '100.00', 'is_active': False})

    def test_public_list_contains_only_published_or_active_items(self):
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.public_item.id, ids)
        self.assertNotIn(self.private_item.id, ids)

    def test_anonymous_user_cannot_create_content(self):
        response = self.client.post(self.endpoint, {'name': 'Test Activity', 'location': 'Shiroda', 'description': 'An activity used for API testing.', 'price_from': '500.00'}, format="json")
        self.assertEqual(response.status_code, 403)
