from datetime import date
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.hotels.models import Hotel

from .models import Booking, Notification


class NotificationEmailTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="notification_email_user",
            email="notification@example.com",
            password="Test-Password-123!",
        )
        self.hotel = Hotel.objects.create(
            name="Notification Email Test Hotel",
            slug="notification-email-test-hotel",
            location="Konkan",
            description="Test hotel for notification email delivery.",
        )
        self.booking = Booking.objects.create(
            user=self.user,
            hotel=self.hotel,
            check_in=date(2030, 1, 10),
            check_out=date(2030, 1, 11),
            guests=1,
            total_amount="1000.00",
            advance_amount="500.00",
            balance_amount="500.00",
            status="pending",
        )
        mail.outbox = []

    @override_settings(
        SEND_TRANSACTIONAL_NOTIFICATION_EMAILS=True,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="Hotel in Konkan <no-reply@example.com>",
    )
    def test_new_notification_is_emailed_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            Notification.objects.create(
                recipient=self.user,
                booking=self.booking,
                notification_type="booking_request",
                title="New booking request",
                message="A booking request was received.",
            )

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("New booking request", mail.outbox[0].subject)
        self.assertIn("Booking: #", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["notification@example.com"])

    @override_settings(
        SEND_TRANSACTIONAL_NOTIFICATION_EMAILS=False,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_notification_email_is_disabled_by_default(self):
        with self.captureOnCommitCallbacks(execute=True):
            Notification.objects.create(
                recipient=self.user,
                booking=self.booking,
                notification_type="booking_request",
                title="New booking request",
                message="A booking request was received.",
            )

        self.assertEqual(len(mail.outbox), 0)

    @override_settings(
        SEND_TRANSACTIONAL_NOTIFICATION_EMAILS=True,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    @patch("apps.bookings.notification_emails.send_mail", side_effect=OSError("mail server unavailable"))
    def test_email_failure_does_not_break_notification_creation(self, mock_send):
        with self.captureOnCommitCallbacks(execute=True):
            notification = Notification.objects.create(
                recipient=self.user,
                booking=self.booking,
                notification_type="booking_request",
                title="New booking request",
                message="A booking request was received.",
            )

        self.assertTrue(
            Notification.objects.filter(pk=notification.pk).exists()
        )
        mock_send.assert_called_once()
