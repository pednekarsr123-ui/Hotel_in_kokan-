from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q, Sum

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .models import Payment, RefundRequest


RESERVED_REFUND_STATUSES = [
    "pending",
    "approved",
    "processing",
    "succeeded",
]


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def refund_requests(request):
    if request.method == "GET":
        queryset = RefundRequest.objects.select_related(
            "payment",
            "payment__booking",
            "payment__booking__hotel",
            "requester",
            "reviewed_by",
        )

        user = request.user

        if not (user.is_staff or user.is_superuser):
            queryset = queryset.filter(
                Q(requester=user)
                | Q(payment__booking__hotel__owner=user)
            )

        results = []

        for refund in queryset[:100]:
            results.append({
                "id": refund.id,
                "payment_id": refund.payment_id,
                "booking_id": refund.payment.booking_id,
                "hotel_name": refund.payment.booking.hotel.name,
                "amount": str(refund.amount),
                "reason": refund.reason,
                "status": refund.status,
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

        if not amount.is_finite() or amount <= Decimal("0.00"):
            raise InvalidOperation

        if amount.as_tuple().exponent < -2:
            return Response(
                {"amount": "Amount cannot have more than two decimal places."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    except (InvalidOperation, ValueError, TypeError):
        return Response(
            {"amount": "Enter a valid positive refund amount."},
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
            payment = Payment.objects.select_for_update().get(
                pk=payment_id,
                user=request.user,
            )

            if payment.status != "captured":
                return Response(
                    {"detail": "Refunds can only be requested for captured payments."},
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
