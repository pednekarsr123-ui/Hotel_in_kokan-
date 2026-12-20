from django.core.exceptions import ImproperlyConfigured
from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


class PartnerEnquiryRateThrottle(SimpleRateThrottle):
    """Limit public partner enquiries by client IP, including logged-in users.

    Read rates dynamically from DRF's settings proxy so override_settings()
    and runtime configuration changes are respected in tests and deployments.
    """

    scope = "partner_enquiry"

    def get_rate(self):
        try:
            return api_settings.DEFAULT_THROTTLE_RATES[self.scope]
        except KeyError as exc:
            raise ImproperlyConfigured(
                f"No default throttle rate set for scope '{self.scope}'."
            ) from exc

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        return self.cache_format % {
            "scope": self.scope,
            "ident": ident,
        }
