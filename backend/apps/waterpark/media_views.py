import logging

from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import WaterparkImage, WaterparkSettings
from .owner_serializers import (
    OwnerWaterparkImageSerializer,
    OwnerWaterparkImageUploadSerializer,
)
from .permissions import IsWaterparkManager
from .services import (
    WaterparkImageError,
    delete_waterpark_image,
    upload_waterpark_image,
)

logger = logging.getLogger(__name__)


class WaterparkPublicSettingsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        settings_obj = WaterparkSettings.objects.filter(pk=1).first()

        if settings_obj is None:
            return Response({
                "booking_enabled": False,
                "age_restrictions": "",
                "visitor_instructions": "",
            })

        return Response({
            "booking_enabled": settings_obj.booking_enabled,
            "age_restrictions": settings_obj.age_restrictions,
            "visitor_instructions": settings_obj.visitor_instructions,
        })


class WaterparkPublicImageListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        images = WaterparkImage.objects.filter(
            is_active=True
        ).select_related("facility").order_by(
            "display_order",
            "-created_at",
        )

        serializer = OwnerWaterparkImageSerializer(
            images,
            many=True,
        )

        return Response(serializer.data)


class OwnerWaterparkImageListUploadView(APIView):
    permission_classes = [IsWaterparkManager]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        images = WaterparkImage.objects.select_related(
            "facility",
            "uploaded_by",
        ).all()

        serializer = OwnerWaterparkImageSerializer(
            images,
            many=True,
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = OwnerWaterparkImageUploadSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        uploaded_file = serializer.validated_data["image"]

        try:
            cloudinary_data = upload_waterpark_image(uploaded_file)
        except WaterparkImageError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                image = WaterparkImage.objects.create(
                    image_url=cloudinary_data["image_url"],
                    cloudinary_public_id=cloudinary_data[
                        "cloudinary_public_id"
                    ],
                    facility=serializer.validated_data.get("facility"),
                    alt_text=serializer.validated_data.get(
                        "alt_text", ""
                    ),
                    caption=serializer.validated_data.get(
                        "caption", ""
                    ),
                    display_order=serializer.validated_data.get(
                        "display_order", 0
                    ),
                    uploaded_by=request.user,
                )
        except Exception:
            # Avoid leaving an uploaded Cloudinary asset behind
            # when the database record cannot be created.
            try:
                delete_waterpark_image(
                    cloudinary_data["cloudinary_public_id"]
                )
            except WaterparkImageError:
                logger.exception(
                    "Cloudinary cleanup failed after database save failure."
                )
            raise

        return Response(
            {
                "message": "Waterpark image uploaded successfully.",
                "image": OwnerWaterparkImageSerializer(image).data,
            },
            status=status.HTTP_201_CREATED,
        )


class OwnerWaterparkImageDetailView(APIView):
    permission_classes = [IsWaterparkManager]

    def patch(self, request, image_id):
        image = get_object_or_404(
            WaterparkImage,
            pk=image_id,
        )

        serializer = OwnerWaterparkImageSerializer(
            image,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response({
            "message": "Waterpark image details updated successfully.",
            "image": serializer.data,
        })

    def delete(self, request, image_id):
        image = get_object_or_404(
            WaterparkImage,
            pk=image_id,
        )

        try:
            delete_waterpark_image(image.cloudinary_public_id)
        except WaterparkImageError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        image.delete()

        return Response(
            {"message": "Waterpark image deleted successfully."},
            status=status.HTTP_200_OK,
        )
