
from rest_framework import serializers

from .models import Hotel, Room


class RoomSerializer(serializers.ModelSerializer):
    hotel = serializers.PrimaryKeyRelatedField(
        queryset=Hotel.objects.all()
    )

    class Meta:
        model = Room
        fields = [
            "id",
            "hotel",
            "name",
            "description",
            "price_per_night",
            "max_guests",
            "total_rooms",
            "image_url",
            "amenities",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class HotelSerializer(serializers.ModelSerializer):
    rooms = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()
    average_rating = serializers.SerializerMethodField()

    class Meta:
        model = Hotel
        fields = [
            "id",
            "owner",
            "name",
            "slug",
            "location",
            "description",
            "address",
            "phone_number",
            "price_per_night",
            "image_url",
            "amenities",
            "is_featured",
            "is_active",
            "created_at",
            "rooms",
            "review_count",
            "average_rating",
        ]
        read_only_fields = [
            "id",
            "owner",
            "slug",
            "is_featured",
            "is_active",
            "created_at",
        ]

    def get_rooms(self, obj):
        rooms = obj.rooms.filter(is_active=True)
        return RoomSerializer(
            rooms,
            many=True,
            context=self.context
        ).data

    def get_review_count(self, obj):
        if "published_review_count" in obj.__dict__:
            return obj.published_review_count or 0

        return obj.reviews.filter(is_published=True).count()

    def get_average_rating(self, obj):
        if "published_average_rating" in obj.__dict__:
            value = obj.published_average_rating
            return None if value is None else round(float(value), 2)

        from django.db.models import Avg

        value = obj.reviews.filter(is_published=True).aggregate(
            average=Avg("rating")
        )["average"]
        return None if value is None else round(float(value), 2)
