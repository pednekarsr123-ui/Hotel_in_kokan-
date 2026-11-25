from django.db.models import Q
from django.utils.dateparse import parse_date

from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated

from .models import Payment


class PaymentHistoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class PaymentHistorySerializer(serializers.ModelSerializer):
    booking_id = serializers.IntegerField(
        source="booking.id",
        read_only=True
    )
    hotel_name = serializers.CharField(
        source="booking.hotel.name",
        read_only=True
    )
    room_name = serializers.CharField(
        source="booking.room.name",
        read_only=True,
        allow_null=True
    )
    check_in = serializers.DateField(
        source="booking.check_in",
        read_only=True
    )
    check_out = serializers.DateField(
        source="booking.check_out",
        read_only=True
    )

    class Meta:
        model = Payment
        fields = [
            "id",
            "booking_id",
            "hotel_name",
            "room_name",
            "check_in",
            "check_out",
            "provider",
            "provider_order_id",
            "provider_payment_id",
            "amount",
            "currency",
            "status",
            "method",
            "created_at",
            "paid_at",
        ]
        read_only_fields = fields


class PaymentHistoryView(generics.ListAPIView):
    serializer_class = PaymentHistorySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = PaymentHistoryPagination

    def get_queryset(self):
        user = self.request.user

        queryset = Payment.objects.select_related(
            "booking",
            "booking__hotel",
            "booking__room",
            "user"
        )

        if not (user.is_staff or user.is_superuser):
            queryset = queryset.filter(
                Q(user=user) |
                Q(booking__hotel__owner=user)
            )

        status_filter = self.request.query_params.get("status")

        if status_filter:
            valid_statuses = {
                value for value, label in Payment.STATUS
            }

            if status_filter not in valid_statuses:
                raise ValidationError({
                    "status": "Invalid payment status."
                })

            queryset = queryset.filter(status=status_filter)

        booking_id = self.request.query_params.get("booking_id")

        if booking_id:
            try:
                booking_id = int(booking_id)
                if booking_id <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                raise ValidationError({
                    "booking_id": "Enter a valid booking ID."
                })

            queryset = queryset.filter(booking_id=booking_id)

        date_from_value = self.request.query_params.get("date_from")
        date_to_value = self.request.query_params.get("date_to")

        if date_from_value:
            date_from = parse_date(date_from_value)

            if not date_from:
                raise ValidationError({
                    "date_from": "Use YYYY-MM-DD format."
                })

            queryset = queryset.filter(
                created_at__date__gte=date_from
            )

        if date_to_value:
            date_to = parse_date(date_to_value)

            if not date_to:
                raise ValidationError({
                    "date_to": "Use YYYY-MM-DD format."
                })

            queryset = queryset.filter(
                created_at__date__lte=date_to
            )

        if date_from_value and date_to_value:
            if date_from > date_to:
                raise ValidationError({
                    "date_to": "End date cannot be before start date."
                })

        return queryset.order_by("-created_at", "-id")
