import re

from rest_framework import serializers

from .models import PartnerEnquiry


PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\s().-]{6,23}$")


class PartnerEnquirySerializer(serializers.ModelSerializer):
    name = serializers.CharField(min_length=2, max_length=160, trim_whitespace=True)
    business_name = serializers.CharField(min_length=2, max_length=180, trim_whitespace=True)
    phone = serializers.CharField(min_length=7, max_length=25, trim_whitespace=True)
    message = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    class Meta:
        model = PartnerEnquiry
        fields = [
            "id", "name", "business_name", "email", "phone",
            "message", "created_at", "reviewed",
        ]
        read_only_fields = ["id", "created_at", "reviewed"]

    def validate_phone(self, value):
        if not PHONE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                "Enter a valid phone number using digits and optional +, spaces, or separators."
            )
        return value

    def validate_email(self, value):
        return value.strip().lower()
