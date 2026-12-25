from django.utils import timezone
from rest_framework import serializers
from .models import HallProfile, HallImage, DecorationPackage, ShootService, HallSlot, HallBooking


class HallImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = HallImage
        fields = ["id", "image_url", "alt_text", "caption", "display_order"]


class DecorationPackageSerializer(serializers.ModelSerializer):
    class Meta:
        model = DecorationPackage
        fields = ["id", "name", "description", "price", "image_url", "is_active", "display_order"]


class ShootServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShootService
        fields = ["id", "title", "description", "video_url", "price", "is_active"]


class HallSlotSerializer(serializers.ModelSerializer):
    is_booked = serializers.SerializerMethodField()

    class Meta:
        model = HallSlot
        fields = ["id", "date", "start_time", "end_time", "is_available", "notes", "is_booked"]
        read_only_fields = ["is_booked"]

    def get_is_booked(self, obj):
        return obj.bookings.filter(status__in=["pending", "approved", "confirmed", "payment_review"]).exists()

    def validate(self, attrs):
        start_time = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end_time = attrs.get("end_time", getattr(self.instance, "end_time", None))
        slot_date = attrs.get("date", getattr(self.instance, "date", None))
        if start_time and end_time and end_time <= start_time:
            raise serializers.ValidationError({"end_time": "End time must be later than start time."})
        if slot_date and slot_date < timezone.localdate():
            raise serializers.ValidationError({"date": "Availability slots must be today or in the future."})
        return attrs


class HallBookingSerializer(serializers.ModelSerializer):
    slot_details = HallSlotSerializer(source="slot", read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    advance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = HallBooking
        fields = [
            "id", "slot", "slot_details", "event_type", "expected_guests",
            "customer_notes", "status", "decision_note", "approved_amount",
            "advance_amount", "balance_amount", "payment_expires_at",
            "created_at", "customer_email",
        ]
        read_only_fields = [
            "status", "decision_note", "approved_amount", "advance_amount",
            "balance_amount", "payment_expires_at", "created_at", "customer_email",
        ]


class HallProfileSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    images = HallImageSerializer(many=True, read_only=True)
    decoration_packages = DecorationPackageSerializer(many=True, read_only=True)
    shoot_services = ShootServiceSerializer(many=True, read_only=True)

    class Meta:
        model = HallProfile
        fields = ["id", "hotel_name", "title", "description", "address", "guest_capacity", "rental_price", "amenities", "wedding_shoot_video_url", "is_published", "images", "decoration_packages", "shoot_services"]
