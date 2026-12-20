from rest_framework.test import APITestCase

from .models import BlogPost


class BlogPostPublicAPITests(APITestCase):
    endpoint = "/api/blogs/"

    def setUp(self):
        self.public_item = BlogPost.objects.create(**{'title': 'Test Blog', 'slug': 'test-blog', 'excerpt': 'Test excerpt', 'content': 'Test blog content.', 'is_published': True})
        self.private_item = BlogPost.objects.create(**{'title': 'Draft Blog', 'slug': 'draft-blog', 'excerpt': 'Draft', 'content': 'Not public.', 'is_published': False})

    def test_public_list_contains_only_published_or_active_items(self):
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.public_item.id, ids)
        self.assertNotIn(self.private_item.id, ids)

    def test_anonymous_user_cannot_create_content(self):
        response = self.client.post(self.endpoint, {'title': 'Test Blog', 'slug': 'test-blog', 'excerpt': 'Test excerpt', 'content': 'Test blog content.', 'is_published': True}, format="json")
        self.assertEqual(response.status_code, 403)
