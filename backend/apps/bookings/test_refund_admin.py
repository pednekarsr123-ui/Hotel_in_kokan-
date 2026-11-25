
from decimal import Decimal
from datetime import timedelta

from django.contrib.admin import AdminSite
from django.contrib.auth.models import Permission
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .admin import RefundRequestAdmin
from .models import Booking, Payment, RefundRequest


class RefundRequestAdminTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username="refund_admin_staff",
            email="refund_admin_staff@example.com",
            password="Strong-Test-Password-123!",
            is_staff=True,
        )

        self.customer = User.objects.create_user(
            username="refund_admin_customer",
            email="refund_admin_customer@example.com",
            password="Strong-Test-Password-123!",
        )

        self.hotel = Hotel.objects.create(
            name="Refund Admin Test Hotel",
            location="Konkan",
            owner=self.customer,
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Refund Admin Test Room",
            price_per_night=Decimal("2000.00"),
            max_guests=2,
            total_rooms=3,
            is_active=True,
        )

        self.booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-01-10",
            check_out="2030-01-12",
            guests=2,
            room_count=1,
            total_amount=Decimal("4000.00"),
            advance_amount=Decimal("2000.00"),
            balance_amount=Decimal("2000.00"),
            status="confirmed",
            hold_expires_at=timezone.now() + timedelta(minutes=30),
        )

        self.payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider_order_id="refund_admin_order_123",
            provider_payment_id="refund_admin_payment_123",
            amount=Decimal("2000.00"),
            currency="INR",
            status="captured",
        )

        self.refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Testing admin refund review workflow.",
            status="pending",
        )

        self.site = AdminSite()
        self.admin = RefundRequestAdmin(RefundRequest, self.site)
        self.factory = RequestFactory()

    def grant_refund_review_permission(self):
        permission = Permission.objects.get(
            codename="change_refundrequest",
            content_type__app_label="bookings",
            content_type__model="refundrequest",
        )
        self.staff.user_permissions.add(permission)

    def get_admin_request(self):
        request = self.factory.post("/admin/")

        SessionMiddleware(lambda req: None).process_request(request)
        request.session.save()

        MessageMiddleware(lambda req: None).process_request(request)

        request.user = self.staff
        return request

    def test_staff_can_approve_pending_refund(self):
        self.grant_refund_review_permission()
        request = self.get_admin_request()

        self.admin.approve_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "approved")
        self.assertEqual(self.refund.reviewed_by, self.staff)
        self.assertIsNotNone(self.refund.reviewed_at)

    def test_staff_can_reject_pending_refund(self):
        self.grant_refund_review_permission()
        request = self.get_admin_request()

        self.admin.reject_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "rejected")
        self.assertEqual(self.refund.reviewed_by, self.staff)
        self.assertIsNotNone(self.refund.reviewed_at)

    def test_approved_refund_is_not_processed_automatically(self):
        self.grant_refund_review_permission()
        request = self.get_admin_request()

        self.admin.approve_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "approved")
        self.assertIsNone(self.refund.provider_refund_id)
        self.assertIsNone(self.refund.processed_at)

    def test_rejected_refund_cannot_be_approved_again(self):
        self.grant_refund_review_permission()

        self.refund.status = "rejected"
        self.refund.reviewed_by = self.staff
        self.refund.reviewed_at = timezone.now()
        self.refund.save()

        request = self.get_admin_request()

        self.admin.approve_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "rejected")

    def test_approved_refund_cannot_be_rejected_again(self):
        self.grant_refund_review_permission()

        self.refund.status = "approved"
        self.refund.reviewed_by = self.staff
        self.refund.reviewed_at = timezone.now()
        self.refund.save()

        request = self.get_admin_request()

        self.admin.reject_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "approved")

    def test_staff_without_change_permission_cannot_access_refund_admin(self):
        request = self.get_admin_request()

        self.assertFalse(
            self.admin.has_change_permission(request)
        )

    def test_staff_with_change_permission_can_access_refund_admin(self):
        self.grant_refund_review_permission()
        request = self.get_admin_request()

        self.assertTrue(
            self.admin.has_change_permission(request)
        )

    def test_superuser_can_access_refund_admin(self):
        self.staff.is_superuser = True
        self.staff.save()

        request = self.get_admin_request()

        self.assertTrue(
            self.admin.has_change_permission(request)
        )

    def test_requester_cannot_approve_own_refund(self):
        self.grant_refund_review_permission()

        self.refund.requester = self.staff
        self.refund.save(update_fields=["requester"])

        request = self.get_admin_request()

        self.admin.approve_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "pending")
        self.assertIsNone(self.refund.reviewed_by)

    def test_requester_cannot_reject_own_refund(self):
        self.grant_refund_review_permission()

        self.refund.requester = self.staff
        self.refund.save(update_fields=["requester"])

        request = self.get_admin_request()

        self.admin.reject_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "pending")
        self.assertIsNone(self.refund.reviewed_by)

    def test_unauthorized_staff_cannot_directly_approve_refund(self):
        request = self.get_admin_request()

        self.admin.approve_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "pending")
        self.assertIsNone(self.refund.reviewed_by)

    def test_unauthorized_staff_cannot_directly_reject_refund(self):
        request = self.get_admin_request()

        self.admin.reject_refund_requests(
            request,
            RefundRequest.objects.filter(pk=self.refund.pk),
        )

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "pending")
        self.assertIsNone(self.refund.reviewed_by)
