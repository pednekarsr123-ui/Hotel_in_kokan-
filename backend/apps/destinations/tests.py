from rest_framework.test import APITestCase

from .models import Destination


class DestinationPublicAPITests(APITestCase):
    endpoint = "/api/destinations/"

    def setUp(self):
        self.public_item = Destination.objects.create(**{'name': 'Test Destination', 'slug': 'test-destination', 'district': 'Sindhudurg', 'description': 'A destination used for API testing.'})
        self.private_item = Destination.objects.create(**{'name': 'Hidden Destination', 'slug': 'hidden-destination', 'district': 'Sindhudurg', 'description': 'Not public.', 'is_active': False})

    def test_public_list_contains_only_published_or_active_items(self):
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.public_item.id, ids)
        self.assertNotIn(self.private_item.id, ids)

    def test_anonymous_user_cannot_create_content(self):
        response = self.client.post(self.endpoint, {'name': 'Test Destination', 'slug': 'test-destination', 'district': 'Sindhudurg', 'description': 'A destination used for API testing.'}, format="json")
        self.assertEqual(response.status_code, 403)
