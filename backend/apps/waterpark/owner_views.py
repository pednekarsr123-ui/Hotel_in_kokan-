
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .booking_services import (
    RESERVED_STATUSES,
    expire_pending_requests_for_slot,
)
from .models import (
    WaterparkBooking,
    WaterparkPackage,
    WaterparkSettings,
    WaterparkSlot,
)
from .permissions import IsWaterparkManager
from .owner_serializers import (
    OwnerWaterparkPackageSerializer,
    OwnerWaterparkSettingsSerializer,
    OwnerWaterparkSlotSerializer,
)


class OwnerWaterparkPackageListView(APIView):
    permission_classes = [IsWaterparkManager]

    def get(self, request):
        packages = WaterparkPackage.objects.all()

        serializer = OwnerWaterparkPackageSerializer(
            packages,
            many=True,
        )

        return Response(serializer.data)


class OwnerWaterparkPackageDetailView(APIView):
    permission_classes = [IsWaterparkManager]

    def patch(self, request, package_id):
        package = get_object_or_404(
            WaterparkPackage,
            pk=package_id,
        )

        serializer = OwnerWaterparkPackageSerializer(
            package,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response({
            "message": "Waterpark package updated successfully.",
            "package": serializer.data,
        })


class OwnerWaterparkSlotListView(APIView):
    permission_classes = [IsWaterparkManager]

    def get(self, request):
        slots = WaterparkSlot.objects.all().order_by(
            "date",
            "start_time",
        )

        serializer = OwnerWaterparkSlotSerializer(
            slots,
            many=True,
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = OwnerWaterparkSlotSerializer(
            data=request.data,
        )

        serializer.is_valid(raise_exception=True)

        try:
            slot = serializer.save()
        except IntegrityError:
            raise ValidationError({
                "detail": (
                    "A time slot with the same date and time "
                    "already exists."
                )
            })

        return Response(
            {
                "message": "Waterpark time slot created successfully.",
                "slot": OwnerWaterparkSlotSerializer(slot).data,
            },
            status=status.HTTP_201_CREATED,
        )


class OwnerWaterparkSlotDetailView(APIView):
    permission_classes = [IsWaterparkManager]

    def patch(self, request, slot_id):
        initial_slot = get_object_or_404(
            WaterparkSlot,
            pk=slot_id,
        )

        try:
            with transaction.atomic():
                slot = WaterparkSlot.objects.select_for_update().get(
                    pk=initial_slot.pk,
                )

                # Release expired pending reservations first.
                expire_pending_requests_for_slot(slot)

                serializer = OwnerWaterparkSlotSerializer(
                    slot,
                    data=request.data,
                    partial=True,
                )

                serializer.is_valid(raise_exception=True)

                existing_bookings = WaterparkBooking.objects.filter(
                    slot=slot,
                )

                has_bookings = existing_bookings.exists()

                changing_schedule = any(
                    field in request.data
                    for field in ["date", "start_time", "end_time"]
                )

                if has_bookings and changing_schedule:
                    raise ValidationError({
                        "detail": (
                            "The date and time of a slot cannot be "
                            "changed after bookings have been created."
                        )
                    })

                reserved_bookings = existing_bookings.filter(
                    status__in=RESERVED_STATUSES,
                )

                reserved_people = (
                    reserved_bookings.aggregate(
                        total=Sum("ticket_count")
                    )["total"] or 0
                )

                reserved_groups = reserved_bookings.count()

                new_max_people = serializer.validated_data.get(
                    "max_people",
                    slot.max_people,
                )

                new_max_groups = serializer.validated_data.get(
                    "max_groups",
                    slot.max_groups,
                )

                if new_max_people < reserved_people:
                    raise ValidationError({
                        "max_people": (
                            f"There are already {reserved_people} "
                            "reserved tickets. Capacity cannot be "
                            "reduced below this number."
                        )
                    })

                if new_max_groups < reserved_groups:
                    raise ValidationError({
                        "max_groups": (
                            f"There are already {reserved_groups} "
                            "reserved groups. Capacity cannot be "
                            "reduced below this number."
                        )
                    })

                serializer.save()

        except IntegrityError:
            raise ValidationError({
                "detail": (
                    "Another time slot already exists with "
                    "the same date and time."
                )
            })

        return Response({
            "message": "Waterpark time slot updated successfully.",
            "slot": OwnerWaterparkSlotSerializer(slot).data,
        })


class OwnerWaterparkSettingsView(APIView):
    permission_classes = [IsWaterparkManager]

    def get(self, request):
        settings_obj, created = WaterparkSettings.objects.get_or_create(
            pk=1,
        )

        serializer = OwnerWaterparkSettingsSerializer(settings_obj)

        return Response(serializer.data)

    def patch(self, request):
        settings_obj, created = WaterparkSettings.objects.get_or_create(
            pk=1,
        )

        serializer = OwnerWaterparkSettingsSerializer(
            settings_obj,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response({
            "message": "Waterpark settings updated successfully.",
            "settings": serializer.data,
        })
