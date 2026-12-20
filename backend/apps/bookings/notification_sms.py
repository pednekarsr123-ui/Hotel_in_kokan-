import logging
import re

import requests
from django.conf import settings

logger = logging.getLogger(__name__)
MSG91_FLOW_URL = "https://control.msg91.com/api/v5/flow/"


def _normalise_indian_mobile(raw_number):
    """Return an Indian mobile as 91XXXXXXXXXX, or an empty string."""
    digits = re.sub(r"\D", "", str(raw_number or ""))
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        return ""
    return "91" + digits


def send_notification_sms(notification_id):
    """Send a generic transactional alert using the configured MSG91 Flow."""
    if not getattr(settings, "SEND_TRANSACTIONAL_NOTIFICATION_SMS", False):
        return False

    auth_key = getattr(settings, "MSG91_AUTH_KEY", "")
    flow_id = getattr(settings, "MSG91_FLOW_ID", "")
    sender_id = getattr(settings, "MSG91_SENDER_ID", "")
    if not all((auth_key, flow_id, sender_id)):
        logger.warning("SMS is enabled but MSG91 configuration is incomplete.")
        return False

    from .models import Notification
    try:
        notification = Notification.objects.select_related("recipient").get(pk=notification_id)
    except Notification.DoesNotExist:
        return False

    mobile = _normalise_indian_mobile(notification.recipient.phone_number)
    if not mobile:
        logger.info("SMS skipped for notification_id=%s: no valid Indian mobile.", notification.pk)
        return False

    payload = {"flow_id": flow_id, "sender": sender_id, "mobiles": mobile}
    try:
        response = requests.post(
            MSG91_FLOW_URL,
            json=payload,
            headers={"authkey": auth_key, "Content-Type": "application/json"},
            timeout=getattr(settings, "MSG91_TIMEOUT", 10),
        )
        response.raise_for_status()
        try:
            result = response.json()
        except ValueError:
            result = {}
        if str(result.get("type", "")).lower() in {"error", "failure", "failed"}:
            logger.warning("MSG91 rejected notification_id=%s.", notification.pk)
            return False
    except requests.RequestException as exc:
        logger.warning("SMS request failed for notification_id=%s (%s).", notification.pk, type(exc).__name__)
        return False
    except Exception as exc:
        logger.warning("SMS delivery failed for notification_id=%s (%s).", notification.pk, type(exc).__name__)
        return False
    return True
