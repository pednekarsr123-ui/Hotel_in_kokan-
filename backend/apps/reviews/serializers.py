import re

from rest_framework import serializers

from apps.bookings.models import Booking

from .models import StayReview


def clean_plain_text(value, minimum, maximum, label):
    text = (value or "").replace("\x00", "")
    text = re.sub(r"<[^>]*>", "", text).strip()

    if len(text) < minimum or len(text) > maximum:
        raise serializers.ValidationError(
            f"{label} must be between {minimum} and {maximum} characters."
        )

    return text


def public_guest_name(user):
    first = (user.first_name or "").strip()
    last = (user.last_name or "").strip()

    if first:
        if last:
            return f"{first} {last[:1]}."
        return first

    username = (user.username or "").strip()

    if not username or "@" in username or len(username) <= 2:
        return "Guest"

    return f"{username[0]}***{username[-1]}"


def review_eligibility_error(booking, user):
    from django.utils import timezone

    if booking.user_id != user.id:
        return "You can review only your own stays."

    if booking.status != "confirmed":
        return "Only confirmed stays can be reviewed."

    if booking.check_out > timezone.localdate():
        return "You can write a review after checkout."

    if StayReview.objects.filter(booking=booking).exists():
        return "This stay already has a review."

    return None


class StayReviewSerializer(serializers.ModelSerializer):
    booking = serializers.PrimaryKeyRelatedField(
        queryset=Booking.objects.select_related("hotel", "room")
    )
    hotel_name = serializers.CharField(source="hotel.name", read_only=True)
    room_name = serializers.SerializerMethodField()
    guest_name = serializers.SerializerMethodField()

    class Meta:
        model = StayReview
        fields = [
            "id",
            "booking",
            "hotel",
            "hotel_name",
            "room_name",
            "guest_name",
            "rating",
            "title",
            "comment",
            "owner_reply",
            "owner_replied_at",
            "is_published",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "hotel",
            "hotel_name",
            "room_name",
            "guest_name",
            "owner_reply",
            "owner_replied_at",
            "created_at",
            "updated_at",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if getattr(self, "instance", None) is not None and not isinstance(self.instance, list):
            self.fields["booking"].read_only = True
            self.fields["booking"].required = False

    def get_room_name(self, obj):
        if obj.room_id and obj.room:
            return obj.room.name
        return ""

    def get_guest_name(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        privileged = bool(
            user
            and user.is_authenticated
            and (
                user.is_staff
                or user.id == obj.user_id
                or obj.hotel.owner_id == user.id
            )
        )

        if privileged:
            full_name = f"{obj.user.first_name} {obj.user.last_name}".strip()
            return full_name or obj.user.username

        return public_guest_name(obj.user)

    def validate_rating(self, value):
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value

    def validate_title(self, value):
        return clean_plain_text(value, 3, 120, "Title")

    def validate_comment(self, value):
        return clean_plain_text(value, 10, 1500, "Comment")

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if "is_published" in attrs and not getattr(user, "is_staff", False):
            raise serializers.ValidationError(
                "Only staff can change publication status."
            )

        if self.instance is None:
            booking = attrs.get("booking")

            if booking is None:
                raise serializers.ValidationError("A completed booking is required.")

            reason = review_eligibility_error(booking, user)
            if reason:
                raise serializers.ValidationError(reason)

        return attrs

    def create(self, validated_data):
        booking = validated_data["booking"]
        return StayReview.objects.create(
            booking=booking,
            user=self.context["request"].user,
            hotel=booking.hotel,
            room=booking.room,
            rating=validated_data["rating"],
            title=validated_data["title"],
            comment=validated_data["comment"],
        )

    def update(self, instance, validated_data):
        request = self.context["request"]
        user = request.user

        if not user.is_staff and instance.user_id != user.id:
            raise serializers.ValidationError("You can edit only your own review.")

        for field in ("rating", "title", "comment"):
            if field in validated_data:
                setattr(instance, field, validated_data[field])

        if user.is_staff and "is_published" in validated_data:
            instance.is_published = validated_data["is_published"]

        instance.save()
        return instance

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        privileged = bool(
            user
            and user.is_authenticated
            and (
                user.is_staff
                or user.id == instance.user_id
                or instance.hotel.owner_id == user.id
            )
        )

        if not privileged:
            data.pop("booking", None)
            data.pop("is_published", None)

        return data
