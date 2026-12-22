import hashlib
import hmac
from decimal import Decimal

import requests

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.waterpark.models import WaterparkBooking, WaterparkSlot
from apps.hotels.models import Hotel

from .models import (
    Booking,
    Payment,
    PaymentReceipt,
    Notification,
)


RAZORPAY_API = "https://api.razorpay.com/v1"


class PaymentConfigurationError(Exception):
    pass


def is_live_payment_eligible(payment):
    """Only eligible Konkan Kinara hotel bookings may use the live account."""
    if payment is None:
        return False
    if payment.waterpark_booking_id is not None:
        return False
    if payment.booking_id is not None:
        hotel = payment.booking.hotel
        return hotel.slug == "konkan-kinara-shiroda"
    return False


def get_checkout_provider_mode(booking=None, waterpark_booking=None):
    """Choose live only for eligible Konkan Kinara hotel bookings."""
    if not getattr(settings, "RAZORPAY_LIVE_ENABLED", False):
        return "test"
    if waterpark_booking is not None:
        return "test"
    if booking is not None and booking.hotel.slug == "konkan-kinara-shiroda":
        return "live"
    return "test"


def get_razorpay_credentials(payment=None):
    """Return credentials matching a persisted payment's provider mode."""
    mode = getattr(payment, "provider_mode", "test") if payment is not None else "test"

    if mode == "live":
        if not getattr(settings, "RAZORPAY_LIVE_ENABLED", False):
            raise PaymentConfigurationError("Razorpay live payments are not enabled.")
        if not is_live_payment_eligible(payment):
            raise PaymentConfigurationError(
                "This booking is not permitted to use the Konkan Kinara live merchant account."
            )
        key_id = getattr(settings, "RAZORPAY_LIVE_KEY_ID", "").strip()
        key_secret = getattr(settings, "RAZORPAY_LIVE_KEY_SECRET", "").strip()
        if not key_id or not key_secret:
            raise PaymentConfigurationError("Razorpay live credentials are not configured.")
        if not key_id.startswith("rzp_live_"):
            raise PaymentConfigurationError("Live mode requires an approved Razorpay live key.")
        return key_id, key_secret

    key_id = (
        getattr(settings, "RAZORPAY_TEST_KEY_ID", "").strip()
        or getattr(settings, "RAZORPAY_KEY_ID", "").strip()
    )
    key_secret = (
        getattr(settings, "RAZORPAY_TEST_KEY_SECRET", "").strip()
        or getattr(settings, "RAZORPAY_KEY_SECRET", "").strip()
    )
    if not key_id or not key_secret:
        raise PaymentConfigurationError("Razorpay test credentials are not configured.")
    if not key_id.startswith("rzp_test_"):
        raise PaymentConfigurationError("Test mode requires a Razorpay test key.")
    return key_id, key_secret


def get_razorpay_webhook_secret(payment):
    mode = getattr(payment, "provider_mode", "test")
    if mode == "live":
        if not getattr(settings, "RAZORPAY_LIVE_ENABLED", False):
            raise PaymentConfigurationError("Razorpay live payments are not enabled.")
        if not is_live_payment_eligible(payment):
            raise PaymentConfigurationError("Live webhook is not valid for this merchant.")
        secret = getattr(settings, "RAZORPAY_LIVE_WEBHOOK_SECRET", "").strip()
    else:
        secret = (
            getattr(settings, "RAZORPAY_TEST_WEBHOOK_SECRET", "").strip()
            or getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "").strip()
        )
    if not secret:
        raise PaymentConfigurationError("Razorpay webhook secret is not configured.")
    return secret


def create_provider_order(payment):
    key_id, key_secret = get_razorpay_credentials(payment)

    amount_paise = int(
        (payment.amount * Decimal("100")).quantize(Decimal("1"))
    )

    if amount_paise <= 0:
        raise ValueError("Payment amount must be greater than zero.")

    notes = {
        "payment_record_id": str(payment.id),
    }

    if payment.booking_id is not None:
        notes["booking_id"] = str(payment.booking_id)
    elif payment.waterpark_booking_id is not None:
        notes["waterpark_booking_id"] = str(
            payment.waterpark_booking_id
        )
    else:
        raise ValueError("Payment must belong to a booking.")

    response = requests.post(
        f"{RAZORPAY_API}/orders",
        auth=(key_id, key_secret),
        json={
            "amount": amount_paise,
            "currency": "INR",
            "receipt": payment.receipt,
            "notes": notes,
        },
        timeout=20,
    )

    if not response.ok:
        try:
            response_data = response.json()
        except ValueError:
            response_data = {}

        error_data = (
            response_data.get("error", {})
            if isinstance(response_data, dict)
            else {}
        )

        if not isinstance(error_data, dict):
            error_data = {}

        safe_details = {}
        for field in ("code", "description", "field", "reason"):
            value = error_data.get(field)
            if isinstance(value, (str, int, float)):
                safe_details[field] = str(value)[:240]

        raise ValueError(
            f"Razorpay order request rejected "
            f"(HTTP {response.status_code}): "
            f"{safe_details or 'No structured error details returned.'}"
        )

    data = response.json()

    if not isinstance(data, dict) or not data.get("id"):
        raise ValueError("Razorpay did not return a valid order ID.")

    if int(data.get("amount", -1)) != amount_paise:
        raise ValueError("Razorpay returned an unexpected order amount.")

    if data.get("currency") != "INR":
        raise ValueError("Razorpay returned an unexpected currency.")

    return data


def verify_checkout_signature(order_id, payment_id, signature, payment=None):
    _, key_secret = get_razorpay_credentials(payment)

    if not order_id or not payment_id or not signature:
        return False

    message = f"{order_id}|{payment_id}".encode("utf-8")

    expected = hmac.new(
        key_secret.encode("utf-8"),
        message,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected, signature)


def fetch_provider_payment(payment_id, payment=None):
    key_id, key_secret = get_razorpay_credentials(payment)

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


def create_payment_receipt(payment, booking=None, waterpark_booking=None):
    if payment.status != "captured":
        return None

    if (booking is None) == (waterpark_booking is None):
        raise ValueError("Provide exactly one booking type for the receipt.")

    paid_at = payment.paid_at or timezone.now()
    local_paid_at = timezone.localtime(paid_at)

    if booking is not None:
        customer = booking.user
        customer_name = customer.get_full_name().strip() or customer.username

        snapshot = {
            "booking_type": "hotel",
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
            "customer_email": customer.email or "",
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
        prefix = "HIK"

    else:
        customer = waterpark_booking.customer
        customer_name = customer.get_full_name().strip() or customer.username
        slot = waterpark_booking.slot
        package = waterpark_booking.package

        snapshot = {
            "booking_type": "waterpark",
            "payment_id": payment.id,
            "waterpark_booking_id": waterpark_booking.id,
            "waterpark_booking_reference": str(waterpark_booking.reference),
            "provider": payment.provider,
            "provider_order_id": payment.provider_order_id or "",
            "provider_payment_id": payment.provider_payment_id or "",
            "payment_status": payment.status,
            "amount_paid": str(payment.amount),
            "currency": payment.currency,
            "payment_method": payment.method or "Not provided",
            "paid_at": local_paid_at.isoformat(),
            "customer_name": customer_name,
            "customer_email": customer.email or "",
            "package_name": package.name,
            "visit_date": slot.date.isoformat(),
            "slot_start": slot.start_time.isoformat(),
            "slot_end": slot.end_time.isoformat(),
            "ticket_count": waterpark_booking.ticket_count,
            "unit_price": str(waterpark_booking.unit_price),
            "booking_total": str(waterpark_booking.total_amount),
        }
        prefix = "HIK-WP"

    receipt_number = (
        f"{prefix}-{local_paid_at.strftime('%Y%m%d')}-{payment.pk:08d}"
    )

    receipt, created = PaymentReceipt.objects.get_or_create(
        payment=payment,
        defaults={
            "receipt_number": receipt_number,
            "snapshot": snapshot,
        },
    )
    return receipt


def confirm_captured_payment(payment, provider_data):
    with transaction.atomic():
        if payment.booking_id is not None and payment.waterpark_booking_id is None:
            booking = Booking.objects.select_for_update().get(
                pk=payment.booking_id
            )
            waterpark_booking = None

        elif payment.waterpark_booking_id is not None and payment.booking_id is None:
            # Waterpark booking operations lock the slot before the booking.
            # Keep the same lock order here to avoid conflicting transactions.
            initial_booking = WaterparkBooking.objects.only("slot_id").get(
                pk=payment.waterpark_booking_id
            )
            WaterparkSlot.objects.select_for_update().get(
                pk=initial_booking.slot_id
            )
            waterpark_booking = WaterparkBooking.objects.select_for_update().get(
                pk=payment.waterpark_booking_id
            )
            booking = None

        else:
            raise ValueError("Payment must belong to exactly one booking.")

        payment = Payment.objects.select_for_update().get(pk=payment.pk)

        if payment.status == "captured":
            if booking is not None:
                create_payment_receipt(payment, booking=booking)
            else:
                create_payment_receipt(
                    payment,
                    waterpark_booking=waterpark_booking,
                )
            return payment

        if payment.status in ("refunded", "late_paid_review"):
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

        if booking is not None:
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

        else:
            hold_is_valid = (
                waterpark_booking.status == "awaiting_payment"
                and waterpark_booking.reservation_expires_at is not None
                and waterpark_booking.reservation_expires_at > timezone.now()
            )

            if hold_is_valid:
                payment.status = "captured"
                waterpark_booking.status = "confirmed"
                waterpark_booking.save(update_fields=["status"])

                Notification.objects.create(
                    recipient=waterpark_booking.customer,
                    waterpark_booking=waterpark_booking,
                    notification_type="booking_confirmed",
                    title="Waterpark Booking Confirmed",
                    message=(
                        "Your waterpark payment has been received. "
                        "Your booking is confirmed."
                    ),
                )
                waterpark_hotel = Hotel.objects.select_related("owner").filter(
                    slug="konkan-kinara-shiroda",
                ).first()
                if waterpark_hotel and waterpark_hotel.owner_id:
                    Notification.objects.create(
                        recipient=waterpark_hotel.owner,
                        waterpark_booking=waterpark_booking,
                        notification_type="payment_received",
                        title="Waterpark Payment Received",
                        message=(
                            f"Payment received for waterpark booking "
                            f"{waterpark_booking.reference}."
                        ),
                    )
            else:
                payment.status = "late_paid_review"
                Notification.objects.create(
                    recipient=waterpark_booking.customer,
                    waterpark_booking=waterpark_booking,
                    notification_type="payment_review",
                    title="Waterpark Payment - Review Required",
                    message=(
                        "Your waterpark payment was received after the "
                        "reservation hold expired or the booking changed. "
                        "The waterpark manager must review this payment."
                    ),
                )
                waterpark_hotel = Hotel.objects.select_related("owner").filter(
                    slug="konkan-kinara-shiroda",
                ).first()
                if waterpark_hotel and waterpark_hotel.owner_id:
                    Notification.objects.create(
                        recipient=waterpark_hotel.owner,
                        waterpark_booking=waterpark_booking,
                        notification_type="payment_review",
                        title="Waterpark Payment Requires Review",
                        message=(
                            f"A late payment for waterpark booking "
                            f"{waterpark_booking.reference} requires review."
                        ),
                    )

        payment.save(update_fields=[
            "provider_payment_id",
            "method",
            "paid_at",
            "status",
        ])

        if payment.status == "captured":
            if booking is not None:
                create_payment_receipt(payment, booking=booking)
            else:
                create_payment_receipt(
                    payment,
                    waterpark_booking=waterpark_booking,
                )

        return payment


