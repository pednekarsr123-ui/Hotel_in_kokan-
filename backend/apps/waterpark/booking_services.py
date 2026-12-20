from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    WaterparkBooking,
    WaterparkPackage,
    WaterparkSettings,
    WaterparkSlot,
)


class WaterparkBookingError(Exception):
    """Raised when a waterpark booking operation cannot be completed."""


RESERVED_STATUSES = [
    WaterparkBooking.Status.PENDING,
    WaterparkBooking.Status.AWAITING_PAYMENT,
    WaterparkBooking.Status.CONFIRMED,
]

WATERPARK_PAYMENT_HOLD_HOURS = 20


def get_waterpark_settings():
    return WaterparkSettings.objects.filter(pk=1).first()


def get_slot_start_datetime(slot):
    """
    Return the selected slot's start as a timezone-aware datetime.
    """
    current_timezone = timezone.get_current_timezone()

    return timezone.make_aware(
        datetime.combine(slot.date, slot.start_time),
        current_timezone,
    )


def expire_pending_requests_for_slot(slot):
    """
    Expire pending requests and unpaid approved bookings whose
    reservation/payment deadline has passed.

    The existing function name is retained to avoid breaking imports.
    """
    now = timezone.now()

    expired = WaterparkBooking.objects.filter(
        slot=slot,
        status__in=[
            WaterparkBooking.Status.PENDING,
            WaterparkBooking.Status.AWAITING_PAYMENT,
        ],
        reservation_expires_at__isnull=False,
        reservation_expires_at__lte=now,
    )

    return expired.update(
        status=WaterparkBooking.Status.EXPIRED,
        updated_at=now,
    )


@transaction.atomic
def create_waterpark_booking(*, customer, package_id, slot_id, ticket_count):
    if not customer or not customer.is_authenticated:
        raise WaterparkBookingError(
            "Please log in before booking waterpark tickets."
        )

    if not isinstance(ticket_count, int) or isinstance(ticket_count, bool):
        raise WaterparkBookingError("Please enter a valid ticket count.")

    if ticket_count < 1:
        raise WaterparkBookingError("At least one ticket is required.")

    settings_obj = get_waterpark_settings()

    if not settings_obj or not settings_obj.booking_enabled:
        raise WaterparkBookingError(
            "Waterpark bookings are currently unavailable."
        )

    try:
        slot = WaterparkSlot.objects.select_for_update().get(pk=slot_id)
    except WaterparkSlot.DoesNotExist:
        raise WaterparkBookingError("The selected time slot does not exist.")

    if not slot.is_active:
        raise WaterparkBookingError("This time slot is unavailable.")

    now = timezone.now()

    if slot.date < timezone.localdate():
        raise WaterparkBookingError("You cannot book a past date.")

    if get_slot_start_datetime(slot) <= now:
        raise WaterparkBookingError(
            "This time slot has already started and cannot be booked."
        )

    try:
        package = WaterparkPackage.objects.get(
            pk=package_id,
            is_active=True,
        )
    except WaterparkPackage.DoesNotExist:
        raise WaterparkBookingError(
            "The selected package is unavailable."
        )

    if package.price_per_person is None:
        raise WaterparkBookingError(
            "The package price has not been configured yet."
        )

    # Release expired reservations before checking available capacity.
    expire_pending_requests_for_slot(slot)

    reservations = WaterparkBooking.objects.filter(
        slot=slot,
        status__in=RESERVED_STATUSES,
    )

    reserved_groups = reservations.count()

    reserved_people = reservations.aggregate(
        total=Sum("ticket_count")
    )["total"] or 0

    if reserved_groups + 1 > slot.max_groups:
        raise WaterparkBookingError(
            "This time slot has reached its group limit."
        )

    if reserved_people + ticket_count > slot.max_people:
        raise WaterparkBookingError(
            "There are not enough tickets available in this time slot."
        )

    expiry_hours = settings_obj.pending_request_expiry_hours

    reservation_expires_at = None

    if expiry_hours is not None:
        reservation_expires_at = now + timedelta(hours=expiry_hours)

    unit_price = package.price_per_person
    total_amount = unit_price * ticket_count

    booking = WaterparkBooking.objects.create(
        customer=customer,
        package=package,
        slot=slot,
        ticket_count=ticket_count,
        unit_price=unit_price,
        total_amount=total_amount,
        status=WaterparkBooking.Status.PENDING,
        reservation_expires_at=reservation_expires_at,
    )

    # Keep the in-app notification in the same transaction as the booking.
    from apps.bookings.models import Notification
    from apps.hotels.models import Hotel

    Notification.objects.create(
        recipient=customer,
        waterpark_booking=booking,
        notification_type="booking_request",
        title="Waterpark Booking Request Received",
        message=(
            f"Your request for {package.name} on {slot.date} has been received. "
            "The waterpark manager will review it."
        ),
    )
    waterpark_hotel = Hotel.objects.select_related("owner").filter(
        slug="konkan-kinara-shiroda"
    ).first()
    if waterpark_hotel and waterpark_hotel.owner_id:
        Notification.objects.create(
            recipient=waterpark_hotel.owner,
            waterpark_booking=booking,
            notification_type="booking_request",
            title="New Waterpark Booking Request",
            message=(
                f"A request for {package.name} was received for {slot.date}. "
                f"Tickets: {ticket_count}. Please review it in the owner dashboard."
            ),
        )
    return booking


def _lock_booking_and_slot(booking_id):
    """
    Lock the slot first and then the booking.
    This keeps booking decisions consistent with capacity checks.
    """
    try:
        initial_booking = WaterparkBooking.objects.only(
            "id", "slot_id"
        ).get(pk=booking_id)
    except WaterparkBooking.DoesNotExist:
        raise WaterparkBookingError("Booking not found.")

    try:
        slot = WaterparkSlot.objects.select_for_update().get(
            pk=initial_booking.slot_id
        )
    except WaterparkSlot.DoesNotExist:
        raise WaterparkBookingError("The booking time slot was not found.")

    try:
        booking = WaterparkBooking.objects.select_for_update().get(
            pk=booking_id
        )
    except WaterparkBooking.DoesNotExist:
        raise WaterparkBookingError("Booking not found.")

    return slot, booking


@transaction.atomic
def approve_waterpark_booking(*, booking_id, manager, decision_note=""):
    slot, booking = _lock_booking_and_slot(booking_id)

    expire_pending_requests_for_slot(slot)
    booking.refresh_from_db()

    if booking.status != WaterparkBooking.Status.PENDING:
        raise WaterparkBookingError(
            "Only pending bookings can be approved."
        )

    now = timezone.now()
    slot_start = get_slot_start_datetime(slot)

    if slot_start <= now:
        raise WaterparkBookingError(
            "This booking cannot be approved because its time slot "
            "has already started."
        )

    payment_deadline = min(
        now + timedelta(hours=WATERPARK_PAYMENT_HOLD_HOURS),
        slot_start,
    )

    if payment_deadline <= now:
        raise WaterparkBookingError(
            "The payment deadline has already passed. "
            "This booking must remain pending."
        )

    booking.status = WaterparkBooking.Status.AWAITING_PAYMENT
    booking.reviewed_by = manager
    booking.reviewed_at = now
    booking.decision_note = decision_note
    booking.reservation_expires_at = payment_deadline

    booking.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "decision_note",
            "reservation_expires_at",
            "updated_at",
        ]
    )

    from apps.bookings.models import Notification
    Notification.objects.create(
        recipient=booking.customer,
        waterpark_booking=booking,
        notification_type="booking_approved",
        title="Waterpark Booking Approved - Payment Required",
        message=(
            f"Your {booking.package.name} request for {booking.slot.date} was approved. "
            "Complete payment before the reservation deadline shown in your account."
        ),
    )
    return booking


@transaction.atomic
def reject_waterpark_booking(*, booking_id, manager, decision_note=""):
    slot, booking = _lock_booking_and_slot(booking_id)

    expire_pending_requests_for_slot(slot)
    booking.refresh_from_db()

    if booking.status != WaterparkBooking.Status.PENDING:
        raise WaterparkBookingError(
            "Only pending bookings can be rejected."
        )

    booking.status = WaterparkBooking.Status.REJECTED
    booking.reviewed_by = manager
    booking.reviewed_at = timezone.now()
    booking.decision_note = decision_note
    booking.reservation_expires_at = None

    booking.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "decision_note",
            "reservation_expires_at",
            "updated_at",
        ]
    )

    from apps.bookings.models import Notification
    Notification.objects.create(
        recipient=booking.customer,
        waterpark_booking=booking,
        notification_type="booking_rejected",
        title="Waterpark Booking Request Rejected",
        message=(
            f"Your {booking.package.name} request for {booking.slot.date} was rejected. "
            + (f"Manager note: {decision_note}" if decision_note else "")
        ),
    )
    return booking
