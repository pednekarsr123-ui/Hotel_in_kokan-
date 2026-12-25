
from decimal import Decimal

import requests

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import Notification, Payment, RefundRequest
from .payment_utils import (
    RAZORPAY_API,
    get_razorpay_credentials,
)


REFUND_SUCCESS_MESSAGE = (
    "Amount will be credited to your bank account within 5–7 working days "
    "after the refund has processed."
)


class RefundProcessingError(Exception):
    """Raised when a provider refund cannot be safely processed."""


def get_refund_amount_paise(amount):
    amount = Decimal(str(amount))

    paise = int(
        (amount * Decimal("100")).quantize(Decimal("1"))
    )

    if paise < 100:
        raise RefundProcessingError(
            "Razorpay requires a refund of at least INR 1.00."
        )

    return paise



def validate_provider_refund(refund, data):
    if not isinstance(data, dict):
        raise RefundProcessingError(
            "Invalid refund response from Razorpay."
        )

    if not data.get("id"):
        raise RefundProcessingError(
            "Razorpay did not return a refund ID."
        )

    if data.get("payment_id") != refund.payment.provider_payment_id:
        raise RefundProcessingError(
            "Refund payment ID does not match."
        )

    expected_amount = get_refund_amount_paise(refund.amount)
    try:
        actual_amount = int(data.get("amount", -1))
    except (TypeError, ValueError):
        actual_amount = -1

    if actual_amount != expected_amount:
        raise RefundProcessingError(
            "Refund amount does not match."
        )

    returned_currency = data.get("currency")
    if returned_currency and returned_currency != refund.payment.currency:
        raise RefundProcessingError(
            "Refund currency does not match."
        )

    if data.get("status") not in ("pending", "processed", "failed"):
        raise RefundProcessingError(
            "Razorpay returned an unknown refund status."
        )

    return data


def create_provider_refund(refund):
    payment = refund.payment
    key_id, key_secret = get_razorpay_credentials(payment)

    if payment.status != "captured":
        raise RefundProcessingError(
            "Only captured payments can be refunded."
        )

    if not payment.provider_payment_id:
        raise RefundProcessingError(
            "Provider payment ID is missing."
        )

    amount_paise = get_refund_amount_paise(refund.amount)

    # Stable key: every retry of this refund uses the same key.
    idempotency_key = f"HIK-refund-{refund.pk}"

    if payment.waterpark_booking_id:
        booking_notes = {"waterpark_booking_id": str(payment.waterpark_booking_id)}
    elif payment.hall_booking_id:
        booking_notes = {"hall_booking_id": str(payment.hall_booking_id)}
    else:
        booking_notes = {"booking_id": str(payment.booking_id)}
    payload = {
        "amount": amount_paise,
        "receipt": f"HIK-REFUND-{refund.pk}",
        "notes": {
            **booking_notes,
            "payment_record_id": str(payment.id),
            "refund_request_id": str(refund.pk),
        },
    }

    response = requests.post(
        (
            f"{RAZORPAY_API}/payments/"
            f"{payment.provider_payment_id}/refund"
        ),
        auth=(key_id, key_secret),
        headers={
            "X-Refund-Idempotency": idempotency_key,
        },
        json=payload,
        timeout=20,
    )

    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        provider_error = {}

        try:
            error_data = response.json()
            if isinstance(error_data, dict):
                provider_error = error_data.get("error", {})
                if not isinstance(provider_error, dict):
                    provider_error = {}
        except ValueError:
            provider_error = {}

        code = provider_error.get("code")
        reason = provider_error.get("reason")
        description = provider_error.get("description")

        detail_parts = ["Razorpay rejected the refund request"]

        if code:
            detail_parts.append(f"code={code}")

        if reason:
            detail_parts.append(f"reason={reason}")

        detail = "; ".join(detail_parts)

        if description:
            detail += f"; description={description}"

        raise RefundProcessingError(detail) from exc

    data = response.json()

    return validate_provider_refund(refund, data)


def fetch_provider_refund(provider_refund_id, payment):
    key_id, key_secret = get_razorpay_credentials(payment)

    response = requests.get(
        f"{RAZORPAY_API}/refunds/{provider_refund_id}",
        auth=(key_id, key_secret),
        timeout=20,
    )

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        raise RefundProcessingError(
            "Invalid refund status response from Razorpay."
        )

    return data


def update_refund_from_provider(refund, provider_data):
    with transaction.atomic():
        current = (
            RefundRequest.objects
            .select_for_update(of=("self",))
            .select_related(
                "payment", "payment__booking", "payment__waterpark_booking", "payment__hall_booking", "requester"
            )
            .get(pk=refund.pk)
        )

        validate_provider_refund(current, provider_data)

        provider_refund_id = provider_data["id"]
        if (
            current.provider_refund_id
            and current.provider_refund_id != provider_refund_id
        ):
            raise RefundProcessingError(
                "A different provider refund ID is already recorded."
            )

        previous_status = current.status
        status_map = {
            "pending": "processing",
            "processed": "succeeded",
            "failed": "failed",
        }
        next_status = status_map[provider_data["status"]]

        # Provider webhooks can arrive late or out of order. Final local
        # states must never move backwards.
        if previous_status not in ("succeeded", "failed"):
            current.status = next_status

        current.provider_refund_id = provider_refund_id
        update_fields = ["provider_refund_id", "status"]

        if current.status in ("succeeded", "failed") and current.processed_at is None:
            current.processed_at = timezone.now()
            update_fields.append("processed_at")

        current.save(update_fields=update_fields)

        payment = Payment.objects.select_for_update().get(pk=current.payment_id)

        if current.status == "succeeded":
            successful_total = (
                RefundRequest.objects
                .filter(payment=payment, status="succeeded")
                .aggregate(total=Sum("amount"))["total"]
                or Decimal("0.00")
            )
            if successful_total >= payment.amount and payment.status == "captured":
                payment.status = "refunded"
                payment.save(update_fields=["status"])

        if current.status != previous_status:
            notification_details = {
                "processing": (
                    "refund_processing",
                    "Refund processing",
                    f"Your refund request #{current.pk} is being processed.",
                ),
                "succeeded": (
                    "refund_succeeded",
                    "Refund processed",
                    REFUND_SUCCESS_MESSAGE,
                ),
                "failed": (
                    "refund_failed",
                    "Refund failed",
                    f"Your refund request #{current.pk} could not be processed. Please contact support.",
                ),
            }
            details = notification_details.get(current.status)
            if details:
                notification_type, title, message = details
                if payment.waterpark_booking_id:
                    notification_booking = {"waterpark_booking": payment.waterpark_booking}
                elif payment.hall_booking_id:
                    notification_booking = {"hall_booking": payment.hall_booking}
                else:
                    notification_booking = {"booking": payment.booking}
                Notification.objects.create(
                    recipient=current.requester,
                    **notification_booking,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                )

        return current


def submit_or_refresh_provider_refund(refund):
    if refund.status not in ("approved", "processing"):
        raise RefundProcessingError(
            "Only approved refund requests can be processed."
        )

    if refund.provider_refund_id:
        # Existing provider refund: retrieve its status, do not create
        # another refund.
        data = fetch_provider_refund(
            refund.provider_refund_id,
            refund.payment,
        )
    else:
        # A retry uses the same idempotency key and identical payload.
        data = create_provider_refund(refund)

    return update_refund_from_provider(refund, data)

