from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase, override_settings

from apps.accounts.models import User
from apps.hotels.models import Hotel
from apps.bookings.models import Booking, Notification
from apps.bookings.notification_sms import (
    _normalise_indian_mobile,
    send_notification_sms,
)
from datetime import date


class IndianMobileNormalisationTests(SimpleTestCase):
    def test_accepts_ten_digit_indian_mobile(self):
        self.assertEqual(_normalise_indian_mobile("9876543210"), "919876543210")

    def test_accepts_country_code_and_leading_zero(self):
        self.assertEqual(_normalise_indian_mobile("+91 98765 43210"), "919876543210")
        self.assertEqual(_normalise_indian_mobile("09876543210"), "919876543210")

    def test_rejects_invalid_or_non_indian_number(self):
        self.assertEqual(_normalise_indian_mobile("12345"), "")
        self.assertEqual(_normalise_indian_mobile("+1 202 555 0100"), "")


class NotificationSMSTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="sms_notification_user",
            email="sms@example.com",
            phone_number="9876543210",
            password="Test-Password-123!",
        )
        self.hotel = Hotel.objects.create(
            name="SMS Test Hotel",
            slug="sms-test-hotel",
            location="Konkan",
            description="SMS test hotel",
        )
        self.booking = Booking.objects.create(
            user=self.user, hotel=self.hotel,
            check_in=date(2030, 1, 10), check_out=date(2030, 1, 11), guests=1,
        )
        self.notification = Notification.objects.create(
            recipient=self.user, booking=self.booking,
            notification_type="booking_request",
            title="Test notification", message="A test notification.",
        )

    @override_settings(SEND_TRANSACTIONAL_NOTIFICATION_SMS=False)
    @patch("apps.bookings.notification_sms.requests.post")
    def test_sms_is_disabled_by_default(self, mock_post):
        self.assertFalse(send_notification_sms(self.notification.pk))
        mock_post.assert_not_called()

    @override_settings(
        SEND_TRANSACTIONAL_NOTIFICATION_SMS=True,
        MSG91_AUTH_KEY="test-auth-key",
        MSG91_FLOW_ID="test-flow-id",
        MSG91_SENDER_ID="HIKONK",
    )
    @patch("apps.bookings.notification_sms.requests.post")
    def test_sends_generic_sms_using_configured_msg91_flow(self, mock_post):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"type": "success"}
        mock_post.return_value = response

        self.assertTrue(send_notification_sms(self.notification.pk))
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], "https://control.msg91.com/api/v5/flow/")
        self.assertEqual(kwargs["json"]["flow_id"], "test-flow-id")
        self.assertEqual(kwargs["json"]["sender"], "HIKONK")
        self.assertEqual(kwargs["json"]["mobiles"], "919876543210")
        self.assertEqual(kwargs["headers"]["authkey"], "test-auth-key")
