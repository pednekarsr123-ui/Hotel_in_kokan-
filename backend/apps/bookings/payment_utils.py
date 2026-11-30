import hashlib
import hmac
from decimal import Decimal

import requests

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import (
    Booking,
    Payment,
    PaymentReceipt,
    Notification,
)


RAZORPAY_API = "https://api.razorpay.com/v1"


class PaymentConfigurationError(Exception):
    pass


def get_razorpay_credentials():
    key_id = settings.RAZORPAY_KEY_ID.strip()
    key_secret = settings.RAZORPAY_KEY_SECRET.strip()

    if not key_id or not key_secret:
        raise PaymentConfigurationError(
            "Razorpay test credentials are not configured."
        )

    if not settings.RAZORPAY_TEST_MODE:
        raise PaymentConfigurationError(
            "Live payments are disabled in this implementation."
        )

    if not key_id.startswith("rzp_test_"):
        raise PaymentConfigurationError(
            "Test mode requires a Razorpay test key."
        )

    return key_id, key_secret


def create_provider_order(payment):
    key_id, key_secret = get_razorpay_credentials()

    amount_paise = int(
        (payment.amount * Decimal("100")).quantize(Decimal("1"))
    )

    if amount_paise <= 0:
        raise ValueError("Payment amount must be greater than zero.")

    response = requests.post(
        f"{RAZORPAY_API}/orders",
        auth=(key_id, key_secret),
        json={
            "amount": amount_paise,
            "currency": "INR",
            "receipt": payment.receipt,
            "notes": {
                "booking_id": str(payment.booking_id),
                "payment_record_id": str(payment.id),
            },
        },
        timeout=20,
    )

    response.raise_for_status()
    data = response.json()

    if not isinstance(data, dict) or not data.get("id"):
        raise ValueError("Razorpay did not return a valid order ID.")

    if int(data.get("amount", -1)) != amount_paise:
        raise ValueError("Razorpay returned an unexpected order amount.")

    if data.get("currency") != "INR":
        raise ValueError("Razorpay returned an unexpected currency.")

    return data


def verify_checkout_signature(order_id, payment_id, signature):
    _, key_secret = get_razorpay_credentials()

    if not order_id or not payment_id or not signature:
        return False

    message = f"{order_id}|{payment_id}".encode("utf-8")

    expected = hmac.new(
        key_secret.encode("utf-8"),
        message,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected, signature)


def fetch_provider_payment(payment_id):
    key_id, key_secret = get_razorpay_credentials()

    response = requests.get(
        f"{RAZORPAY_API}/payments/{payment_id}",
        auth=(key_id, key_secret),
        timeout=20,
    )

    response.raise_for_status()
    data = response.json()

    if not isinstance(data, dict):
        raise ValueError("Invalid payment response from Razorpay.")

    return data


def create_payment_receipt(payment, booking):
    if payment.status != "captured":
        return None

    paid_at = payment.paid_at or timezone.now()
    local_paid_at = timezone.localtime(paid_at)

    customer_name = booking.user.get_full_name().strip()

    if not customer_name:
        customer_name = booking.user.username

    snapshot = {
        "payment_id": payment.id,
        "booking_id": booking.id,
        "provider": payment.provider,
        "provider_order_id": payment.provider_order_id or "",
        "provider_payment_id": payment.provider_payment_id or "",
        "payment_status": payment.status,
        "amount_paid": str(payment.amount),
        "currency": payment.currency,
        "payment_method": payment.method or "Not provided",
        "paid_at": local_paid_at.isoformat(),
        "customer_name": customer_name,
        "customer_email": booking.user.email or "",
        "hotel_name": booking.hotel.name,
        "hotel_location": booking.hotel.location or "",
        "room_name": booking.room.name if booking.room else "Not specified",
        "check_in": booking.check_in.isoformat(),
        "check_out": booking.check_out.isoformat(),
        "guests": booking.guests,
        "room_count": booking.room_count,
        "booking_total": str(booking.total_amount),
        "advance_amount": str(booking.advance_amount),
        "balance_amount": str(booking.balance_amount),
    }

    receipt_number = (
        f"HIK-{local_paid_at.strftime('%Y%m%d')}-{payment.pk:08d}"
    )

    receipt, created = PaymentReceipt.objects.get_or_create(
        payment=payment,
        defaults={
            "receipt_number": receipt_number,
            "snapshot": snapshot,
        }
    )

    return receipt


def confirm_captured_payment(payment, provider_data):
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(
            pk=payment.booking_id
        )

        payment = Payment.objects.select_for_update().get(pk=payment.pk)

        if payment.status == "captured":
            create_payment_receipt(payment, booking)
            return payment

        if payment.status in ("refunded", "late_paid_review"):
            # A late or duplicate payment.captured webhook must not reverse
            # a completed full refund or a late-payment review decision.
            return payment

        expected_paise = int(
            (payment.amount * Decimal("100")).quantize(Decimal("1"))
        )

        provider_payment_id = provider_data.get("id")

        if not provider_payment_id:
            raise ValueError("Payment ID is missing.")

        if provider_data.get("status") != "captured":
            raise ValueError("Payment has not been captured.")

        if provider_data.get("order_id") != payment.provider_order_id:
            raise ValueError("Payment order does not match.")

        if int(provider_data.get("amount", -1)) != expected_paise:
            raise ValueError("Payment amount does not match.")

        if provider_data.get("currency") != "INR":
            raise ValueError("Payment currency does not match.")

        payment.provider_payment_id = provider_payment_id
        payment.method = str(provider_data.get("method", ""))[:40]
        payment.paid_at = timezone.now()

        hold_is_valid = (
            booking.status == "awaiting_payment"
            and booking.hold_expires_at is not None
            and booking.hold_expires_at > timezone.now()
        )

        if hold_is_valid:
            payment.status = "captured"
            booking.status = "confirmed"
            booking.save(update_fields=["status"])

            Notification.objects.create(
                recipient=booking.user,
                booking=booking,
                notification_type="booking_confirmed",
                title="Booking Confirmed",
                message=(
                    f"Payment received for booking #{booking.id}. "
                    "Your booking is confirmed."
                ),
            )

            if booking.hotel.owner_id:
                Notification.objects.create(
                    recipient=booking.hotel.owner,
                    booking=booking,
                    notification_type="payment_received",
                    title="Booking Payment Received",
                    message=(
                        f"Advance payment received for booking #{booking.id}."
                    ),
                )
        else:
            payment.status = "late_paid_review"

            Notification.objects.create(
                recipient=booking.user,
                booking=booking,
                notification_type="payment_review",
                title="Payment Received - Review Required",
                message=(
                    "Payment was received after the booking hold expired "
                    "or the booking changed. The hotel must review this "
                    "payment before the booking can be confirmed."
                ),
            )

        payment.save(update_fields=[
            "provider_payment_id",
            "method",
            "paid_at",
            "status",
        ])

        if payment.status == "captured":
            create_payment_receipt(payment, booking)

        return payment
