from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import (
    Booking,
    DashboardRecordVisibility,
    Notification,
    Payment,
    RefundRequest,
)


TERMINAL_BOOKING_STATUSES = {"rejected", "cancelled", "expired"}
TERMINAL_REFUND_STATUSES = {"rejected", "succeeded", "failed"}


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def hide_dashboard_record(request):
    record_type = request.data.get("record_type")
    record_id_value = request.data.get("record_id")

    valid_types = {value for value, _label in DashboardRecordVisibility.RECORD_TYPES}
    if not isinstance(record_type, str) or record_type not in valid_types:
        return Response(
            {"record_type": "Choose notification, booking, payment or refund."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(record_id_value, bool):
        record_id = None
    else:
        try:
            record_id = int(record_id_value)
        except (TypeError, ValueError):
            record_id = None

    if not record_id or record_id < 1:
        return Response(
            {"record_id": "Enter a valid positive record ID."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = request.user
    allowed = False

    if record_type == "notification":
        record = get_object_or_404(Notification, pk=record_id)
        allowed = record.recipient_id == user.pk

    elif record_type == "booking":
        record = get_object_or_404(
            Booking.objects.select_related("hotel"),
            pk=record_id,
        )
        is_customer = record.user_id == user.pk
        is_owner = record.hotel.owner_id == user.pk

        if record.status in TERMINAL_BOOKING_STATUSES:
            allowed = is_customer or is_owner
        elif (
            is_customer
            and record.status == "confirmed"
            and record.check_out <= timezone.localdate()
        ):
            allowed = True

    elif record_type == "payment":
        record = get_object_or_404(
            Payment.objects.select_related("booking__hotel"),
            pk=record_id,
        )
        allowed = (
            record.user_id == user.pk
            or record.booking.hotel.owner_id == user.pk
        )

    elif record_type == "refund":
        record = get_object_or_404(
            RefundRequest.objects.select_related(
                "payment__booking__hotel"
            ),
            pk=record_id,
        )
        is_customer = record.requester_id == user.pk
        is_owner = record.payment.booking.hotel.owner_id == user.pk
        allowed = (
            record.status in TERMINAL_REFUND_STATUSES
            and (is_customer or is_owner)
        )

    if not allowed:
        return Response(
            {
                "detail": (
                    "This record cannot be cleared from your dashboard. "
                    "Active reservations and refunds remain visible."
                )
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    _visibility, created = DashboardRecordVisibility.objects.get_or_create(
        user=user,
        record_type=record_type,
        record_id=record_id,
    )

    return Response(
        {
            "detail": "Record hidden from your dashboard.",
            "record_type": record_type,
            "record_id": record_id,
            "hidden": True,
        },
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )
