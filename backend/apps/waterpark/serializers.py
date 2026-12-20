from django.db.models import Q, Sum
from django.utils import timezone

from rest_framework import serializers

from .booking_services import create_waterpark_booking
from .models import (
    WaterparkBooking,
    WaterparkFacility,
    WaterparkImage,
    WaterparkPackage,
    WaterparkSlot,
)


class WaterparkImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = WaterparkImage
        fields = [
            "id",
            "image_url",
            "alt_text",
            "caption",
            "display_order",
        ]
        read_only_fields = fields


class WaterparkFacilitySerializer(serializers.ModelSerializer):
    images = serializers.SerializerMethodField()

    class Meta:
        model = WaterparkFacility
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "display_order",
            "images",
        ]
        read_only_fields = fields

    def get_images(self, obj):
        images = obj.images.filter(is_active=True)
        return WaterparkImageSerializer(
            images,
            many=True,
            context=self.context,
        ).data


class WaterparkPackageSerializer(serializers.ModelSerializer):
    class Meta:
        model = WaterparkPackage
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "price_per_person",
        ]
        read_only_fields = fields


class WaterparkSlotSerializer(serializers.ModelSerializer):
    available_people = serializers.SerializerMethodField()
    available_groups = serializers.SerializerMethodField()

    class Meta:
        model = WaterparkSlot
        fields = [
            "id",
            "date",
            "start_time",
            "end_time",
            "max_people",
            "max_groups",
            "available_people",
            "available_groups",
            "is_active",
        ]
        read_only_fields = fields

    def _get_reserved_bookings(self, obj):
        """
        Confirmed bookings always reserve capacity.

        Pending and awaiting-payment bookings reserve capacity only
        while their reservation deadline is in the future, or when
        no expiry deadline has been configured.
        """
        now = timezone.now()

        active_temporary_reservations = (
            Q(
                status__in=[
                    WaterparkBooking.Status.PENDING,
                    WaterparkBooking.Status.AWAITING_PAYMENT,
                ],
            )
            & (
                Q(reservation_expires_at__isnull=True)
                | Q(reservation_expires_at__gt=now)
            )
        )

        return obj.bookings.filter(
            Q(status=WaterparkBooking.Status.CONFIRMED)
            | active_temporary_reservations
        )

    def get_available_people(self, obj):
        reserved_people = (
            self._get_reserved_bookings(obj).aggregate(
                total=Sum("ticket_count")
            )["total"] or 0
        )

        return max(0, obj.max_people - reserved_people)

    def get_available_groups(self, obj):
        reserved_groups = self._get_reserved_bookings(obj).count()

        return max(0, obj.max_groups - reserved_groups)


class WaterparkBookingSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        source="customer.username",
        read_only=True,
    )
    package_name = serializers.CharField(
        source="package.name",
        read_only=True,
    )
    slot_date = serializers.DateField(
        source="slot.date",
        read_only=True,
    )
    slot_start_time = serializers.TimeField(
        source="slot.start_time",
        read_only=True,
    )
    slot_end_time = serializers.TimeField(
        source="slot.end_time",
        read_only=True,
    )
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = WaterparkBooking
        fields = [
            "id",
            "reference",
            "customer_name",
            "package",
            "package_name",
            "slot",
            "slot_date",
            "slot_start_time",
            "slot_end_time",
            "ticket_count",
            "unit_price",
            "total_amount",
            "status",
            "status_display",
            "reviewed_at",
            "decision_note",
            "reservation_expires_at",
            "created_at",
        ]
        read_only_fields = fields


class WaterparkBookingCreateSerializer(serializers.Serializer):
    package_id = serializers.IntegerField(min_value=1)
    slot_id = serializers.IntegerField(min_value=1)
    ticket_count = serializers.IntegerField(
        min_value=1,
        max_value=32767,
    )

    def create(self, validated_data):
        request = self.context.get("request")

        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Please log in before booking waterpark tickets."
            )

        try:
            return create_waterpark_booking(
                customer=request.user,
                package_id=validated_data["package_id"],
                slot_id=validated_data["slot_id"],
                ticket_count=validated_data["ticket_count"],
            )
        except Exception as exc:
            from .booking_services import WaterparkBookingError

            if isinstance(exc, WaterparkBookingError):
                raise serializers.ValidationError(str(exc))

            raise
