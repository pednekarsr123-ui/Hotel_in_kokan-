
from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

from rest_framework import serializers

from .models import Booking, Notification, Payment
from .inventory import get_max_simultaneous_room_occupancy


class BookingSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(
        source="hotel.name",
        read_only=True
    )

    room_name = serializers.CharField(
        source="room.name",
        read_only=True,
        allow_null=True
    )

    customer_name = serializers.CharField(
        source="user.username",
        read_only=True
    )

    customer_email = serializers.EmailField(
        source="user.email",
        read_only=True
    )

    customer_phone = serializers.CharField(
        source="user.phone_number",
        read_only=True,
        allow_blank=True
    )

    latest_payment_status = serializers.SerializerMethodField()
    latest_payment_id = serializers.SerializerMethodField()
    owner_response_overdue = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "hotel",
            "hotel_name",
            "room",
            "room_name",
            "customer_name",
            "customer_email",
            "customer_phone",
            "check_in",
            "check_out",
            "guests",
            "room_count",
            "total_amount",
            "advance_amount",
            "balance_amount",
            "latest_payment_status",
            "latest_payment_id",
            "customer_note",
            "status",
            "hold_expires_at",
            "owner_response_due_at",
            "owner_response_overdue",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "status",
            "hold_expires_at",
            "owner_response_due_at",
            "owner_response_overdue",
            "created_at",
            "customer_name",
            "customer_email",
            "customer_phone",
            "hotel_name",
            "room_name",
            "total_amount",
            "advance_amount",
            "balance_amount",
            "latest_payment_status",
        ]

    def get_owner_response_overdue(self, obj):
        return bool(
            obj.status == "pending"
            and obj.owner_response_due_at
            and obj.owner_response_due_at <= timezone.now()
        )

    def get_latest_payment_status(self, obj):
        payment = obj.payments.order_by("-created_at").only(
            "status"
        ).first()

        return payment.status if payment else None

    def get_latest_payment_id(self, obj):
        payment = obj.payments.order_by("-created_at").only(
            "id"
        ).first()

        return payment.id if payment else None

    def validate(self, attrs):
        instance = self.instance

        check_in = attrs.get(
            "check_in",
            instance.check_in if instance else None
        )

        check_out = attrs.get(
            "check_out",
            instance.check_out if instance else None
        )

        guests = attrs.get(
            "guests",
            instance.guests if instance else 1
        )

        room_count = attrs.get(
            "room_count",
            instance.room_count if instance else 1
        )

        room = attrs.get(
            "room",
            instance.room if instance else None
        )

        hotel = attrs.get(
            "hotel",
            instance.hotel if instance else None
        )

        if check_in and check_out:
            if check_out <= check_in:
                raise serializers.ValidationError({
                    "check_out": "Check-out must be after check-in."
                })

            if not instance and check_in < timezone.localdate():
                raise serializers.ValidationError({
                    "check_in": "Check-in cannot be in the past."
                })

        if guests < 1:
            raise serializers.ValidationError({
                "guests": "At least one guest is required."
            })

        if room_count < 1:
            raise serializers.ValidationError({
                "room_count": "At least one room is required."
            })

        if not room:
            raise serializers.ValidationError({
                "room": "Please select a room."
            })

        if not hotel:
            raise serializers.ValidationError({
                "hotel": "Please select a hotel."
            })

        if room.hotel_id != hotel.id:
            raise serializers.ValidationError({
                "room": "The selected room does not belong to this hotel."
            })

        if not room.is_active:
            raise serializers.ValidationError({
                "room": "This room is currently unavailable."
            })

        maximum_guests = room.max_guests * room_count

        if guests > maximum_guests:
            raise serializers.ValidationError({
                "guests": (
                    f"These rooms allow a maximum of "
                    f"{maximum_guests} guests."
                )
            })

        if room_count > room.total_rooms:
            raise serializers.ValidationError({
                "room_count": (
                    f"Only {room.total_rooms} rooms of this type exist."
                )
            })

        if check_in and check_out:
            reserved = get_max_simultaneous_room_occupancy(
                room,
                check_in,
                check_out,
                exclude_booking_id=instance.pk if instance else None,
            )

            available = max(room.total_rooms - reserved, 0)

            booking_status = (
                instance.status if instance else "pending"
            )

            if (
                booking_status in ["awaiting_payment", "confirmed"]
                and room_count > available
            ):
                raise serializers.ValidationError({
                    "room_count": (
                        f"Only {max(available, 0)} rooms are available "
                        "for these dates."
                    )
                })

        return attrs

    def create(self, validated_data):
        room = validated_data["room"]
        check_in = validated_data["check_in"]
        check_out = validated_data["check_out"]

        room_count = validated_data.get("room_count", 1)

        nights = (check_out - check_in).days
        nightly_price = Decimal(str(room.price_per_night))

        total_amount = (
            nightly_price * nights * room_count
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        advance_amount = (
            total_amount * Decimal("0.50")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        validated_data["total_amount"] = total_amount
        validated_data["advance_amount"] = advance_amount
        validated_data["balance_amount"] = (
            total_amount - advance_amount
        )

        return super().create(validated_data)


class NotificationSerializer(serializers.ModelSerializer):
    booking_id = serializers.IntegerField(
        source="booking.id",
        read_only=True
    )

    hotel_name = serializers.CharField(
        source="booking.hotel.name",
        read_only=True
    )

    waterpark_booking_reference = serializers.UUIDField(
        source="waterpark_booking.reference", read_only=True
    )
    hall_booking_id = serializers.IntegerField(
        source="hall_booking.id", read_only=True
    )
    hall_name = serializers.CharField(
        source="hall_booking.hall.title", read_only=True
    )

    class Meta:
        model = Notification
        fields = [
            "id",
            "booking_id",
            "hotel_name",
            "waterpark_booking_reference",
            "hall_booking_id",
            "hall_name",
            "notification_type",
            "title",
            "message",
            "is_read",
            "created_at",
        ]

        read_only_fields = fields
