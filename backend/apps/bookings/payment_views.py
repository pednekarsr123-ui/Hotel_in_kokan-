import hashlib
import hmac
import json
import logging
import uuid

from decimal import Decimal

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

from .models import Booking, Payment, PaymentWebhookEvent, RefundRequest
from apps.waterpark.models import WaterparkBooking
from .payment_utils import (
    create_provider_order,
    verify_checkout_signature,
    fetch_provider_payment,
    confirm_captured_payment,
    PaymentConfigurationError,
    get_checkout_provider_mode,
    get_razorpay_credentials,
    get_razorpay_webhook_secret,
)
from .refund_utils import update_refund_from_provider


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_payment_order(request):
    booking_id_raw = request.data.get("booking_id")
    waterpark_booking_id_raw = request.data.get("waterpark_booking_id")

    # Exactly one booking type must be supplied.
    if bool(booking_id_raw) == bool(waterpark_booking_id_raw):
        return Response(
            {"detail": "Provide exactly one booking ID."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        if booking_id_raw:
            booking_id = int(booking_id_raw)
            if booking_id <= 0:
                raise ValueError
            waterpark_booking_id = None
        else:
            waterpark_booking_id = int(waterpark_booking_id_raw)
            if waterpark_booking_id <= 0:
                raise ValueError
            booking_id = None
    except (ValueError, TypeError):
        return Response(
            {"detail": "Invalid booking ID."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        with transaction.atomic():
            if booking_id is not None:
                booking = Booking.objects.select_for_update().get(
                    pk=booking_id,
                    user=request.user,
                )

                if booking.status != "awaiting_payment":
                    return Response(
                        {"detail": "This booking is not awaiting payment."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if (
                    not booking.hold_expires_at
                    or booking.hold_expires_at <= timezone.now()
                ):
                    return Response(
                        {"detail": "The payment hold has expired."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                payable_amount = booking.advance_amount
                payment_lookup = {"booking": booking}
                receipt_prefix = f"booking-{booking.id}"

            else:
                waterpark_booking = (
                    WaterparkBooking.objects.select_for_update().get(
                        pk=waterpark_booking_id,
                        customer=request.user,
                    )
                )

                if waterpark_booking.status != "awaiting_payment":
                    return Response(
                        {
                            "detail": (
                                "This waterpark booking is not awaiting payment."
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if (
                    not waterpark_booking.reservation_expires_at
                    or waterpark_booking.reservation_expires_at
                    <= timezone.now()
                ):
                    return Response(
                        {"detail": "The waterpark payment hold has expired."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                payable_amount = waterpark_booking.total_amount
                payment_lookup = {
                    "waterpark_booking": waterpark_booking,
                }
                receipt_prefix = f"waterpark-{waterpark_booking.id}"

            if payable_amount is None or payable_amount <= Decimal("0.00"):
                return Response(
                    {"detail": "This booking has no payable amount."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            provider_mode = get_checkout_provider_mode(
                booking=booking if booking_id is not None else None,
                waterpark_booking=(
                    waterpark_booking if waterpark_booking_id is not None else None
                ),
            )

            payment = Payment.objects.filter(
                **payment_lookup,
                user=request.user,
                status="created",
                provider_mode=provider_mode,
            ).exclude(
                provider_order_id__isnull=True
            ).order_by("-created_at").first()

            if payment:
                key_id, _key_secret = get_razorpay_credentials(payment)
                return Response({
                    "payment_id": payment.id,
                    "order_id": payment.provider_order_id,
                    "amount": int(payment.amount * 100),
                    "currency": payment.currency,
                    "key_id": key_id,
                })

            payment = Payment.objects.create(
                **payment_lookup,
                user=request.user,
                amount=payable_amount,
                currency="INR",
                receipt=f"{receipt_prefix}-{uuid.uuid4().hex[:8]}",
                status="created",
                provider_mode=provider_mode,
            )

            key_id, _key_secret = get_razorpay_credentials(payment)
            order = create_provider_order(payment)

            payment.provider_order_id = order["id"]
            payment.save(update_fields=["provider_order_id"])

            return Response({
                "payment_id": payment.id,
                "order_id": order["id"],
                "amount": order["amount"],
                "currency": order["currency"],
                "key_id": key_id,
            })

    except Booking.DoesNotExist:
        return Response(
            {"detail": "Booking not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    except WaterparkBooking.DoesNotExist:
        return Response(
            {"detail": "Waterpark booking not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    except PaymentConfigurationError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except Exception as exc:
        logging.getLogger(__name__).error(
            "Payment order creation failed. Exception type: %s",
            type(exc).__name__,
            exc_info=True,
        )
        return Response(
            {"detail": "Unable to create payment order. Please try again."},
            status=status.HTTP_502_BAD_GATEWAY,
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
            "booking",
            "waterpark_booking",
        ).get(
            pk=payment_id,
            user=request.user,
            provider_order_id=order_id,
        )

        if not verify_checkout_signature(
            order_id,
            provider_payment_id,
            signature,
            payment,
        ):
            return Response(
                {"detail": "Payment signature verification failed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        provider_data = fetch_provider_payment(provider_payment_id, payment)

        if provider_data.get("id") != provider_payment_id:
            return Response(
                {"detail": "Payment ID mismatch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if provider_data.get("order_id") != order_id:
            return Response(
                {"detail": "Payment order mismatch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_waterpark_payment = payment.waterpark_booking_id is not None
        payment = confirm_captured_payment(payment, provider_data)

        if payment.status == "late_paid_review":
            detail = (
                "Payment received but requires waterpark review."
                if is_waterpark_payment
                else "Payment received but requires hotel review."
            )
            return Response({
                "verified": True,
                "status": payment.status,
                "detail": detail,
            })

        if payment.status != "captured":
            return Response(
                {"detail": "Payment has not been captured."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        detail = (
            "Payment verified and waterpark booking confirmed."
            if is_waterpark_payment
            else "Payment verified and booking confirmed."
        )
        return Response({
            "verified": True,
            "status": payment.status,
            "detail": detail,
        })

    except Payment.DoesNotExist:
        return Response(
            {"detail": "Payment record not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    except PaymentConfigurationError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except Exception:
        return Response(
            {"detail": "Unable to verify payment. Contact support."},
            status=status.HTTP_400_BAD_REQUEST,
        )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def razorpay_webhook(request):
    # Parse only enough untrusted payload data to locate the persisted payment.
    # No state changes happen until the raw-body signature is verified with
    # that payment's mode-specific webhook secret.
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return HttpResponse("Invalid JSON", status=400)

    if not isinstance(payload, dict):
        return HttpResponse("Invalid payload", status=400)

    event_type = payload.get("event", "")
    payment_event = event_type == "payment.captured"
    refund_event_statuses = {
        "refund.created": None,
        "refund.processed": "processed",
        "refund.failed": "failed",
    }
    if not payment_event and event_type not in refund_event_statuses:
        return HttpResponse(status=200)

    payload_data = payload.get("payload")
    if not isinstance(payload_data, dict):
        return HttpResponse("Webhook payload data missing", status=400)

    if payment_event:
        payment_payload = payload_data.get("payment") or {}
        entity = payment_payload.get("entity") if isinstance(payment_payload, dict) else None
        if not isinstance(entity, dict):
            return HttpResponse("Payment information missing", status=400)
        provider_payment_id = entity.get("id")
        order_id = entity.get("order_id")
        if not provider_payment_id or not order_id:
            return HttpResponse("Payment information missing", status=400)
        payment = Payment.objects.select_related(
            "booking", "waterpark_booking"
        ).filter(provider_order_id=order_id).first()
    else:
        refund_payload = payload_data.get("refund") or {}
        entity = refund_payload.get("entity") if isinstance(refund_payload, dict) else None
        if not isinstance(entity, dict):
            return HttpResponse("Refund information missing", status=400)
        provider_refund_id = entity.get("id")
        provider_payment_id = entity.get("payment_id")
        if not provider_refund_id or not provider_payment_id:
            return HttpResponse("Refund information missing", status=400)
        expected_status = refund_event_statuses[event_type]
        if expected_status is not None and entity.get("status") != expected_status:
            return HttpResponse("Refund event status mismatch", status=400)
        if entity.get("status") not in ("pending", "processed", "failed"):
            return HttpResponse("Unknown refund status", status=400)
        payment = Payment.objects.select_related(
            "booking", "waterpark_booking"
        ).filter(provider_payment_id=provider_payment_id).first()

    if payment is None:
        return HttpResponse("Payment record not found", status=404)

    try:
        secret = get_razorpay_webhook_secret(payment)
    except PaymentConfigurationError:
        return HttpResponse("Webhook secret not configured", status=503)

    signature = request.headers.get("X-Razorpay-Signature", "")
    expected = hmac.new(
        secret.encode("utf-8"),
        request.body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return HttpResponse("Invalid signature", status=400)

    event_id = request.headers.get("X-Razorpay-Event-Id", "")
    if not event_id:
        event_id = hashlib.sha256(request.body).hexdigest()

    try:
        with transaction.atomic():
            event, _created = PaymentWebhookEvent.objects.get_or_create(
                provider_event_id=event_id,
                defaults={"event_type": event_type},
            )
            event = PaymentWebhookEvent.objects.select_for_update().get(pk=event.pk)
            if event.processed:
                return HttpResponse(status=200)

            if payment_event:
                payment = Payment.objects.select_for_update(of=("self",)).select_related(
                    "booking", "waterpark_booking"
                ).get(pk=payment.pk)
                if (
                    payment.provider_payment_id
                    and payment.provider_payment_id != provider_payment_id
                ):
                    return HttpResponse("Payment ID mismatch", status=400)

                provider_data = fetch_provider_payment(provider_payment_id, payment)
                if provider_data.get("id") != provider_payment_id:
                    return HttpResponse("Payment ID mismatch", status=400)
                if provider_data.get("order_id") != order_id:
                    return HttpResponse("Payment order mismatch", status=400)
                confirm_captured_payment(payment, provider_data)
            else:
                refund = RefundRequest.objects.select_related(
                    "payment", "requester", "payment__booking", "payment__waterpark_booking"
                ).filter(
                    provider_refund_id=provider_refund_id,
                    payment_id=payment.pk,
                ).first()

                notes = entity.get("notes") or {}
                refund_request_id = (
                    notes.get("refund_request_id") if isinstance(notes, dict) else None
                )
                if refund is None and refund_request_id is not None:
                    try:
                        refund = RefundRequest.objects.select_related(
                            "payment", "requester", "payment__booking", "payment__waterpark_booking"
                        ).filter(
                            pk=int(refund_request_id),
                            payment__provider_payment_id=provider_payment_id,
                            payment_id=payment.pk,
                        ).first()
                    except (TypeError, ValueError):
                        refund = None

                if refund is None:
                    return HttpResponse("Refund request not found", status=404)
                update_refund_from_provider(refund, entity)

            event.processed = True
            event.processed_at = timezone.now()
            event.save(update_fields=["processed", "processed_at"])

        return HttpResponse(status=200)
    except Exception:
        return HttpResponse("Webhook processing failed", status=500)
