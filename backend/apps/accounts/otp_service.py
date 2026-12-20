
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .models import EmailOTP


OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60


class OTPError(Exception):
    """Base exception for OTP operations."""


class OTPCooldownError(OTPError):
    """Raised when an OTP was requested too recently."""


class OTPDeliveryError(OTPError):
    """Raised when the OTP email could not be delivered."""


def generate_otp():
    """Generate a cryptographically secure six-digit OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def get_otp_email_content(user, purpose, code):
    """Build the email subject and message for an OTP."""

    purpose_messages = {
        EmailOTP.Purpose.REGISTRATION: "complete your registration",
        EmailOTP.Purpose.LOGIN: "verify your login",
        EmailOTP.Purpose.PASSWORD_RESET: "reset your password",
    }

    action = purpose_messages.get(purpose)

    if not action:
        raise ValueError("Invalid OTP purpose.")

    subject = "Your Hotel in Konkan verification code"

    message = (
        f"Hello {user.username},\n\n"
        f"Use this verification code to {action}:\n\n"
        f"{code}\n\n"
        f"This code expires in {OTP_EXPIRY_MINUTES} minutes.\n"
        "You can use it only once. Do not share it with anyone.\n\n"
        "If you did not request this code, you can ignore this email.\n\n"
        "Hotel in Konkan"
    )

    return subject, message


@transaction.atomic
def issue_email_otp(user, purpose):
    """
    Create and email a new OTP.

    Only the hashed OTP is stored in the database.
    Older unused OTPs are invalidated after successful email delivery.
    """

    if purpose not in EmailOTP.Purpose.values:
        raise ValueError("Invalid OTP purpose.")

    # Serialize OTP issuance requests for this user.
    user = type(user).objects.select_for_update().get(pk=user.pk)

    now = timezone.now()

    latest_otp = (
        EmailOTP.objects
        .filter(user=user, purpose=purpose)
        .order_by("-created_at")
        .first()
    )

    if latest_otp:
        elapsed = (now - latest_otp.created_at).total_seconds()

        if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
            raise OTPCooldownError(
                "Please wait before requesting another verification code."
            )

    code = generate_otp()

    otp_record = EmailOTP.objects.create(
        user=user,
        purpose=purpose,
        code_hash=make_password(code),
        expires_at=now + timedelta(minutes=OTP_EXPIRY_MINUTES),
    )

    subject, message = get_otp_email_content(
        user,
        purpose,
        code,
    )

    try:
        sent_count = send_mail(
            subject=subject,
            message=message,
            from_email=None,
            recipient_list=[user.email],
            fail_silently=False,
        )

        if sent_count != 1:
            raise OTPDeliveryError("The verification email was not sent.")

    except Exception as exc:
        otp_record.delete()

        if isinstance(exc, OTPDeliveryError):
            raise

        raise OTPDeliveryError(
            "Unable to send the verification email. Please try again later."
        ) from exc

    EmailOTP.objects.filter(
        user=user,
        purpose=purpose,
        consumed_at__isnull=True,
    ).exclude(pk=otp_record.pk).update(
        consumed_at=now
    )

    return otp_record


@transaction.atomic
def verify_email_otp(user, purpose, code):
    """
    Verify an OTP.

    Returns True for a valid code and False for an invalid,
    expired, consumed, or exhausted code.
    """

    now = timezone.now()

    otp_record = (
        EmailOTP.objects
        .select_for_update()
        .filter(
            user=user,
            purpose=purpose,
            consumed_at__isnull=True,
            expires_at__gt=now,
        )
        .order_by("-created_at")
        .first()
    )

    if not otp_record:
        return False

    if otp_record.attempts >= OTP_MAX_ATTEMPTS:
        return False

    if not check_password(code, otp_record.code_hash):
        otp_record.attempts += 1

        if otp_record.attempts >= OTP_MAX_ATTEMPTS:
            otp_record.consumed_at = now

        otp_record.save(
            update_fields=["attempts", "consumed_at"]
        )

        return False

    otp_record.consumed_at = now
    otp_record.save(update_fields=["consumed_at"])

    return True
