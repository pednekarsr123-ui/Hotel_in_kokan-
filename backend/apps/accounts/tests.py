from unittest.mock import patch

from django.test import TestCase

from rest_framework.test import APIClient

from apps.accounts.models import EmailOTP, User
from apps.accounts.serializers import RegisterSerializer


class RegistrationSecurityTests(TestCase):

    def test_phone_number_must_follow_expected_format(self):
        payload = {
            "username": "newuser123",
            "email": "newuser@example.com",
            "phone_number": "abc123",
            "password": "StrongPassword123!",
        }

        serializer = RegisterSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("phone_number", serializer.errors)

    def test_sql_injection_payload_is_rejected(self):
        payload = {
            "username": "admin' OR '1'='1",
            "email": "sqltest@example.com",
            "phone_number": "+91 9876543210",
            "password": "StrongPassword123!",
        }

        serializer = RegisterSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("username", serializer.errors)

    def test_new_passwords_use_secure_hashing(self):
        user = User.objects.create_user(
            username="bcryptuser",
            email="bcryptuser@example.com",
            password="VeryStrongPassword123!",
        )

        self.assertTrue(user.password.startswith("bcrypt_sha256$"))
        self.assertNotEqual(user.password, "VeryStrongPassword123!")
        self.assertNotIn("VeryStrongPassword123!", user.password)

    def test_multiple_accounts_can_share_same_email(self):
        email = "shared@example.com"

        first_user = User.objects.create_user(
            username="shareduser1",
            email=email,
            password="StrongPassword123!",
        )

        second_user = User.objects.create_user(
            username="shareduser2",
            email=email,
            password="StrongPassword123!",
        )

        self.assertEqual(first_user.email, second_user.email)
        self.assertNotEqual(first_user.username, second_user.username)

    def test_registration_allows_existing_email(self):
        User.objects.create_user(
            username="existinguser",
            email="shared@example.com",
            password="StrongPassword123!",
        )

        payload = {
            "username": "anotheruser",
            "email": "shared@example.com",
            "phone_number": "+91 9876543210",
            "password": "StrongPassword123!",
        }

        serializer = RegisterSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_registration_rejects_duplicate_username(self):
        User.objects.create_user(
            username="existinguser",
            email="first@example.com",
            password="StrongPassword123!",
        )

        payload = {
            "username": "existinguser",
            "email": "second@example.com",
            "phone_number": "+91 9876543210",
            "password": "StrongPassword123!",
        }

        serializer = RegisterSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("username", serializer.errors)


class RegistrationOTPViewTests(TestCase):

    def setUp(self):
        self.client = APIClient()

    @patch(
        "apps.accounts.views.RegisterRateThrottle.allow_request",
        return_value=True,
    )
    @patch("apps.accounts.views.issue_email_otp")
    def test_registration_creates_inactive_user_and_sends_otp(
        self,
        mock_issue_otp,
        mock_throttle,
    ):
        payload = {
            "username": "otpnewuser",
            "email": "otpnewuser@example.com",
            "phone_number": "+91 9876543210",
            "password": "StrongPassword123!",
        }

        response = self.client.post(
            "/api/auth/register/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        user = User.objects.get(username="otpnewuser")

        self.assertFalse(user.is_active)
        self.assertTrue(response.data["verification_required"])

        mock_issue_otp.assert_called_once_with(
            user,
            EmailOTP.Purpose.REGISTRATION,
        )

    @patch(
        "apps.accounts.views.LoginRateThrottle.allow_request",
        return_value=True,
    )
    @patch(
        "apps.accounts.views.verify_email_otp",
        return_value=True,
    )
    def test_correct_registration_otp_activates_user(
        self,
        mock_verify_otp,
        mock_throttle,
    ):
        user = User.objects.create_user(
            username="pendinguser",
            email="pending@example.com",
            password="StrongPassword123!",
            is_active=False,
        )

        response = self.client.post(
            "/api/auth/verify-registration-otp/",
            {
                "username": "pendinguser",
                "otp": "123456",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        user.refresh_from_db()

        self.assertTrue(user.is_active)
        self.assertTrue(response.data["verified"])

        mock_verify_otp.assert_called_once_with(
            user,
            EmailOTP.Purpose.REGISTRATION,
            "123456",
        )

    @patch(
        "apps.accounts.views.RegisterRateThrottle.allow_request",
        return_value=True,
    )
    @patch("apps.accounts.views.issue_email_otp")
    def test_resend_requests_new_registration_otp(
        self,
        mock_issue_otp,
        mock_throttle,
    ):
        user = User.objects.create_user(
            username="resenduser",
            email="resend@example.com",
            password="StrongPassword123!",
            is_active=False,
        )

        response = self.client.post(
            "/api/auth/resend-registration-otp/",
            {"username": "resenduser"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        mock_issue_otp.assert_called_once_with(
            user,
            EmailOTP.Purpose.REGISTRATION,
        )
