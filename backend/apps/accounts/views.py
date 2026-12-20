import logging
import re

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.middleware.csrf import get_token

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.hotels.models import Hotel

from .models import EmailOTP, User
from .otp_service import (
    OTPDeliveryError,
    OTPCooldownError,
    issue_email_otp,
    verify_email_otp,
)
from .serializers import RegisterSerializer
from .throttles import (
    LoginRateThrottle,
    PasswordResetRateThrottle,
    RegisterRateThrottle,
)


logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])
def csrf(request):
    return Response({"csrfToken": get_token(request)})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([RegisterRateThrottle])
def register(request):
    serializer = RegisterSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = serializer.save(is_active=False)

    try:
        issue_email_otp(
            user,
            EmailOTP.Purpose.REGISTRATION,
        )
    except OTPDeliveryError:
        user.delete()
        return Response(
            {
                "detail": (
                    "We could not send the verification email. "
                    "Please try registering again later."
                )
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {
            "detail": (
                "Your account registration is pending. "
                "A verification code has been sent to your email."
            ),
            "username": user.username,
            "email": user.email,
            "verification_required": True,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def verify_registration_otp(request):
    username = (request.data.get("username") or "").strip()
    code = (request.data.get("otp") or "").strip()

    if not username or not code.isdigit() or len(code) != 6:
        return Response(
            {"detail": "Enter your username and valid six-digit code."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.filter(
        username__iexact=username,
        is_active=False,
    ).first()

    if not user:
        return Response(
            {"detail": "The verification code is invalid or expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    verified = verify_email_otp(
        user,
        EmailOTP.Purpose.REGISTRATION,
        code,
    )

    if not verified:
        return Response(
            {"detail": "The verification code is invalid or expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user.is_active = True
    user.save(update_fields=["is_active"])

    return Response(
        {
            "detail": "Email verified. Your account is now active.",
            "username": user.username,
            "email": user.email,
            "verified": True,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([RegisterRateThrottle])
def resend_registration_otp(request):
    username = (request.data.get("username") or "").strip()

    if username:
        user = User.objects.filter(
            username__iexact=username,
            is_active=False,
        ).first()

        if user:
            try:
                issue_email_otp(
                    user,
                    EmailOTP.Purpose.REGISTRATION,
                )
            except OTPCooldownError:
                return Response(
                    {
                        "detail": (
                            "Please wait before requesting another "
                            "verification code."
                        )
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            except OTPDeliveryError:
                return Response(
                    {
                        "detail": (
                            "Unable to send the verification email. "
                            "Please try again later."
                        )
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

    return Response(
        {
            "detail": (
                "If an unverified account exists, a verification "
                "email will be sent."
            )
        },
        status=status.HTTP_200_OK,
    )


def _authenticate_login_user(request):
    username = (request.data.get("username") or "").strip()
    password = request.data.get("password") or ""

    return authenticate(
        request,
        username=username,
        password=password,
    )


def _login_response(user):
    return Response({
        "id": user.id,
        "username": user.username,
        "email": user.email,
    })


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def login_view(request):
    user = _authenticate_login_user(request)

    if user is None or user.is_staff or user.is_superuser:
        return Response(
            {"detail": "Invalid username or password."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    login(request, user)
    return _login_response(user)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def owner_login_view(request):
    user = _authenticate_login_user(request)

    if user is None:
        return Response(
            {"detail": "Invalid username or password."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    is_authorized_owner = Hotel.objects.filter(owner=user).exists()
    is_administrator = user.is_staff or user.is_superuser

    if not is_authorized_owner and not is_administrator:
        return Response(
            {
                "detail": (
                    "This account is not authorized for owner access."
                )
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    login(request, user)
    return _login_response(user)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    logout(request)
    return Response({"detail": "Logged out."})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    user = request.user

    owned_hotels = Hotel.objects.filter(
        owner=user,
    ).values("id", "name")

    hotels = list(owned_hotels)

    return Response({
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "phone_number": user.phone_number,
        "is_staff": user.is_staff,
        "is_admin": user.is_staff,
        "is_owner": bool(hotels),
        "owned_hotels": hotels,
    })


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetRateThrottle])
def request_password_reset_otp(request):
    username = (request.data.get("username") or "").strip().lower()
    email = (request.data.get("email") or "").strip().lower()

    if not username or not email:
        return Response(
            {"detail": "Enter both username and email."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    generic_response = {
        "detail": (
            "If an active account exists with these credentials, "
            "a password reset OTP has been sent to the email on file."
        )
    }

    user = User.objects.filter(
        username__iexact=username,
        email__iexact=email,
        is_active=True,
    ).first()

    if not user:
        return Response(
            generic_response,
            status=status.HTTP_200_OK,
        )

    try:
        issue_email_otp(
            user,
            EmailOTP.Purpose.PASSWORD_RESET,
        )
    except (OTPCooldownError, OTPDeliveryError):
        # Keep the response identical to avoid account enumeration.
        pass

    return Response(
        generic_response,
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetRateThrottle])
def reset_password(request):
    username = (request.data.get("username") or "").strip()
    email = (request.data.get("email") or "").strip().lower()
    otp = (request.data.get("otp") or "").strip()
    new_password = request.data.get("new_password") or ""
    confirm_password = request.data.get("confirm_password") or ""

    if not all([username, email, otp, new_password, confirm_password]):
        return Response(
            {"detail": "All fields are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if new_password != confirm_password:
        return Response(
            {"detail": "Passwords do not match."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not re.fullmatch(r"\d{6}", otp):
        return Response(
            {"detail": "Enter a valid six-digit OTP."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.filter(
        username__iexact=username,
        email__iexact=email,
        is_active=True,
    ).first()

    if not user:
        return Response(
            {"detail": "Invalid OTP or credentials."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        validate_password(new_password, user=user)
    except ValidationError as exc:
        return Response(
            {"new_password": list(exc.messages)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        # OTP consumption and password update commit together.
        with transaction.atomic():
            otp_verified = verify_email_otp(
                user,
                EmailOTP.Purpose.PASSWORD_RESET,
                otp,
            )

            if not otp_verified:
                return Response(
                    {"detail": "Invalid OTP or credentials."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user.set_password(new_password)
            user.save(update_fields=["password"])

    except Exception:
        logger.exception(
            "Unexpected password reset failure for user_id=%s",
            user.pk,
        )
        return Response(
            {
                "detail": (
                    "Unable to update password. Please try again."
                )
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    # Do not automatically log in after resetting the password.
    # Django's session authentication hash changes with the password.

    return Response(
        {
            "detail": (
                "Your password has been reset successfully. "
                "You can now log in with your new password."
            )
        },
        status=status.HTTP_200_OK,
    )
