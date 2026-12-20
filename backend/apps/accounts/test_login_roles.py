from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel


class LoginRoleSeparationTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.customer = User.objects.create_user(
            username="rolecustomer",
            email="customer@example.com",
            password="StrongPassword123!",
        )

        self.owner = User.objects.create_user(
            username="roleowner",
            email="owner@example.com",
            password="StrongPassword123!",
        )

        self.admin = User.objects.create_superuser(
            username="roleadmin",
            email="admin@example.com",
            password="StrongPassword123!",
        )

        Hotel.objects.create(
            owner=self.owner,
            name="Test Owner Hotel",
            slug="test-owner-hotel",
            location="Test Location",
            description="Hotel created for login permission tests.",
        )

    @patch(
        "apps.accounts.views.LoginRateThrottle.allow_request",
        return_value=True,
    )
    def test_customer_can_use_customer_login(self, mock_throttle):
        response = self.client.post(
            "/api/auth/login/",
            {
                "username": "rolecustomer",
                "password": "StrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        current_user = self.client.get("/api/auth/me/")
        self.assertEqual(current_user.status_code, 200)
        self.assertEqual(current_user.data["username"], "rolecustomer")

    @patch(
        "apps.accounts.views.LoginRateThrottle.allow_request",
        return_value=True,
    )
    def test_staff_cannot_use_customer_login(self, mock_throttle):
        response = self.client.post(
            "/api/auth/login/",
            {
                "username": "roleadmin",
                "password": "StrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        current_user = self.client.get("/api/auth/me/")
        self.assertEqual(current_user.status_code, 403)

    @patch(
        "apps.accounts.views.LoginRateThrottle.allow_request",
        return_value=True,
    )
    def test_assigned_hotel_owner_can_use_owner_login(self, mock_throttle):
        response = self.client.post(
            "/api/auth/owner-login/",
            {
                "username": "roleowner",
                "password": "StrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        current_user = self.client.get("/api/auth/me/")
        self.assertEqual(current_user.status_code, 200)
        self.assertTrue(current_user.data["is_owner"])

    @patch(
        "apps.accounts.views.LoginRateThrottle.allow_request",
        return_value=True,
    )
    def test_administrator_can_use_owner_login(self, mock_throttle):
        response = self.client.post(
            "/api/auth/owner-login/",
            {
                "username": "roleadmin",
                "password": "StrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        current_user = self.client.get("/api/auth/me/")
        self.assertEqual(current_user.status_code, 200)
        self.assertTrue(current_user.data["is_admin"])

    @patch(
        "apps.accounts.views.LoginRateThrottle.allow_request",
        return_value=True,
    )
    def test_customer_cannot_use_owner_login(self, mock_throttle):
        response = self.client.post(
            "/api/auth/owner-login/",
            {
                "username": "rolecustomer",
                "password": "StrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        current_user = self.client.get("/api/auth/me/")
        self.assertEqual(current_user.status_code, 403)
