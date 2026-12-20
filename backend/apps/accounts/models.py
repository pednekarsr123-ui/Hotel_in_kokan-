
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    # Email addresses can be shared by multiple accounts.
    email = models.EmailField()

    phone_number = models.CharField(max_length=20, blank=True)
    profile_image = models.URLField(blank=True)

    def __str__(self):
        return self.email or self.username


class EmailOTP(models.Model):

    class Purpose(models.TextChoices):
        REGISTRATION = "registration", "Registration"
        LOGIN = "login", "Login"
        PASSWORD_RESET = "password_reset", "Password Reset"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_otps",
    )

    purpose = models.CharField(
        max_length=20,
        choices=Purpose.choices,
    )

    # Store a secure hash, never the plain six-digit OTP.
    code_hash = models.CharField(max_length=128)

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    attempts = models.PositiveSmallIntegerField(default=0)

    consumed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "purpose", "created_at"],
                name="acct_otp_user_purpose_idx",
            ),
        ]

    def __str__(self):
        return f"OTP for {self.user.username} ({self.purpose})"
