import logging
from decimal import Decimal, InvalidOperation
from datetime import timedelta

from django.db import transaction
from django.db.models import Q, Sum

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from django.utils import timezone


from .models import Payment, RefundRequest
from apps.waterpark.permissions import is_waterpark_manager
from .visibility import hidden_record_ids
from .refund_utils import (
    REFUND_SUCCESS_MESSAGE,
    submit_or_refresh_provider_refund,
    RefundProcessingError,
)

logger = logging.getLogger(__name__)

# These states reserve refundable balance while a request is awaiting completion.
RESERVED_REFUND_STATUSES = ("pending", "approved", "processing")
def _booking_details(payment):
    if payment.hall_booking_id:
        booking = payment.hall_booking
        slot = booking.slot
        return {
            "booking_type": "wedding_hall", "booking_id": booking.pk,
            "hotel_name": booking.hall.hotel.name, "hall_booking_id": booking.pk,
            "hall_name": booking.hall.title, "event_type": booking.event_type,
            "expected_guests": booking.expected_guests, "waterpark_booking_id": None,
            "waterpark_reference": None, "package_name": None, "ticket_count": None,
            "slot_date": slot.date, "slot_start_time": slot.start_time, "slot_end_time": slot.end_time,
        }
    if payment.waterpark_booking_id:
        booking = payment.waterpark_booking
        slot = booking.slot
        return {
            "booking_type": "waterpark", "booking_id": booking.pk, "hotel_name": None,
            "waterpark_booking_id": booking.pk, "waterpark_reference": str(booking.reference),
            "package_name": booking.package.name, "ticket_count": booking.ticket_count,
            "slot_date": slot.date, "slot_start_time": slot.start_time, "slot_end_time": slot.end_time,
        }
    booking = payment.booking
    return {
        "booking_type": "hotel", "booking_id": booking.pk, "hotel_name": booking.hotel.name,
        "waterpark_booking_id": None, "waterpark_reference": None, "package_name": None,
        "ticket_count": None, "slot_date": None, "slot_start_time": None, "slot_end_time": None,
    }

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def refund_requests(request):
    if request.method == "GET":
        queryset = RefundRequest.objects.select_related(
            "payment",
            "payment__booking",
            "payment__booking__hotel",
            "payment__waterpark_booking",
            "payment__waterpark_booking__package",
            "payment__waterpark_booking__slot",
            "payment__hall_booking", "payment__hall_booking__hall__hotel",
            "payment__hall_booking__slot",
            "requester",
            "reviewed_by",
        )

        user = request.user

        if not (user.is_staff or user.is_superuser):
            access_filter = Q(requester=user) | Q(payment__booking__hotel__owner=user) | Q(payment__hall_booking__hall__hotel__owner=user)
            if is_waterpark_manager(user):
                access_filter |= Q(payment__waterpark_booking__isnull=False)
            queryset = queryset.filter(access_filter)

        queryset = queryset.exclude(
            pk__in=hidden_record_ids(user, "refund")
        )

        results = []

        for refund in queryset[:100]:
            results.append({
                "id": refund.id,
                "payment_id": refund.payment_id,
                **_booking_details(refund.payment),
                "requester_id": refund.requester_id,
                "requester_name": refund.requester.username,
                "amount": str(refund.amount),
                "reason": refund.reason,
                "status": refund.status,
                "completion_message": (
                    REFUND_SUCCESS_MESSAGE if refund.status == "succeeded" else ""
                ),
                "provider_refund_id": refund.provider_refund_id,
                "review_notes": refund.review_notes,
                "requested_at": refund.requested_at,
                "reviewed_at": refund.reviewed_at,
                "processed_at": refund.processed_at,
            })

        return Response(results)

    payment_id = request.data.get("payment_id")
    amount_value = request.data.get("amount")
    reason = request.data.get("reason", "")

    if not payment_id:
        return Response(
            {"payment_id": "Payment ID is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        payment_id = int(payment_id)

        if payment_id <= 0:
            raise ValueError

    except (ValueError, TypeError):
        return Response(
            {"payment_id": "Enter a valid payment ID."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        amount = Decimal(str(amount_value))

        if not amount.is_finite() or amount < Decimal("1.00"):
            raise InvalidOperation

        if amount.as_tuple().exponent < -2:
            return Response(
                {"amount": "Amount cannot have more than two decimal places."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    except (InvalidOperation, ValueError, TypeError):
        return Response(
            {"amount": "Enter a valid refund amount of at least INR 1.00."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not isinstance(reason, str):
        return Response(
            {"reason": "Reason must be text."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    reason = reason.strip()

    if len(reason) < 10:
        return Response(
            {"reason": "Please provide a reason of at least 10 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if len(reason) > 2000:
        return Response(
            {"reason": "Reason cannot exceed 2000 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        with transaction.atomic():
            payment = Payment.objects.select_related(
                "booking", "waterpark_booking", "hall_booking"
            ).select_for_update(of=("self",)).get(
                pk=payment_id,
                user=request.user,
            )

            if payment.status != "captured":
                return Response(
                    {"detail": "Refunds can only be requested for captured payments."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            related_booking = (
                payment.hall_booking if payment.hall_booking_id
                else (payment.waterpark_booking if payment.waterpark_booking_id else payment.booking)
            )
            if related_booking is None:
                return Response(
                    {"error": "The payment is not linked to a valid booking."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            refund_deadline = related_booking.created_at + timedelta(days=5)
            if timezone.now() > refund_deadline:
                return Response(
                    {
                        "detail": (
                            "Refund requests must be submitted within "
                            "5 days of the booking date."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            reserved_total = RefundRequest.objects.filter(
                payment=payment,
                status__in=RESERVED_REFUND_STATUSES,
            ).aggregate(
                total=Sum("amount")
            )["total"] or Decimal("0.00")

            refundable_balance = payment.amount - reserved_total

            if amount > refundable_balance:
                return Response(
                    {
                        "detail": "Refund amount exceeds the remaining refundable balance.",
                        "payment_amount": str(payment.amount),
                        "already_reserved": str(reserved_total),
                        "remaining_refundable": str(max(
                            refundable_balance,
                            Decimal("0.00"),
                        )),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            duplicate = RefundRequest.objects.filter(
                payment=payment,
                requester=request.user,
                amount=amount,
                reason=reason,
                status="pending",
            ).exists()

            if duplicate:
                return Response(
                    {"detail": "An identical pending refund request already exists."},
                    status=status.HTTP_409_CONFLICT,
                )

            refund = RefundRequest.objects.create(
                payment=payment,
                requester=request.user,
                amount=amount,
                reason=reason,
                status="pending",
            )

            return Response(
                {
                    "detail": "Refund request submitted for review.",
                    "refund": {
                        "id": refund.id,
                        "payment_id": refund.payment_id,
                        "amount": str(refund.amount),
                        "reason": refund.reason,
                        "status": refund.status,
                        "requested_at": refund.requested_at,
                    },
                },
                status=status.HTTP_201_CREATED,
            )

    except Payment.DoesNotExist:
        return Response(
            {"detail": "Payment not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

def _owner_refund_queryset(user):
    queryset = RefundRequest.objects.select_related(
            "payment",
            "payment__booking",
            "payment__booking__hotel",
            "payment__waterpark_booking",
            "payment__waterpark_booking__package",
            "payment__waterpark_booking__slot",
            "payment__hall_booking", "payment__hall_booking__hall__hotel",
            "payment__hall_booking__slot",
            "requester",
            "reviewed_by",
        )
    if user.is_staff or user.is_superuser:
        return queryset
    access_filter = Q(payment__booking__hotel__owner=user) | Q(payment__hall_booking__hall__hotel__owner=user)
    if is_waterpark_manager(user):
        access_filter |= Q(payment__waterpark_booking__isnull=False)
    return queryset.filter(access_filter)


def _refund_payload(refund):
    return {
        "id": refund.pk,
        "payment_id": refund.payment_id,
        **_booking_details(refund.payment),
        "amount": str(refund.amount),
        "reason": refund.reason,
        "status": refund.status,
        "completion_message": (
            REFUND_SUCCESS_MESSAGE if refund.status == "succeeded" else ""
        ),
        "review_notes": refund.review_notes,
        "requested_at": refund.requested_at,
        "reviewed_at": refund.reviewed_at,
        "processed_at": refund.processed_at,
        "provider_refund_id": refund.provider_refund_id,
        "requester_id": refund.requester_id,
    }


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def review_owner_refund(request, refund_id):
    action = request.data.get("action")
    if action not in ("approve", "reject"):
        return Response({"detail": "Action must be approve or reject."},
                        status=status.HTTP_400_BAD_REQUEST)
    notes = request.data.get("review_notes", "")
    if not isinstance(notes, str) or len(notes.strip()) > 2000:
        return Response({"detail": "Review notes must be text of at most 2000 characters."},
                        status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        refund = (_owner_refund_queryset(request.user).select_for_update(of=("self",))
                  .filter(pk=refund_id).first())
        if refund is None:
            return Response({"detail": "Refund request not found."},
                            status=status.HTTP_404_NOT_FOUND)
        if refund.requester_id == request.user.id:
            return Response({"detail": "You cannot review your own refund request."},
                            status=status.HTTP_403_FORBIDDEN)
        if refund.status != "pending":
            return Response({"detail": "Only pending refund requests can be reviewed."},
                            status=status.HTTP_409_CONFLICT)

        refund.status = "approved" if action == "approve" else "rejected"
        refund.reviewed_by = request.user
        refund.review_notes = notes.strip()
        refund.reviewed_at = timezone.now()
        refund.save(update_fields=["status", "reviewed_by", "review_notes", "reviewed_at"])

    return Response(_refund_payload(refund), status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def process_owner_refund(request, refund_id):
    refund = _owner_refund_queryset(request.user).filter(pk=refund_id).first()
    if refund is None:
        return Response({"detail": "Refund request not found."},
                        status=status.HTTP_404_NOT_FOUND)
    if refund.requester_id == request.user.id:
        return Response({"detail": "You cannot process your own refund request."},
                        status=status.HTTP_403_FORBIDDEN)
    if refund.status not in ("approved", "processing"):
        return Response({"detail": "Only approved or processing refunds can be processed."},
                        status=status.HTTP_409_CONFLICT)

    # Provider utilities select credentials from the original payment's persisted mode.

    try:
        updated = submit_or_refresh_provider_refund(refund)
    except RefundProcessingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as exc:
        logger.error(
            "Unexpected refund processing error for refund_id=%s; exception_type=%s",
            refund.pk,
            type(exc).__name__,
            exc_info=True,
        )
        return Response({"detail": "Provider processing failed. Check server logs before retrying."},
                        status=status.HTTP_502_BAD_GATEWAY)
    return Response(_refund_payload(updated), status=status.HTTP_200_OK)



