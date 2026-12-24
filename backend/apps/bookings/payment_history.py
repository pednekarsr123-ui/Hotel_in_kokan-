from django.db.models import Q
from django.utils.dateparse import parse_date

from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated

from apps.waterpark.permissions import is_waterpark_manager

from .models import Payment
from .visibility import hidden_record_ids


class PaymentHistoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class PaymentHistorySerializer(serializers.ModelSerializer):
    booking_type = serializers.SerializerMethodField()
    booking_id = serializers.SerializerMethodField()
    hotel_name = serializers.SerializerMethodField()
    room_name = serializers.SerializerMethodField()
    check_in = serializers.SerializerMethodField()
    check_out = serializers.SerializerMethodField()
    waterpark_booking_id = serializers.SerializerMethodField()
    waterpark_reference = serializers.SerializerMethodField()
    package_name = serializers.SerializerMethodField()
    visit_date = serializers.SerializerMethodField()
    slot_start_time = serializers.SerializerMethodField()
    slot_end_time = serializers.SerializerMethodField()
    ticket_count = serializers.SerializerMethodField()
    hall_booking_id = serializers.SerializerMethodField()
    hall_name = serializers.SerializerMethodField()
    hall_event_type = serializers.SerializerMethodField()
    hall_visit_date = serializers.SerializerMethodField()
    hall_slot_start = serializers.SerializerMethodField()
    hall_slot_end = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "id", "booking_type", "booking_id", "hotel_name", "room_name",
            "check_in", "check_out", "waterpark_booking_id",
            "waterpark_reference", "package_name", "visit_date",
            "slot_start_time", "slot_end_time", "ticket_count",
            "hall_booking_id", "hall_name", "hall_event_type", "hall_visit_date",
            "hall_slot_start", "hall_slot_end", "provider_account", "provider_mode", "provider",
            "provider_order_id", "provider_payment_id", "amount", "currency",
            "status", "method", "created_at", "paid_at",
        ]
        read_only_fields = fields

    def get_booking_type(self, obj):
        if obj.hall_booking_id:
            return "wedding_hall"
        return "waterpark" if obj.waterpark_booking_id else "hotel"

    def get_booking_id(self, obj):
        return obj.booking_id

    def get_hotel_name(self, obj):
        return obj.booking.hotel.name if obj.booking_id else None

    def get_room_name(self, obj):
        return obj.booking.room.name if obj.booking_id and obj.booking.room_id else None

    def get_check_in(self, obj):
        return obj.booking.check_in if obj.booking_id else None

    def get_check_out(self, obj):
        return obj.booking.check_out if obj.booking_id else None

    def get_waterpark_booking_id(self, obj):
        return obj.waterpark_booking_id

    def get_waterpark_reference(self, obj):
        return str(obj.waterpark_booking.reference) if obj.waterpark_booking_id else None

    def get_package_name(self, obj):
        return obj.waterpark_booking.package.name if obj.waterpark_booking_id else None

    def get_visit_date(self, obj):
        return obj.waterpark_booking.slot.date if obj.waterpark_booking_id else None

    def get_slot_start_time(self, obj):
        return obj.waterpark_booking.slot.start_time if obj.waterpark_booking_id else None

    def get_slot_end_time(self, obj):
        return obj.waterpark_booking.slot.end_time if obj.waterpark_booking_id else None

    def get_ticket_count(self, obj):
        return obj.waterpark_booking.ticket_count if obj.waterpark_booking_id else None

    def get_hall_booking_id(self, obj):
        return obj.hall_booking_id

    def get_hall_name(self, obj):
        return obj.hall_booking.hall.title if obj.hall_booking_id else None

    def get_hall_event_type(self, obj):
        return obj.hall_booking.event_type if obj.hall_booking_id else None

    def get_hall_visit_date(self, obj):
        return obj.hall_booking.slot.date if obj.hall_booking_id else None

    def get_hall_slot_start(self, obj):
        return obj.hall_booking.slot.start_time if obj.hall_booking_id else None

    def get_hall_slot_end(self, obj):
        return obj.hall_booking.slot.end_time if obj.hall_booking_id else None


class PaymentHistoryView(generics.ListAPIView):
    serializer_class = PaymentHistorySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = PaymentHistoryPagination

    def get_queryset(self):
        user = self.request.user
        queryset = Payment.objects.select_related(
            "booking", "booking__hotel", "booking__room", "user",
            "waterpark_booking", "waterpark_booking__package",
            "waterpark_booking__slot",
            "hall_booking", "hall_booking__hall", "hall_booking__hall__hotel", "hall_booking__slot",
        )

        if not (user.is_staff or user.is_superuser):
            access_filter = Q(user=user) | Q(booking__hotel__owner=user) | Q(hall_booking__hall__hotel__owner=user)
            if is_waterpark_manager(user):
                access_filter |= Q(waterpark_booking__isnull=False)
            queryset = queryset.filter(access_filter)

        queryset = queryset.exclude(pk__in=hidden_record_ids(user, "payment"))

        status_filter = self.request.query_params.get("status")
        if status_filter:
            valid_statuses = {value for value, _label in Payment.STATUS}
            if status_filter not in valid_statuses:
                raise ValidationError({"status": "Invalid payment status."})
            queryset = queryset.filter(status=status_filter)

        booking_id = self.request.query_params.get("booking_id")
        waterpark_booking_id = self.request.query_params.get("waterpark_booking_id")
        hall_booking_id = self.request.query_params.get("hall_booking_id")
        supplied_filters = [bool(x) for x in (booking_id, waterpark_booking_id, hall_booking_id)]
        if sum(supplied_filters) > 1:
            raise ValidationError({"booking_id": "Filter by only one booking type at a time."})

        for parameter, value, field in (
            ("booking_id", booking_id, "booking_id"),
            ("waterpark_booking_id", waterpark_booking_id, "waterpark_booking_id"),
            ("hall_booking_id", hall_booking_id, "hall_booking_id"),
        ):
            if value:
                try:
                    parsed = int(value)
                    if parsed <= 0:
                        raise ValueError
                except (ValueError, TypeError):
                    raise ValidationError({parameter: "Enter a valid booking ID."})
                queryset = queryset.filter(**{field: parsed})

        date_from_value = self.request.query_params.get("date_from")
        date_to_value = self.request.query_params.get("date_to")
        date_from = parse_date(date_from_value) if date_from_value else None
        date_to = parse_date(date_to_value) if date_to_value else None
        if date_from_value and not date_from:
            raise ValidationError({"date_from": "Use YYYY-MM-DD format."})
        if date_to_value and not date_to:
            raise ValidationError({"date_to": "Use YYYY-MM-DD format."})
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": "End date cannot be before start date."})

        return queryset.order_by("-created_at", "-id")
