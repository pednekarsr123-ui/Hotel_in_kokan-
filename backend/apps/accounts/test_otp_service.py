
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import EmailOTP
from .otp_service import (
    OTPCooldownError,
    issue_email_otp,
    verify_email_otp,
)

User = get_user_model()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
)
class OTPServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="otp_test_user",
            email="otp-test@example.com",
            password="TestPassword123!",
        )

    @patch("apps.accounts.otp_service.generate_otp")
    def test_otp_is_emailed_and_stored_as_hash(self, mock_generate):
        mock_generate.return_value = "123456"

        otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("123456", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

        self.assertNotEqual(otp.code_hash, "123456")
        self.assertTrue(check_password("123456", otp.code_hash))

    @patch("apps.accounts.otp_service.generate_otp")
    def test_correct_otp_is_accepted_once(self, mock_generate):
        mock_generate.return_value = "123456"

        issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        result = verify_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
            "123456",
        )

        self.assertTrue(result)

        second_result = verify_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
            "123456",
        )

        self.assertFalse(second_result)

    @patch("apps.accounts.otp_service.generate_otp")
    def test_incorrect_otp_increments_attempts(self, mock_generate):
        mock_generate.return_value = "123456"

        otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        result = verify_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
            "000000",
        )

        otp.refresh_from_db()

        self.assertFalse(result)
        self.assertEqual(otp.attempts, 1)

    @patch("apps.accounts.otp_service.generate_otp")
    def test_five_incorrect_attempts_consume_otp(self, mock_generate):
        mock_generate.return_value = "123456"

        otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        for _ in range(5):
            verify_email_otp(
                self.user,
                EmailOTP.Purpose.REGISTRATION,
                "000000",
            )

        otp.refresh_from_db()

        self.assertEqual(otp.attempts, 5)
        self.assertIsNotNone(otp.consumed_at)

        self.assertFalse(
            verify_email_otp(
                self.user,
                EmailOTP.Purpose.REGISTRATION,
                "123456",
            )
        )

    @patch("apps.accounts.otp_service.generate_otp")
    def test_expired_otp_is_rejected(self, mock_generate):
        mock_generate.return_value = "123456"

        otp = issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        otp.expires_at = timezone.now() - timedelta(minutes=1)
        otp.save(update_fields=["expires_at"])

        result = verify_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
            "123456",
        )

        self.assertFalse(result)

    @patch("apps.accounts.otp_service.generate_otp")
    def test_resend_cooldown_is_enforced(self, mock_generate):
        mock_generate.return_value = "123456"

        issue_email_otp(
            self.user,
            EmailOTP.Purpose.REGISTRATION,
        )

        with self.assertRaises(OTPCooldownError):
            issue_email_otp(
                self.user,
                EmailOTP.Purpose.REGISTRATION,
            )
