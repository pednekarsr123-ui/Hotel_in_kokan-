
from django.contrib import admin
from django.http import HttpResponse, JsonResponse
from django.db import DatabaseError, connection
from django.views.decorators.http import require_GET
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from rest_framework.routers import DefaultRouter

from apps.hotels.views import HotelViewSet, RoomViewSet
from apps.destinations.views import DestinationViewSet
from apps.packages.views import TourPackageViewSet
from apps.activities.views import ActivityViewSet
from apps.blogs.views import BlogPostViewSet
from apps.bookings.views import BookingViewSet, NotificationViewSet
from apps.bookings.payment_views import (
    create_payment_order,
    verify_payment,
    razorpay_webhook,
)
from apps.bookings.payment_history import PaymentHistoryView
from apps.bookings.payment_receipts import PaymentReceiptPDFView
from apps.bookings.refund_views import refund_requests
from apps.partners.views import PartnerEnquiryViewSet
from apps.reviews.views import StayReviewViewSet
from apps.accounts.views import (
    register,
    login_view,
    owner_login_view,
    logout_view,
    me,
    csrf,
    verify_registration_otp,
    resend_registration_otp,
    request_password_reset_otp,
    reset_password,
)

from apps.bookings.refund_views import process_owner_refund, review_owner_refund
from apps.bookings.visibility_views import hide_dashboard_record

router = DefaultRouter()

router.register("hotels", HotelViewSet)
router.register("destinations", DestinationViewSet)
router.register("packages", TourPackageViewSet)
router.register("activities", ActivityViewSet)
router.register("blogs", BlogPostViewSet)
router.register("bookings", BookingViewSet, basename="booking")
router.register("partners", PartnerEnquiryViewSet, basename="partner")
router.register("rooms", RoomViewSet, basename="room")
router.register(
    "notifications",
    NotificationViewSet,
    basename="notification",
)
router.register("reviews", StayReviewViewSet, basename="review")


def health_check(request):
    # Liveness only: does not depend on the database.
    return HttpResponse("ok", content_type="text/plain")


@require_GET
def readiness_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return JsonResponse(
            {"status": "unavailable", "database": "unavailable"},
            status=503,
        )

    return JsonResponse({"status": "ready", "database": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health_check),
    path("ready/", readiness_check),
    path("api/", include(router.urls)),
    path("api/waterpark/", include("apps.waterpark.urls")),
    path("api/wedding-hall/", include("apps.weddinghall.urls")),
    path("api/auth/csrf/", csrf),
    path("api/auth/register/", register),
    path("api/auth/login/", login_view),
    path("api/auth/owner-login/", owner_login_view),
    path("api/auth/logout/", logout_view),
    path("api/auth/me/", me),
    path("api/auth/verify-registration-otp/", verify_registration_otp),
    path("api/auth/resend-registration-otp/", resend_registration_otp),
    path(
        "api/auth/request-password-reset-otp/",
        request_password_reset_otp,
    ),
    path(
        "api/auth/reset-password/",
        reset_password,
    ),
    path("api/payments/create-order/", create_payment_order),
    path("api/payments/verify/", verify_payment),
    path("api/payments/webhook/", razorpay_webhook),
    path("api/payments/history/", PaymentHistoryView.as_view()),
    path("api/payments/refunds/", refund_requests, name="refund-requests"),
    path("api/dashboard/hide-record/", hide_dashboard_record, name="dashboard-hide-record"),
    path("api/payments/refunds/<int:refund_id>/review/", review_owner_refund, name="refund-review"),
    path("api/payments/refunds/<int:refund_id>/process/", process_owner_refund, name="refund-process"),

    path(
        "api/payments/<int:payment_id>/receipt/",
        PaymentReceiptPDFView.as_view(),
        name="payment-receipt",
    ),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
