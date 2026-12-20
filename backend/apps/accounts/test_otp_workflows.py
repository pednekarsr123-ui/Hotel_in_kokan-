from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.hashers import check_password
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import EmailOTP, User
from apps.accounts.otp_service import (
    OTPDeliveryError,
    OTPCooldownError,
    issue_email_otp,
    verify_email_otp,
)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
)
class OTPWorkflowTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            username="otpworkflowuser",
            email="otpworkflow@example.com",
            password="ExistingStrongPassword123!",
        )

    @patch(
        "apps.accounts.views.RegisterRateThrottle.allow_request",
        return_value=True,
    )
    @patch(
        "apps.accounts.views.issue_email_otp",
        side_effect=OTPDeliveryError("Email delivery failed."),
    )
    def test_registration_email_failure_removes_pending_user(
        self,
        mock_issue,
        mock_throttle,
    ):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "deliveryfailure",
                "email": "deliveryfailure@example.com",
                "phone_number": "+91 9876543210",
                "password": "StrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 503)
        self.assertFalse(
            User.objects.filter(username="deliveryfailure").exists()
        )
        mock_issue.assert_called_once()

    @patch(
        "apps.accounts.views.RegisterRateThrottle.allow_request",
        return_value=True,
    )
    @patch(
        "apps.accounts.views.issue_email_otp",
        side_effect=OTPCooldownError("Wait before retrying."),
    )
    def test_registration_resend_returns_cooldown_response(
        self,
        mock_issue,
        mock_throttle,
    ):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.client.post(
            "/api/auth/resend-registration-otp/",
            {"username": self.user.username},
            format="json",
        )

        self.assertEqual(response.status_code, 429)
        mock_issue.assert_called_once()

    @patch(
        "apps.accounts.views.PasswordResetRateThrottle.allow_request",
        return_value=True,
    )
    @patch(
        "apps.accounts.otp_service.generate_otp",
        return_value="123456",
    )
    def test_password_reset_request_sends_otp(
        self,
        mock_generate,
        mock_throttle,
    ):
        response = self.client.post(
            "/api/auth/request-password-reset-otp/",
            {
                "username": self.user.username,
                "email": self.user.email,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("123456", mail.outbox[0].body)

        self.assertTrue(
            EmailOTP.objects.filter(
                user=self.user,
                purpose=EmailOTP.Purpose.PASSWORD_RESET,
            ).exists()
        )

    @patch(
        "apps.accounts.otp_service.generate_otp",
        return_value="123456",
    )
    def test_successful_password_reset(self, mock_generate):
        issue_email_otp(
            self.user,
            EmailOTP.Purpose.PASSWORD_RESET,
        )

        response = self.client.post(
            "/api/auth/reset-password/",
            {
                "username": self.user.username,
                "email": self.user.email,
                "otp": "123456",
                "new_password": "NewStrongPassword456!",
                "confirm_password": "NewStrongPassword456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.user.refresh_from_db()

        self.assertTrue(
            check_password(
                "NewStrongPassword456!",
                self.user.password,
            )
        )

        otp = EmailOTP.objects.get(
            user=self.user,
            purpose=EmailOTP.Purpose.PASSWORD_RESET,
        )

        self.assertIsNotNone(otp.consumed_at)

    @patch(
        "apps.accounts.otp_service.generate_otp",
        return_value="123456",
    )
    def test_invalid_password_reset_otp_is_rejected(
        self,
        mock_generate,
    ):
        otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.PASSWORD_RESET,
        )

        response = self.client.post(
            "/api/auth/reset-password/",
            {
                "username": self.user.username,
                "email": self.user.email,
                "otp": "000000",
                "new_password": "NewStrongPassword456!",
                "confirm_password": "NewStrongPassword456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        otp.refresh_from_db()
        self.assertEqual(otp.attempts, 1)

        self.user.refresh_from_db()
        self.assertTrue(
            self.user.check_password("ExistingStrongPassword123!")
        )

    @patch(
        "apps.accounts.otp_service.generate_otp",
        return_value="123456",
    )
    def test_password_mismatch_is_rejected(self, mock_generate):
        issue_email_otp(
            self.user,
            EmailOTP.Purpose.PASSWORD_RESET,
        )

        response = self.client.post(
            "/api/auth/reset-password/",
            {
                "username": self.user.username,
                "email": self.user.email,
                "otp": "123456",
                "new_password": "NewStrongPassword456!",
                "confirm_password": "DifferentStrongPassword789!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.user.refresh_from_db()
        self.assertTrue(
            self.user.check_password("ExistingStrongPassword123!")
        )

    @patch(
        "apps.accounts.otp_service.generate_otp",
        side_effect=["123456", "654321"],
    )
    def test_new_successfully_sent_otp_invalidates_previous_otp(
        self,
        mock_generate,
    ):
        first_otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        EmailOTP.objects.filter(pk=first_otp.pk).update(
            created_at=timezone.now() - timedelta(seconds=61)
        )

        second_otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        first_otp.refresh_from_db()

        self.assertIsNotNone(first_otp.consumed_at)
        self.assertIsNone(second_otp.consumed_at)

        self.assertFalse(
            verify_email_otp(
                self.user,
                EmailOTP.Purpose.REGISTRATION,
                "123456",
            )
        )

        self.assertTrue(
            verify_email_otp(
                self.user,
                EmailOTP.Purpose.REGISTRATION,
                "654321",
            )
        )

    @patch(
        "apps.accounts.otp_service.generate_otp",
        return_value="123456",
    )
    def test_registration_otp_cannot_verify_password_reset(
        self,
        mock_generate,
    ):
        issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        result = verify_email_otp(
            self.user,
            EmailOTP.Purpose.PASSWORD_RESET,
            "123456",
        )

        self.assertFalse(result)


    @patch(
        "apps.accounts.views.PasswordResetRateThrottle.allow_request",
        return_value=True,
    )
    def test_unknown_account_gets_generic_password_reset_response(
        self,
        mock_throttle,
    ):
        response = self.client.post(
            "/api/auth/request-password-reset-otp/",
            {
                "username": "unknownaccount",
                "email": "unknown@example.com",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("If an active account exists", response.data["detail"])
        self.assertEqual(len(mail.outbox), 0)

    @patch(
        "apps.accounts.views.PasswordResetRateThrottle.allow_request",
        return_value=True,
    )
    @patch(
        "apps.accounts.views.issue_email_otp",
        side_effect=OTPDeliveryError("Email delivery failed."),
    )
    def test_email_delivery_failure_gets_generic_response(
        self,
        mock_issue,
        mock_throttle,
    ):
        response = self.client.post(
            "/api/auth/request-password-reset-otp/",
            {
                "username": self.user.username,
                "email": self.user.email,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("If an active account exists", response.data["detail"])
        mock_issue.assert_called_once()

    @patch(
        "apps.accounts.otp_service.generate_otp",
        return_value="123456",
    )
    def test_expired_password_reset_otp_is_rejected(
        self,
        mock_generate,
    ):
        otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.PASSWORD_RESET,
        )

        EmailOTP.objects.filter(pk=otp.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        response = self.client.post(
            "/api/auth/reset-password/",
            {
                "username": self.user.username,
                "email": self.user.email,
                "otp": "123456",
                "new_password": "NewStrongPassword456!",
                "confirm_password": "NewStrongPassword456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.user.refresh_from_db()
        self.assertTrue(
            self.user.check_password("ExistingStrongPassword123!")
        )
