import hashlib
import hmac
import json
import uuid

from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from rest_framework.decorators import (
    api_view,
    permission_classes,
    authentication_classes,
)
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status

from .models import Booking, Payment, PaymentWebhookEvent
from .payment_utils import (
    create_provider_order,
    verify_checkout_signature,
    fetch_provider_payment,
    confirm_captured_payment,
    PaymentConfigurationError,
)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_payment_order(request):
    booking_id = request.data.get("booking_id")

    if not booking_id:
        return Response(
            {"detail": "Booking ID is required."},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        booking_id = int(booking_id)
        if booking_id <= 0:
            raise ValueError
    except (ValueError, TypeError):
        return Response(
            {"detail": "Invalid booking ID."},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(
                pk=booking_id,
                user=request.user
            )

            if booking.status != "awaiting_payment":
                return Response(
                    {"detail": "This booking is not awaiting payment."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if (
                not booking.hold_expires_at
                or booking.hold_expires_at <= timezone.now()
            ):
                return Response(
                    {"detail": "The payment hold has expired."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if booking.advance_amount <= Decimal("0.00"):
                return Response(
                    {"detail": "This booking has no payable advance amount."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            payment = Payment.objects.filter(
                booking=booking,
                user=request.user,
                status="created",
            ).exclude(
                provider_order_id__isnull=True
            ).order_by("-created_at").first()

            if payment:
                return Response({
                    "payment_id": payment.id,
                    "order_id": payment.provider_order_id,
                    "amount": int(payment.amount * 100),
                    "currency": payment.currency,
                    "key_id": settings.RAZORPAY_KEY_ID,
                })

            payment = Payment.objects.create(
                booking=booking,
                user=request.user,
                amount=booking.advance_amount,
                currency="INR",
                receipt=f"booking-{booking.id}-{uuid.uuid4().hex[:8]}",
                status="created",
            )

            order = create_provider_order(payment)

            payment.provider_order_id = order["id"]
            payment.save(update_fields=["provider_order_id"])

            return Response({
                "payment_id": payment.id,
                "order_id": order["id"],
                "amount": order["amount"],
                "currency": order["currency"],
                "key_id": settings.RAZORPAY_KEY_ID,
            })

    except Booking.DoesNotExist:
        return Response(
            {"detail": "Booking not found."},
            status=status.HTTP_404_NOT_FOUND
        )
    except PaymentConfigurationError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )
    except Exception:
        return Response(
            {"detail": "Unable to create payment order. Please try again."},
            status=status.HTTP_502_BAD_GATEWAY
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def verify_payment(request):
    payment_id = request.data.get("payment_record_id")
    order_id = request.data.get("razorpay_order_id")
    provider_payment_id = request.data.get("razorpay_payment_id")
    signature = request.data.get("razorpay_signature")

    try:
        payment = Payment.objects.select_related(
            "booking"
        ).get(
            pk=payment_id,
            user=request.user,
            provider_order_id=order_id,
        )

        if not verify_checkout_signature(
            order_id,
            provider_payment_id,
            signature,
        ):
            return Response(
                {"detail": "Payment signature verification failed."},
                status=status.HTTP_400_BAD_REQUEST
            )

        provider_data = fetch_provider_payment(provider_payment_id)

        if provider_data.get("id") != provider_payment_id:
            return Response(
                {"detail": "Payment ID mismatch."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if provider_data.get("order_id") != order_id:
            return Response(
                {"detail": "Payment order mismatch."},
                status=status.HTTP_400_BAD_REQUEST
            )

        payment = confirm_captured_payment(payment, provider_data)

        if payment.status == "late_paid_review":
            return Response({
                "verified": True,
                "status": payment.status,
                "detail": "Payment received but requires hotel review.",
            })

        if payment.status != "captured":
            return Response(
                {"detail": "Payment has not been captured."},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response({
            "verified": True,
            "status": payment.status,
            "detail": "Payment verified and booking confirmed.",
        })

    except Payment.DoesNotExist:
        return Response(
            {"detail": "Payment record not found."},
            status=status.HTTP_404_NOT_FOUND
        )
    except PaymentConfigurationError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )
    except Exception:
        return Response(
            {"detail": "Unable to verify payment. Contact support."},
            status=status.HTTP_400_BAD_REQUEST
        )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def razorpay_webhook(request):
    secret = settings.RAZORPAY_WEBHOOK_SECRET.strip()

    if not secret:
        return HttpResponse("Webhook secret not configured", status=503)

    signature = request.headers.get("X-Razorpay-Signature", "")
    event_id = request.headers.get("X-Razorpay-Event-Id", "")

    expected = hmac.new(
        secret.encode("utf-8"),
        request.body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected, signature):
        return HttpResponse("Invalid signature", status=400)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return HttpResponse("Invalid JSON", status=400)

    event_type = payload.get("event", "")

    if event_type != "payment.captured":
        return HttpResponse(status=200)

    if not event_id:
        event_id = hashlib.sha256(request.body).hexdigest()

    entity = (
        payload.get("payload", {})
        .get("payment", {})
        .get("entity", {})
    )

    provider_payment_id = entity.get("id")
    order_id = entity.get("order_id")

    if not provider_payment_id or not order_id:
        return HttpResponse("Payment information missing", status=400)

    try:
        with transaction.atomic():
            event, created = PaymentWebhookEvent.objects.get_or_create(
                provider_event_id=event_id,
                defaults={"event_type": event_type},
            )

            event = PaymentWebhookEvent.objects.select_for_update().get(
                pk=event.pk
            )

            if event.processed:
                return HttpResponse(status=200)

            payment = Payment.objects.select_for_update().filter(
                provider_order_id=order_id
            ).first()

            if not payment:
                return HttpResponse("Payment order not found", status=404)

            provider_data = fetch_provider_payment(provider_payment_id)

            if provider_data.get("id") != provider_payment_id:
                return HttpResponse("Payment ID mismatch", status=400)

            if provider_data.get("order_id") != order_id:
                return HttpResponse("Payment order mismatch", status=400)

            confirm_captured_payment(payment, provider_data)

            event.processed = True
            event.processed_at = timezone.now()
            event.save(update_fields=["processed", "processed_at"])

        return HttpResponse(status=200)

    except Exception:
        return HttpResponse("Webhook processing failed", status=500)
