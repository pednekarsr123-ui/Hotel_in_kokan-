
from django.utils import timezone
from rest_framework import serializers

from .models import (
    WaterparkFacility,
    WaterparkImage,
    WaterparkPackage,
    WaterparkSlot,
    WaterparkSettings,
)


class OwnerWaterparkPackageSerializer(serializers.ModelSerializer):
    class Meta:
        model = WaterparkPackage
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "price_per_person",
            "display_order",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "name",
            "slug",
            "description",
            "display_order",
            "created_at",
            "updated_at",
        ]

    def validate_price_per_person(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError(
                "Package price cannot be negative."
            )
        return value


class OwnerWaterparkSlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = WaterparkSlot
        fields = [
            "id",
            "date",
            "start_time",
            "end_time",
            "max_people",
            "max_groups",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        date = attrs.get(
            "date",
            getattr(self.instance, "date", None),
        )
        start_time = attrs.get(
            "start_time",
            getattr(self.instance, "start_time", None),
        )
        end_time = attrs.get(
            "end_time",
            getattr(self.instance, "end_time", None),
        )
        max_people = attrs.get(
            "max_people",
            getattr(self.instance, "max_people", None),
        )
        max_groups = attrs.get(
            "max_groups",
            getattr(self.instance, "max_groups", None),
        )

        if date and date < timezone.localdate():
            raise serializers.ValidationError({
                "date": "A slot cannot be created or moved to a past date."
            })

        if start_time and end_time and end_time <= start_time:
            raise serializers.ValidationError({
                "end_time": "End time must be later than start time."
            })

        if max_people is not None and max_people < 1:
            raise serializers.ValidationError({
                "max_people": "Capacity must be at least one person."
            })

        if max_groups is not None and max_groups < 1:
            raise serializers.ValidationError({
                "max_groups": "Group capacity must be at least one."
            })

        return attrs


class OwnerWaterparkSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = WaterparkSettings
        fields = [
            "booking_enabled",
            "age_restrictions",
            "visitor_instructions",
            "pending_request_expiry_hours",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate_pending_request_expiry_hours(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError(
                "Expiry must be at least one hour, or leave it empty."
            )
        return value


class OwnerWaterparkImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = WaterparkImage
        fields = [
            "id",
            "image_url",
            "cloudinary_public_id",
            "facility",
            "alt_text",
            "caption",
            "display_order",
            "is_active",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "image_url",
            "cloudinary_public_id",
            "created_at",
        ]


class OwnerWaterparkImageUploadSerializer(serializers.Serializer):
    image = serializers.ImageField()
    facility = serializers.PrimaryKeyRelatedField(
        queryset=WaterparkFacility.objects.all(),
        required=False,
        allow_null=True,
    )
    alt_text = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    caption = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    display_order = serializers.IntegerField(
        min_value=0,
        required=False,
        default=0,
    )

