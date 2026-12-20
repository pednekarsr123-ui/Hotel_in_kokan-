
from datetime import datetime, time, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date

from rest_framework import viewsets, status, mixins
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.permissions import (
    IsAuthenticated,
    IsAdminUser,
    AllowAny
)
from rest_framework.response import Response

from apps.hotels.models import Room

from .models import Booking, Notification
from .hold_utils import expire_booking_holds
from .serializers import BookingSerializer, NotificationSerializer
from .inventory import get_room_availability
from .visibility import hidden_record_ids


class BookingViewSet(viewsets.ModelViewSet):
    serializer_class = BookingSerializer

    def get_permissions(self):
        if self.action == "availability":
            return [AllowAny()]

        if self.action in ["update", "partial_update", "destroy"]:
            return [IsAdminUser()]

        return [IsAuthenticated()]

    def get_queryset(self):
        queryset = Booking.objects.select_related(
            "hotel",
            "room",
            "user"
        ).order_by("-created_at")

        user = self.request.user

        if user.is_staff:
            queryset = queryset
        else:
            queryset = queryset.filter(
                Q(user=user) | Q(hotel__owner=user)
            ).distinct()

        return queryset.exclude(
            pk__in=hidden_record_ids(user, "booking")
        )

    def create(self, request, *args, **kwargs):
        with transaction.atomic():
            room_id = request.data.get("room")

            if room_id:
                try:
                    room_id = int(room_id)
                except (ValueError, TypeError):
                    room_id = None

                if room_id:
                    locked_room = Room.objects.select_for_update().filter(
                        pk=room_id
                    ).first()

                    if locked_room is None:
                        raise ValidationError({
                            "room": "The selected room does not exist."
                        })

            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)

            booking = serializer.save(
                user=request.user,
                owner_response_due_at=timezone.now() + timedelta(hours=24)
            )
            owner = booking.hotel.owner

            if owner:
                Notification.objects.create(
                    recipient=owner,
                    booking=booking,
                    notification_type="booking_request",
                    title="New Booking Request",
                    message=(
                        f"New booking #{booking.id} received for "
                        f"{booking.hotel.name}. "
                        f"Check-in: {booking.check_in}. "
                        f"Check-out: {booking.check_out}. "
                        f"Rooms requested: {booking.room_count}. "
                        f"Owner response due: "
                        f"{timezone.localtime(booking.owner_response_due_at):%d %b %Y, %I:%M %p}. "
                        f"Guest: {request.user.username}."
                    )
                )

            return Response(
                BookingSerializer(booking).data,
                status=status.HTTP_201_CREATED,
                headers=self.get_success_headers(serializer.data)
            )

    def _update_booking(self, request, partial):
        with transaction.atomic():
            current = self.get_object()
            room_ids = set()

            if current.room_id:
                room_ids.add(current.room_id)

            requested_room = request.data.get("room")

            if requested_room is not None:
                try:
                    room_ids.add(int(requested_room))
                except (ValueError, TypeError):
                    pass

            list(
                Room.objects.select_for_update()
                .filter(pk__in=room_ids)
                .order_by("pk")
            )

            booking = Booking.objects.select_for_update().get(
                pk=current.pk
            )

            serializer = self.get_serializer(
                booking,
                data=request.data,
                partial=partial
            )

            serializer.is_valid(raise_exception=True)
            serializer.save()

            return Response(serializer.data)

    def update(self, request, *args, **kwargs):
        return self._update_booking(request, partial=False)

    def partial_update(self, request, *args, **kwargs):
        return self._update_booking(request, partial=True)

    def destroy(self, request, *args, **kwargs):
        with transaction.atomic():
            current = self.get_object()

            if current.room_id:
                Room.objects.select_for_update().get(
                    pk=current.room_id
                )

            booking = Booking.objects.select_for_update().get(
                pk=current.pk
            )

            booking.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=False,
        methods=["get"],
        permission_classes=[IsAuthenticated]
    )
    def owner_bookings(self, request):
        expire_booking_holds()

        queryset = Booking.objects.select_related(
            "hotel",
            "room",
            "user"
        ).order_by("-created_at")

        if not request.user.is_staff:
            queryset = queryset.filter(
                hotel__owner=request.user
            )

        queryset = queryset.exclude(
            pk__in=hidden_record_ids(request.user, "booking")
        )

        return Response(
            self.get_serializer(queryset, many=True).data
        )

    @action(
        detail=False,
        methods=["get"],
        permission_classes=[AllowAny]
    )
    def availability(self, request):
        expire_booking_holds()

        room_id = request.query_params.get("room")
        hotel_id = request.query_params.get("hotel")
        check_in_value = request.query_params.get("check_in")
        check_out_value = request.query_params.get("check_out")
        room_count_value = request.query_params.get("room_count", "1")

        if not all([
            room_id,
            hotel_id,
            check_in_value,
            check_out_value
        ]):
            raise ValidationError({
                "detail": "Provide room, hotel, check_in and check_out."
            })

        check_in = parse_date(check_in_value)
        check_out = parse_date(check_out_value)

        if not check_in or not check_out:
            raise ValidationError({
                "detail": "Enter valid dates in YYYY-MM-DD format."
            })

        if check_in < timezone.localdate():
            raise ValidationError({
                "check_in": "Check-in cannot be in the past."
            })

        if check_out <= check_in:
            raise ValidationError({
                "check_out": "Check-out must be after check-in."
            })

        try:
            requested_rooms = int(room_count_value)
        except (ValueError, TypeError):
            raise ValidationError({
                "room_count": "Enter a valid room quantity."
            })

        if requested_rooms < 1 or requested_rooms > 20:
            raise ValidationError({
                "room_count": "Select between 1 and 20 rooms."
            })

        try:
            room = Room.objects.get(
                pk=room_id,
                hotel_id=hotel_id
            )
        except (Room.DoesNotExist, ValueError, TypeError):
            raise ValidationError({
                "room": "The selected room was not found in this hotel."
            })

        if not room.is_active:
            return Response({
                "available": False,
                "total_rooms": room.total_rooms,
                "booked_rooms": 0,
                "available_rooms": 0,
                "requested_rooms": requested_rooms,
                "message": "This room is currently inactive."
            })

        booked_rooms, available_rooms = get_room_availability(
            room,
            check_in,
            check_out,
        )

        return Response({
            "room": room.id,
            "hotel": room.hotel_id,
            "check_in": check_in,
            "check_out": check_out,
            "total_rooms": room.total_rooms,
            "booked_rooms": booked_rooms,
            "available_rooms": available_rooms,
            "requested_rooms": requested_rooms,
            "available": available_rooms >= requested_rooms
        })

    def _check_owner_permission(self, booking):
        if not self.request.user.is_staff:
            if booking.hotel.owner_id != self.request.user.id:
                raise PermissionDenied(
                    "You cannot manage this hotel's booking."
                )

    def _approve_booking(self, pk):
        expire_booking_holds()

        with transaction.atomic():
            current = self.get_object()
            self._check_owner_permission(current)

            if not current.room_id:
                raise ValidationError({
                    "room": "This booking has no assigned room."
                })

            Room.objects.select_for_update().get(
                pk=current.room_id
            )

            booking = Booking.objects.select_for_update().get(
                pk=current.pk
            )

            if booking.status != "pending":
                return Response(
                    {
                        "detail": "Only pending bookings can be approved."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            room = Room.objects.get(pk=booking.room_id)

            if not room.is_active:
                raise ValidationError({
                    "room": "This room is currently inactive."
                })

            now = timezone.now()
            booked_rooms, available_rooms = get_room_availability(
                room,
                booking.check_in,
                booking.check_out,
                exclude_booking_id=booking.pk,
                now=now,
            )

            if booking.room_count > available_rooms:
                raise ValidationError({
                    "room": (
                        "There are not enough rooms available "
                        "for these dates."
                    )
                })

            # Payment deadline rules:
            # More than 6 days before check-in: 5 days from approval.
            # 6 days or less: 10:00 AM on the check-in date.
            if (booking.check_in - timezone.localdate(now)).days > 6:
                payment_deadline = now + timedelta(days=5)
            else:
                local_deadline = datetime.combine(
                    booking.check_in,
                    time(hour=10, minute=0)
                )
                payment_deadline = timezone.make_aware(
                    local_deadline,
                    timezone.get_current_timezone()
                )

            if payment_deadline <= now:
                return Response(
                    {
                        "detail": (
                            "This booking cannot be approved because "
                            "the payment deadline of 10:00 AM on the "
                            "check-in date has already passed. "
                            "The booking remains pending."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            booking.status = "awaiting_payment"
            booking.hold_expires_at = payment_deadline

            booking.save(update_fields=[
                "status",
                "hold_expires_at"
            ])

            Notification.objects.create(
                recipient=booking.user,
                booking=booking,
                notification_type="booking_approved",
                title="Booking Approved - Payment Required",
                message=(
                    f"Your booking #{booking.id} at "
                    f"{booking.hotel.name} has been approved. "
                    f"Your room is temporarily held until "
                    f"{timezone.localtime(payment_deadline).strftime('%d %b %Y, %I:%M %p')}. "
                    f"Your 50% advance payment is "
                    f"INR {booking.advance_amount}. "
                    f"Complete payment by this deadline to confirm "
                    f"your booking."
                )
            )

        return Response(BookingSerializer(booking).data)

    def _reject_booking(self, pk):
        with transaction.atomic():
            current = self.get_object()
            self._check_owner_permission(current)

            if current.room_id:
                Room.objects.select_for_update().get(
                    pk=current.room_id
                )

            booking = Booking.objects.select_for_update().get(
                pk=current.pk
            )

            if booking.status != "pending":
                return Response(
                    {
                        "detail": "Only pending bookings can be rejected."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            booking.status = "rejected"
            booking.hold_expires_at = None

            booking.save(update_fields=[
                "status",
                "hold_expires_at"
            ])

            Notification.objects.create(
                recipient=booking.user,
                booking=booking,
                notification_type="booking_rejected",
                title="Booking Request Rejected",
                message=(
                    f"Your booking request #{booking.id} at "
                    f"{booking.hotel.name} was not accepted by the hotel. "
                    "You may submit another booking request."
                )
            )

        return Response(BookingSerializer(booking).data)

    def _cancel_booking(self, pk):
        from .models import Payment

        with transaction.atomic():
            current = self.get_object()
            self._check_owner_permission(current)

            if current.room_id:
                Room.objects.select_for_update().get(
                    pk=current.room_id
                )

            booking = Booking.objects.select_for_update().get(
                pk=current.pk
            )

            if booking.status not in ["pending", "awaiting_payment"]:
                return Response(
                    {
                        "detail": (
                            "Only pending or awaiting-payment bookings "
                            "can be cancelled by the hotel at this stage."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            protected_payment_statuses = [
                "authorized",
                "captured",
                "late_paid_review"
            ]

            protected_payments = list(
                Payment.objects.select_for_update().filter(
                    booking=booking,
                    status__in=protected_payment_statuses
                ).values_list("status", flat=True)
            )

            if protected_payments:
                return Response(
                    {
                        "detail": (
                            "This booking has a payment that must be "
                            "resolved before cancellation. Please review "
                            "the payment status first."
                        ),
                        "payment_statuses": protected_payments
                    },
                    status=status.HTTP_409_CONFLICT
                )

            booking.status = "cancelled"
            booking.hold_expires_at = None

            booking.save(update_fields=[
                "status",
                "hold_expires_at"
            ])

            Notification.objects.create(
                recipient=booking.user,
                booking=booking,
                notification_type="booking_cancelled",
                title="Booking Request Cancelled",
                message=(
                    f"Your booking #{booking.id} at "
                    f"{booking.hotel.name} has been cancelled by the hotel."
                )
            )

        return Response(BookingSerializer(booking).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._approve_booking(pk)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        return self._approve_booking(pk)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._reject_booking(pk)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._cancel_booking(pk)


class NotificationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet
):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(
            recipient=self.request.user
        ).exclude(
            pk__in=hidden_record_ids(self.request.user, "notification")
        ).select_related(
            "booking", "booking__hotel",
            "waterpark_booking", "waterpark_booking__package",
            "waterpark_booking__slot", "hall_booking",
            "hall_booking__hall", "hall_booking__slot",
        ).order_by("-created_at")

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        notification = self.get_object()

        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])

        return Response(
            NotificationSerializer(notification).data
        )

    @action(detail=False, methods=["post"])
    def mark_all_read(self, request):
        self.get_queryset().filter(
            is_read=False
        ).update(is_read=True)

        return Response({
            "detail": "All notifications marked as read."
        })
