from collections import defaultdict

from django.db.models import Q
from django.utils import timezone

from .models import Booking


def get_max_simultaneous_room_occupancy(
    room,
    check_in,
    check_out,
    *,
    exclude_booking_id=None,
    now=None,
):
    """Return the maximum number of rooms occupied on any night in a stay.

    Booking ranges are half-open: check-in is occupied, check-out is not.
    This permits a checkout and another check-in on the same date.
    """
    if check_out <= check_in:
        return 0

    now = now or timezone.now()
    bookings = Booking.objects.filter(
        room=room,
        check_in__lt=check_out,
        check_out__gt=check_in,
    ).filter(
        Q(status="confirmed")
        | Q(status="awaiting_payment", hold_expires_at__gt=now)
    )

    if exclude_booking_id is not None:
        bookings = bookings.exclude(pk=exclude_booking_id)

    events = defaultdict(int)

    for booking in bookings.only("check_in", "check_out", "room_count"):
        occupied_start = max(check_in, booking.check_in)
        occupied_end = min(check_out, booking.check_out)
        if occupied_start < occupied_end:
            events[occupied_start] += booking.room_count
            events[occupied_end] -= booking.room_count

    occupied = 0
    maximum = 0
    for day in sorted(events):
        occupied += events[day]
        maximum = max(maximum, occupied)

    return maximum


def get_room_availability(room, check_in, check_out, *, exclude_booking_id=None, now=None):
    """Return (maximum occupied rooms, currently available rooms)."""
    occupied = get_max_simultaneous_room_occupancy(
        room,
        check_in,
        check_out,
        exclude_booking_id=exclude_booking_id,
        now=now,
    )
    available = max(int(room.total_rooms) - occupied, 0)
    return occupied, available
