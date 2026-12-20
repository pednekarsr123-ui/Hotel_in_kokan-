from rest_framework import viewsets
from rest_framework.permissions import AllowAny, IsAdminUser

from .models import PartnerEnquiry
from .serializers import PartnerEnquirySerializer
from .throttles import PartnerEnquiryRateThrottle


class PartnerEnquiryViewSet(viewsets.ModelViewSet):
    queryset = PartnerEnquiry.objects.all().order_by("-created_at")
    serializer_class = PartnerEnquirySerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [AllowAny()]
        return [IsAdminUser()]

    def get_throttles(self):
        if self.request.method == "POST":
            return [PartnerEnquiryRateThrottle()]
        return super().get_throttles()
