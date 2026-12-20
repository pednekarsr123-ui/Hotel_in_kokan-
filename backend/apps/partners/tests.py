from rest_framework.test import APITestCase

from django.core.cache import cache
from django.test import override_settings

from .models import PartnerEnquiry


class PartnerEnquiryAPITests(APITestCase):
    endpoint = "/api/partners/"

    def valid_payload(self):
        return {
            "name": "Test Customer",
            "business_name": "Konkan Travel Group",
            "email": "CONTACT@EXAMPLE.COM",
            "phone": "+91 98765 43210",
            "message": "We would like to discuss a partnership.",
        }

    def test_public_customer_can_submit_partner_enquiry(self):
        response = self.client.post(
            self.endpoint,
            self.valid_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(PartnerEnquiry.objects.count(), 1)
        self.assertEqual(
            PartnerEnquiry.objects.get().email,
            "contact@example.com",
        )

    def test_invalid_phone_number_is_rejected(self):
        payload = self.valid_payload()
        payload["phone"] = "call-me-maybe"
        response = self.client.post(self.endpoint, payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PartnerEnquiry.objects.count(), 0)

    def test_partner_enquiry_message_is_limited_to_2000_characters(self):
        payload = self.valid_payload()
        payload["message"] = "x" * 2001
        response = self.client.post(self.endpoint, payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PartnerEnquiry.objects.count(), 0)

    def test_anonymous_user_cannot_list_partner_enquiries(self):
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 403)


    @override_settings(
        REST_FRAMEWORK={
            "DEFAULT_AUTHENTICATION_CLASSES": [
                "rest_framework.authentication.SessionAuthentication",
            ],
            "DEFAULT_PERMISSION_CLASSES": [
                "rest_framework.permissions.AllowAny",
            ],
            "DEFAULT_THROTTLE_CLASSES": [
                "rest_framework.throttling.AnonRateThrottle",
                "rest_framework.throttling.UserRateThrottle",
            ],
            "DEFAULT_THROTTLE_RATES": {
                "anon": "200/hour",
                "user": "2000/hour",
                "partner_enquiry": "2/hour",
            },
        }
    )
    def test_public_partner_enquiries_are_rate_limited_by_ip(self):
        cache.clear()

        first = self.client.post(
            self.endpoint, self.valid_payload(), format="json"
        )
        second_payload = self.valid_payload()
        second_payload["email"] = "second@example.com"
        second = self.client.post(
            self.endpoint, second_payload, format="json"
        )
        third_payload = self.valid_payload()
        third_payload["email"] = "third@example.com"
        third = self.client.post(
            self.endpoint, third_payload, format="json"
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(third.status_code, 429)
        self.assertEqual(PartnerEnquiry.objects.count(), 2)
        cache.clear()
