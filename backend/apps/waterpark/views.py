
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .booking_services import (
    WaterparkBookingError,
    approve_waterpark_booking,
    expire_pending_requests_for_slot,
    reject_waterpark_booking,
)
from .models import (
    WaterparkBooking,
    WaterparkFacility,
    WaterparkPackage,
    WaterparkSlot,
)
from .permissions import IsWaterparkManager
from .serializers import (
    WaterparkBookingCreateSerializer,
    WaterparkBookingSerializer,
    WaterparkFacilitySerializer,
    WaterparkPackageSerializer,
    WaterparkSlotSerializer,
)


class WaterparkFacilityListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        facilities = WaterparkFacility.objects.filter(
            is_active=True
        ).prefetch_related("images")

        serializer = WaterparkFacilitySerializer(
            facilities,
            many=True,
            context={"request": request},
        )

        return Response(serializer.data)


class WaterparkPackageListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        packages = WaterparkPackage.objects.filter(
            is_active=True,
            price_per_person__isnull=False,
        )

        serializer = WaterparkPackageSerializer(
            packages,
            many=True,
            context={"request": request},
        )

        return Response(serializer.data)


class WaterparkSlotListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        slots = WaterparkSlot.objects.filter(
            is_active=True,
            date__gte=timezone.localdate(),
        ).order_by("date", "start_time")

        # Release expired pending reservations before displaying availability.
        for slot in slots:
            expire_pending_requests_for_slot(slot)

        serializer = WaterparkSlotSerializer(
            slots,
            many=True,
            context={"request": request},
        )

        return Response(serializer.data)


class WaterparkBookingCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = WaterparkBookingCreateSerializer(
            data=request.data,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)
        booking = serializer.save()

        return Response(
            {
                "message": (
                    "Your waterpark booking request has been submitted. "
                    "It is pending owner approval."
                ),
                "booking": WaterparkBookingSerializer(booking).data,
            },
            status=status.HTTP_201_CREATED,
        )


class MyWaterparkBookingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        bookings = WaterparkBooking.objects.filter(
            customer=request.user
        ).select_related(
            "customer",
            "package",
            "slot",
        )

        serializer = WaterparkBookingSerializer(
            bookings,
            many=True,
        )

        return Response(serializer.data)


class OwnerWaterparkBookingsView(APIView):
    permission_classes = [IsWaterparkManager]

    def get(self, request):
        bookings = WaterparkBooking.objects.select_related(
            "customer",
            "package",
            "slot",
            "reviewed_by",
        ).all()

        return Response(
            WaterparkBookingSerializer(
                bookings,
                many=True,
            ).data
        )


class OwnerWaterparkBookingDecisionView(APIView):
    permission_classes = [IsWaterparkManager]

    def post(self, request, booking_id, decision):
        if decision not in ["approve", "reject"]:
            raise ValidationError({
                "decision": "Choose approve or reject."
            })

        decision_note = request.data.get("decision_note", "")

        if not isinstance(decision_note, str):
            raise ValidationError({
                "decision_note": "Enter a valid text value."
            })

        decision_note = decision_note.strip()

        if len(decision_note) > 2000:
            raise ValidationError({
                "decision_note": "The note cannot exceed 2000 characters."
            })

        try:
            if decision == "approve":
                booking = approve_waterpark_booking(
                    booking_id=booking_id,
                    manager=request.user,
                    decision_note=decision_note,
                )
            else:
                booking = reject_waterpark_booking(
                    booking_id=booking_id,
                    manager=request.user,
                    decision_note=decision_note,
                )

        except WaterparkBookingError as exc:
            raise ValidationError({"detail": str(exc)})

        return Response({
            "message": (
                "Booking approved. Payment is now awaited."
                if decision == "approve"
                else "Booking rejected. Its reserved capacity has been released."
            ),
            "booking": WaterparkBookingSerializer(booking).data,
        })
