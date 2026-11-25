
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
