from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from .booking_services import (
    WaterparkBookingError,
    approve_waterpark_booking,
    expire_pending_requests_for_slot,
    get_slot_start_datetime,
)
from .models import (
    WaterparkBooking,
    WaterparkPackage,
    WaterparkSettings,
    WaterparkSlot,
)
from .serializers import WaterparkSlotSerializer


class WaterparkPublicSettingsTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_public_settings_are_available_without_login(self):
        response = self.client.get("/api/waterpark/settings/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["booking_enabled"])
        self.assertEqual(response.data["age_restrictions"], "")
        self.assertEqual(response.data["visitor_instructions"], "")

    def test_public_settings_return_saved_owner_values(self):
        WaterparkSettings.objects.update_or_create(
            pk=1,
            defaults={
                "booking_enabled": True,
                "age_restrictions": "Owner configured age information",
                "visitor_instructions": "Follow the posted visitor rules",
            },
        )

        response = self.client.get("/api/waterpark/settings/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["booking_enabled"])
        self.assertEqual(
            response.data["age_restrictions"],
            "Owner configured age information",
        )
        self.assertEqual(
            response.data["visitor_instructions"],
            "Follow the posted visitor rules",
        )


class WaterparkOwnerImagePermissionTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_anonymous_user_cannot_list_owner_images(self):
        response = self.client.get("/api/waterpark/owner/images/")

        self.assertIn(response.status_code, [401, 403])

    def test_anonymous_user_cannot_upload_owner_images(self):
        response = self.client.post(
            "/api/waterpark/owner/images/",
            {},
            format="multipart",
        )

        self.assertIn(response.status_code, [401, 403])


class WaterparkPaymentDeadlineAndCapacityTests(TestCase):
    def setUp(self):
        User = get_user_model()

        self.customer = User.objects.create_user(
            username="waterpark_test_customer",
            email="waterpark_customer@example.com",
            password="test-password",
        )

        self.manager = User.objects.create_user(
            username="waterpark_test_manager",
            email="waterpark_manager@example.com",
            password="test-password",
        )

        self.package = WaterparkPackage.objects.create(
            name="Test Waterpark Package",
            slug="test-waterpark-package",
            description="Test package",
            price_per_person=Decimal("500.00"),
            is_active=True,
        )

        WaterparkSettings.objects.create(
            pk=1,
            booking_enabled=True,
            pending_request_expiry_hours=6,
        )

        future_slot_date = timezone.localdate() + timedelta(days=2)

        self.slot = WaterparkSlot.objects.create(
            date=future_slot_date,
            start_time=time(10, 0),
            end_time=time(12, 0),
            max_people=20,
            max_groups=8,
            is_active=True,
        )

    def create_booking(
        self,
        *,
        status=WaterparkBooking.Status.PENDING,
        ticket_count=1,
        reservation_expires_at=None,
    ):
        return WaterparkBooking.objects.create(
            customer=self.customer,
            package=self.package,
            slot=self.slot,
            ticket_count=ticket_count,
            unit_price=Decimal("500.00"),
            total_amount=Decimal("500.00") * ticket_count,
            status=status,
            reservation_expires_at=reservation_expires_at,
        )

    def test_approval_sets_twenty_hour_payment_deadline(self):
        booking = self.create_booking()

        approved = approve_waterpark_booking(
            booking_id=booking.pk,
            manager=self.manager,
        )

        expected_deadline = (
            approved.reviewed_at + timedelta(hours=20)
        )

        self.assertEqual(
            approved.status,
            WaterparkBooking.Status.AWAITING_PAYMENT,
        )
        self.assertEqual(
            approved.reservation_expires_at,
            expected_deadline,
        )
        self.assertEqual(approved.reviewed_by, self.manager)

    def test_approval_deadline_is_capped_at_slot_start(self):
        soon_start = timezone.localtime(
            timezone.now() + timedelta(hours=8)
        )

        self.slot.date = soon_start.date()
        self.slot.start_time = soon_start.time().replace(
            second=0,
            microsecond=0,
        )
        self.slot.end_time = (
            soon_start + timedelta(hours=2)
        ).time().replace(second=0, microsecond=0)
        self.slot.save()

        booking = self.create_booking()

        approved = approve_waterpark_booking(
            booking_id=booking.pk,
            manager=self.manager,
        )

        self.assertEqual(
            approved.reservation_expires_at,
            get_slot_start_datetime(self.slot),
        )
        self.assertLess(
            approved.reservation_expires_at,
            approved.reviewed_at + timedelta(hours=20),
        )

    def test_approval_is_blocked_after_slot_has_started(self):
        self.slot.date = timezone.localdate() - timedelta(days=1)
        self.slot.start_time = time(10, 0)
        self.slot.end_time = time(12, 0)
        self.slot.save()

        booking = self.create_booking()

        with self.assertRaises(WaterparkBookingError):
            approve_waterpark_booking(
                booking_id=booking.pk,
                manager=self.manager,
            )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            WaterparkBooking.Status.PENDING,
        )
        self.assertIsNone(booking.reviewed_at)
        self.assertIsNone(booking.reviewed_by)

    def test_expiry_releases_pending_and_unpaid_reservations(self):
        past_deadline = timezone.now() - timedelta(minutes=1)

        pending = self.create_booking(
            status=WaterparkBooking.Status.PENDING,
            reservation_expires_at=past_deadline,
        )

        awaiting_payment = self.create_booking(
            status=WaterparkBooking.Status.AWAITING_PAYMENT,
            reservation_expires_at=past_deadline,
        )

        confirmed = self.create_booking(
            status=WaterparkBooking.Status.CONFIRMED,
            reservation_expires_at=past_deadline,
        )

        expired_count = expire_pending_requests_for_slot(self.slot)

        self.assertEqual(expired_count, 2)

        pending.refresh_from_db()
        awaiting_payment.refresh_from_db()
        confirmed.refresh_from_db()

        self.assertEqual(
            pending.status,
            WaterparkBooking.Status.EXPIRED,
        )
        self.assertEqual(
            awaiting_payment.status,
            WaterparkBooking.Status.EXPIRED,
        )
        self.assertEqual(
            confirmed.status,
            WaterparkBooking.Status.CONFIRMED,
        )

    def test_capacity_ignores_expired_but_counts_confirmed_and_unexpired(self):
        past_deadline = timezone.now() - timedelta(minutes=1)
        future_deadline = timezone.now() + timedelta(hours=2)

        self.create_booking(
            status=WaterparkBooking.Status.PENDING,
            ticket_count=3,
            reservation_expires_at=past_deadline,
        )

        self.create_booking(
            status=WaterparkBooking.Status.AWAITING_PAYMENT,
            ticket_count=4,
            reservation_expires_at=past_deadline,
        )

        self.create_booking(
            status=WaterparkBooking.Status.CONFIRMED,
            ticket_count=5,
            reservation_expires_at=past_deadline,
        )

        self.create_booking(
            status=WaterparkBooking.Status.PENDING,
            ticket_count=2,
            reservation_expires_at=None,
        )

        self.create_booking(
            status=WaterparkBooking.Status.AWAITING_PAYMENT,
            ticket_count=1,
            reservation_expires_at=future_deadline,
        )

        serialized = WaterparkSlotSerializer(self.slot).data

        # Reserved people: confirmed 5 + pending without expiry 2
        # + awaiting payment with future expiry 1 = 8.
        self.assertEqual(serialized["available_people"], 12)

        # Three bookings still reserve a group.
        self.assertEqual(serialized["available_groups"], 5)

