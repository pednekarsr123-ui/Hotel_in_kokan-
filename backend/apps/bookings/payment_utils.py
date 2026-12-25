import hashlib
import hmac
from decimal import Decimal

import requests

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.waterpark.models import WaterparkBooking, WaterparkSlot
from apps.weddinghall.models import HallBooking, HallSlot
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


def get_checkout_provider_account(booking=None, waterpark_booking=None, hall_booking=None):
    supplied = sum(value is not None for value in (booking, waterpark_booking, hall_booking))
    if supplied != 1:
        raise PaymentConfigurationError("Exactly one supported booking type is required.")
    if waterpark_booking is not None:
        return "konkan"
    if hall_booking is not None:
        if hall_booking.hall.hotel.slug != "rajgad-resort":
            raise PaymentConfigurationError("Wedding hall payments must belong to Rajgad Resort.")
        return "rajgad"
    slug = booking.hotel.slug
    if slug == "konkan-kinara-shiroda":
        return "konkan"
    if slug == "rajgad-resort":
        return "rajgad"
    raise PaymentConfigurationError("No Razorpay merchant account is configured for this hotel.")


def get_payment_provider_account(payment):
    if payment is None:
        return "konkan"
    if payment.hall_booking_id:
        expected = get_checkout_provider_account(hall_booking=payment.hall_booking)
    elif payment.waterpark_booking_id:
        expected = "konkan"
    elif payment.booking_id:
        expected = get_checkout_provider_account(booking=payment.booking)
    else:
        raise PaymentConfigurationError("Payment is not linked to a supported booking.")
    stored = getattr(payment, "provider_account", expected)
    if stored == expected:
        return expected
    # Before merchant separation, every test-mode payment used the shared
    # legacy Konkan test account. Preserve those already-created Rajgad orders.
    if expected == "rajgad" and stored == "konkan" and getattr(payment, "provider_mode", "test") == "test":
        return "konkan"
    raise PaymentConfigurationError("Payment merchant account does not match its booking.")


def _live_enabled(account):
    # Live mode is controlled only by the matching merchant-specific switch.
    return bool(getattr(settings, f"RAZORPAY_{account.upper()}_LIVE_ENABLED", False))


def is_live_payment_eligible(payment):
    try:
        account = get_payment_provider_account(payment)
    except PaymentConfigurationError:
        return False
    return _live_enabled(account)


def get_checkout_provider_mode(booking=None, waterpark_booking=None, hall_booking=None):
    account = get_checkout_provider_account(
        booking=booking, waterpark_booking=waterpark_booking, hall_booking=hall_booking
    )
    return "live" if _live_enabled(account) else "test"


def get_razorpay_credentials(payment=None):
    account = get_payment_provider_account(payment) if payment is not None else "konkan"
    mode = getattr(payment, "provider_mode", "test") if payment is not None else "test"
    prefix = f"RAZORPAY_{account.upper()}_{mode.upper()}"

    if mode == "live":
        if not _live_enabled(account):
            raise PaymentConfigurationError(f"Razorpay live payments are not enabled for {account}.")
        key_id = getattr(settings, f"{prefix}_KEY_ID", "").strip()
        key_secret = getattr(settings, f"{prefix}_KEY_SECRET", "").strip()
        # Backward compatibility for the existing Konkan merchant only.
        if account == "konkan":
            key_id = key_id or getattr(settings, "RAZORPAY_LIVE_KEY_ID", "").strip()
            key_secret = key_secret or getattr(settings, "RAZORPAY_LIVE_KEY_SECRET", "").strip()
        if not key_id or not key_secret:
            raise PaymentConfigurationError(f"Razorpay {account} live credentials are not configured.")
        if not key_id.startswith("rzp_live_"):
            raise PaymentConfigurationError("Live mode requires an approved Razorpay live key.")
        return key_id, key_secret

    key_id = getattr(settings, f"{prefix}_KEY_ID", "").strip()
    key_secret = getattr(settings, f"{prefix}_KEY_SECRET", "").strip()
    if account == "konkan":
        key_id = key_id or getattr(settings, "RAZORPAY_TEST_KEY_ID", "").strip() or getattr(settings, "RAZORPAY_KEY_ID", "").strip()
        key_secret = key_secret or getattr(settings, "RAZORPAY_TEST_KEY_SECRET", "").strip() or getattr(settings, "RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise PaymentConfigurationError(f"Razorpay {account} test credentials are not configured.")
    if not key_id.startswith("rzp_test_"):
        raise PaymentConfigurationError("Test mode requires a Razorpay test key.")
    return key_id, key_secret


def get_razorpay_webhook_secret(payment):
    account = get_payment_provider_account(payment)
    mode = getattr(payment, "provider_mode", "test")
    if mode == "live":
        if not _live_enabled(account):
            raise PaymentConfigurationError(f"Razorpay live payments are not enabled for {account}.")
    prefix = f"RAZORPAY_{account.upper()}_{mode.upper()}"
    secret = getattr(settings, f"{prefix}_WEBHOOK_SECRET", "").strip()
    if account == "konkan" and not secret:
        legacy_name = "RAZORPAY_LIVE_WEBHOOK_SECRET" if mode == "live" else "RAZORPAY_TEST_WEBHOOK_SECRET"
        secret = getattr(settings, legacy_name, "").strip()
        if not secret:
            secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "").strip() if mode == "test" else ""
    if not secret:
        raise PaymentConfigurationError(f"Razorpay {account} {mode} webhook secret is not configured.")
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
        notes["waterpark_booking_id"] = str(payment.waterpark_booking_id)
    elif payment.hall_booking_id is not None:
        notes["hall_booking_id"] = str(payment.hall_booking_id)
    else:
        raise ValueError("Payment must belong to a supported booking.")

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


def create_payment_receipt(payment, booking=None, waterpark_booking=None, hall_booking=None):
    if payment.status not in ("captured", "refunded"):
        return None
    supplied = sum(value is not None for value in (booking, waterpark_booking, hall_booking))
    if supplied != 1:
        raise ValueError("Provide exactly one booking type for the receipt.")

    paid_at = payment.paid_at or timezone.now()
    local_paid_at = timezone.localtime(paid_at)

    if booking is not None:
        customer = booking.user
        customer_name = customer.get_full_name().strip() or customer.username
        snapshot = {
            "booking_type": "hotel", "payment_id": payment.id, "booking_id": booking.id,
            "provider": payment.provider, "provider_order_id": payment.provider_order_id or "",
            "provider_payment_id": payment.provider_payment_id or "", "payment_status": payment.status,
            "amount_paid": str(payment.amount), "currency": payment.currency,
            "payment_method": payment.method or "Not provided", "paid_at": local_paid_at.isoformat(),
            "customer_name": customer_name, "customer_email": customer.email or "",
            "hotel_name": booking.hotel.name, "hotel_location": booking.hotel.location or "",
            "room_name": booking.room.name if booking.room else "Not specified",
            "check_in": booking.check_in.isoformat(), "check_out": booking.check_out.isoformat(),
            "guests": booking.guests, "room_count": booking.room_count,
            "booking_total": str(booking.total_amount), "advance_amount": str(booking.advance_amount),
            "balance_amount": str(booking.balance_amount),
        }
        prefix = "HIK"
    elif waterpark_booking is not None:
        customer = waterpark_booking.customer
        customer_name = customer.get_full_name().strip() or customer.username
        slot = waterpark_booking.slot
        package = waterpark_booking.package
        snapshot = {
            "booking_type": "waterpark", "payment_id": payment.id,
            "waterpark_booking_id": waterpark_booking.id,
            "waterpark_booking_reference": str(waterpark_booking.reference),
            "provider": payment.provider, "provider_order_id": payment.provider_order_id or "",
            "provider_payment_id": payment.provider_payment_id or "",
            "payment_status": payment.status, "amount_paid": str(payment.amount),
            "currency": payment.currency, "payment_method": payment.method or "Not provided",
            "paid_at": local_paid_at.isoformat(), "customer_name": customer_name,
            "customer_email": customer.email or "", "package_name": package.name,
            "visit_date": slot.date.isoformat(), "slot_start": slot.start_time.isoformat(),
            "slot_end": slot.end_time.isoformat(), "ticket_count": waterpark_booking.ticket_count,
            "unit_price": str(waterpark_booking.unit_price), "booking_total": str(waterpark_booking.total_amount),
        }
        prefix = "HIK-WP"
    else:
        customer = hall_booking.customer
        customer_name = customer.get_full_name().strip() or customer.username
        slot = hall_booking.slot
        snapshot = {
            "booking_type": "wedding_hall", "payment_id": payment.id,
            "hall_booking_id": hall_booking.id, "hall_name": hall_booking.hall.title,
            "hotel_name": hall_booking.hall.hotel.name,
            "hall_address": hall_booking.hall.address or hall_booking.hall.hotel.location or "",
            "event_type": hall_booking.event_type, "expected_guests": hall_booking.expected_guests,
            "visit_date": slot.date.isoformat(), "slot_start": slot.start_time.isoformat(),
            "slot_end": slot.end_time.isoformat(), "approved_amount": str(hall_booking.approved_amount),
            "booking_total": str(hall_booking.approved_amount),
            "advance_amount": str(hall_booking.advance_amount),
            "balance_amount": str(hall_booking.balance_amount),
            "amount_paid": str(payment.amount),
            "provider": payment.provider, "provider_order_id": payment.provider_order_id or "",
            "provider_payment_id": payment.provider_payment_id or "", "payment_status": payment.status,
            "currency": payment.currency, "payment_method": payment.method or "Not provided",
            "paid_at": local_paid_at.isoformat(), "customer_name": customer_name,
            "customer_email": customer.email or "",
        }
        prefix = "HIK-HALL"

    receipt_number = f"{prefix}-{local_paid_at.strftime('%Y%m%d')}-{payment.pk:08d}"
    receipt, _created = PaymentReceipt.objects.get_or_create(
        payment=payment,
        defaults={"receipt_number": receipt_number, "snapshot": snapshot},
    )
    return receipt

def confirm_captured_payment(payment, provider_data):
    with transaction.atomic():
        booking = waterpark_booking = hall_booking = None
        if payment.booking_id is not None and not payment.waterpark_booking_id and not payment.hall_booking_id:
            booking = Booking.objects.select_for_update(of=("self",)).select_related("hotel", "room", "user").get(pk=payment.booking_id)
        elif payment.waterpark_booking_id is not None and not payment.booking_id and not payment.hall_booking_id:
            initial = WaterparkBooking.objects.only("slot_id").get(pk=payment.waterpark_booking_id)
            WaterparkSlot.objects.select_for_update().get(pk=initial.slot_id)
            waterpark_booking = WaterparkBooking.objects.select_for_update().select_related(
                "customer", "package", "slot"
            ).get(pk=payment.waterpark_booking_id)
        elif payment.hall_booking_id is not None and not payment.booking_id and not payment.waterpark_booking_id:
            initial = HallBooking.objects.only("slot_id").get(pk=payment.hall_booking_id)
            HallSlot.objects.select_for_update().get(pk=initial.slot_id)
            hall_booking = HallBooking.objects.select_for_update().select_related(
                "customer", "hall__hotel", "slot"
            ).get(pk=payment.hall_booking_id)
        else:
            raise ValueError("Payment must belong to exactly one supported booking.")

        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status == "captured":
            create_payment_receipt(
                payment, booking=booking, waterpark_booking=waterpark_booking,
                hall_booking=hall_booking,
            )
            return payment
        if payment.status in ("refunded", "late_paid_review", "amount_mismatch_review"):
            return payment

        expected_paise = int((payment.amount * Decimal("100")).quantize(Decimal("1")))
        provider_payment_id = provider_data.get("id")
        if not provider_payment_id:
            raise ValueError("Payment ID is missing.")
        if provider_data.get("status") != "captured":
            raise ValueError("Payment has not been captured.")
        if provider_data.get("order_id") != payment.provider_order_id:
            raise ValueError("Payment order does not match.")

        raw_amount = provider_data.get("amount")
        try:
            actual_paise = int(raw_amount)
            actual_amount = (Decimal(actual_paise) / Decimal("100")).quantize(Decimal("0.01"))
        except (TypeError, ValueError, ArithmeticError):
            actual_paise = None
            actual_amount = None
        actual_currency = str(provider_data.get("currency") or "")[:3]
        amount_matches = actual_paise == expected_paise
        currency_matches = actual_currency == payment.currency == "INR"

        if not amount_matches or not currency_matches:
            # Razorpay confirms that money was captured, but it does not match
            # the order's expected INR amount. Preserve the expected amount
            # for refunds/accounting and record the provider's actual capture
            # separately. Never confirm inventory or issue a normal receipt.
            payment.provider_payment_id = provider_payment_id
            payment.captured_amount = actual_amount
            payment.captured_currency = actual_currency
            payment.method = str(provider_data.get("method", ""))[:40]
            payment.paid_at = timezone.now()
            payment.status = "amount_mismatch_review"
            mismatch_reason = (
                "amount and currency" if not amount_matches and not currency_matches
                else ("amount" if not amount_matches else "currency")
            )
            if booking is not None:
                customer, owner = booking.user, booking.hotel.owner
                notification_kwargs = {"booking": booking}
            elif waterpark_booking is not None:
                customer = waterpark_booking.customer
                owner_hotel = Hotel.objects.select_related("owner").filter(
                    slug="konkan-kinara-shiroda"
                ).first()
                owner = owner_hotel.owner if owner_hotel and owner_hotel.owner_id else None
                notification_kwargs = {"waterpark_booking": waterpark_booking}
            else:
                customer = hall_booking.customer
                owner = hall_booking.hall.hotel.owner
                notification_kwargs = {"hall_booking": hall_booking}

            message = (
                f"A captured payment for this request does not match the expected "
                f"order {mismatch_reason}. The booking is not confirmed; support "
                f"and the merchant must review the payment."
            )
            Notification.objects.create(
                recipient=customer,
                notification_type="payment_review",
                title="Captured Payment Requires Review",
                message=message,
                **notification_kwargs,
            )
            if owner is not None:
                Notification.objects.create(
                    recipient=owner,
                    notification_type="payment_review",
                    title="Captured Payment Amount Requires Review",
                    message=(
                        f"Payment #{payment.pk} for this request was captured with "
                        f"a mismatched {mismatch_reason}. Review it in the owner "
                        f"dashboard. The request was not confirmed."
                    ),
                    **notification_kwargs,
                )
            payment.save(update_fields=[
                "provider_payment_id", "captured_amount", "captured_currency",
                "method", "paid_at", "status",
            ])
            return payment

        payment.provider_payment_id = provider_payment_id
        payment.method = str(provider_data.get("method", ""))[:40]
        payment.paid_at = timezone.now()

        if booking is not None:
            valid = (
                booking.status == "awaiting_payment"
                and booking.hold_expires_at is not None
                and booking.hold_expires_at > timezone.now()
            )
            if valid:
                payment.status = "captured"
                booking.status = "confirmed"
                booking.save(update_fields=["status"])
                Notification.objects.create(
                    recipient=booking.user, booking=booking,
                    notification_type="booking_confirmed", title="Booking Confirmed",
                    message=f"Payment received for booking #{booking.id}. Your booking is confirmed.",
                )
                if booking.hotel.owner_id:
                    Notification.objects.create(
                        recipient=booking.hotel.owner, booking=booking,
                        notification_type="payment_received", title="Booking Payment Received",
                        message=f"Advance payment received for booking #{booking.id}.",
                    )
            else:
                payment.status = "late_paid_review"
                Notification.objects.create(
                    recipient=booking.user, booking=booking,
                    notification_type="payment_review", title="Payment Received - Review Required",
                    message="Payment arrived after the booking hold expired or the booking changed. The hotel must review it.",
                )

        elif waterpark_booking is not None:
            valid = (
                waterpark_booking.status == "awaiting_payment"
                and waterpark_booking.reservation_expires_at is not None
                and waterpark_booking.reservation_expires_at > timezone.now()
            )
            if valid:
                payment.status = "captured"
                waterpark_booking.status = "confirmed"
                waterpark_booking.save(update_fields=["status"])
                Notification.objects.create(
                    recipient=waterpark_booking.customer, waterpark_booking=waterpark_booking,
                    notification_type="booking_confirmed", title="Waterpark Booking Confirmed",
                    message="Your waterpark payment has been received. Your booking is confirmed.",
                )
                owner_hotel = Hotel.objects.select_related("owner").filter(slug="konkan-kinara-shiroda").first()
                if owner_hotel and owner_hotel.owner_id:
                    Notification.objects.create(
                        recipient=owner_hotel.owner, waterpark_booking=waterpark_booking,
                        notification_type="payment_received", title="Waterpark Payment Received",
                        message=f"Payment received for waterpark booking {waterpark_booking.reference}.",
                    )
            else:
                payment.status = "late_paid_review"
                Notification.objects.create(
                    recipient=waterpark_booking.customer, waterpark_booking=waterpark_booking,
                    notification_type="payment_review", title="Waterpark Payment - Review Required",
                    message="Your payment arrived after the reservation expired or changed. The waterpark manager must review it.",
                )
                owner_hotel = Hotel.objects.select_related("owner").filter(slug="konkan-kinara-shiroda").first()
                if owner_hotel and owner_hotel.owner_id:
                    Notification.objects.create(
                        recipient=owner_hotel.owner, waterpark_booking=waterpark_booking,
                        notification_type="payment_review", title="Waterpark Payment Requires Review",
                        message=f"A late payment for waterpark booking {waterpark_booking.reference} requires review.",
                    )
        else:
            valid = (
                hall_booking.status == HallBooking.Status.APPROVED
                and hall_booking.payment_expires_at is not None
                and hall_booking.payment_expires_at > timezone.now()
                and hall_booking.approved_amount is not None
                and hall_booking.advance_amount is not None
                and hall_booking.advance_amount == payment.amount
            )
            if valid:
                payment.status = "captured"
                hall_booking.status = HallBooking.Status.CONFIRMED
                hall_booking.save(update_fields=["status"])
                Notification.objects.create(
                    recipient=hall_booking.customer, hall_booking=hall_booking,
                    notification_type="booking_confirmed", title="Wedding Hall Booking Confirmed",
                    message=f"Payment received for your {hall_booking.event_type} at {hall_booking.hall.title}. Your hall booking is confirmed.",
                )
                if hall_booking.hall.hotel.owner_id:
                    Notification.objects.create(
                        recipient=hall_booking.hall.hotel.owner, hall_booking=hall_booking,
                        notification_type="payment_received", title="Wedding Hall Payment Received",
                        message=f"Payment received for wedding hall booking #{hall_booking.pk}.",
                    )
            else:
                payment.status = "late_paid_review"
                another_active_request = HallBooking.objects.filter(
                    slot_id=hall_booking.slot_id,
                    status__in=[
                        HallBooking.Status.PENDING,
                        HallBooking.Status.APPROVED,
                        HallBooking.Status.CONFIRMED,
                        HallBooking.Status.PAYMENT_REVIEW,
                    ],
                ).exclude(pk=hall_booking.pk).exists()
                if not another_active_request:
                    hall_booking.status = HallBooking.Status.PAYMENT_REVIEW
                    hall_booking.save(update_fields=["status"])
                Notification.objects.create(
                    recipient=hall_booking.customer, hall_booking=hall_booking,
                    notification_type="payment_review", title="Wedding Hall Payment Requires Review",
                    message="Your payment was received after the approved payment window or the booking details changed. The Rajgad Resort owner must review it.",
                )
                if hall_booking.hall.hotel.owner_id:
                    Notification.objects.create(
                        recipient=hall_booking.hall.hotel.owner, hall_booking=hall_booking,
                        notification_type="payment_review", title="Wedding Hall Payment Requires Review",
                        message=f"Payment for wedding hall booking #{hall_booking.pk} needs review.",
                    )

        payment.save(update_fields=["provider_payment_id", "method", "paid_at", "status"])
        if payment.status == "captured":
            create_payment_receipt(
                payment, booking=booking, waterpark_booking=waterpark_booking,
                hall_booking=hall_booking,
            )
        return payment

