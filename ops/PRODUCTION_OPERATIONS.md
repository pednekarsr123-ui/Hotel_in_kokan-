# Production operations checklist

## Scheduled expiry of payment holds

Run this command from the deployed Django service every 5–10 minutes:

`python manage.py expire_booking_holds`

Use the hosting provider's cron/scheduled-job facility. It must use the same release, environment variables and database as the web service. Monitor its exit code and logs. Do not create overlapping jobs.

## PostgreSQL backups

1. Take a PostgreSQL custom-format backup (`pg_dump -Fc`) before every deployment that applies migrations.
2. Store backups outside the application container and outside the Git repository, with restricted access and encryption at rest.
3. Retain a documented rotation policy appropriate to the business.
4. Perform a restore drill into a separate, isolated database. A backup is not verified until a restore has been tested.
5. Never test a restore by overwriting the live database.

## Health and monitoring

- `/health/` is a liveness endpoint and intentionally does not query PostgreSQL.
- `/ready/` executes `SELECT 1` and returns HTTP 503 if the database is unavailable. Use this for readiness checks.
- Alert on repeated 5xx responses, failing scheduled hold-expiry jobs, database connection errors, webhook 4xx/5xx bursts, and refund requests stuck in `processing`.
- Never log API secrets, OTPs, card information, bank details or full customer data.

## Deployment sequence

1. Confirm a verified database backup exists.
2. Review the source diff and environment configuration.
3. Run the complete local verification script.
4. Apply migrations in the deployment release process after the backup.
5. Deploy backend and frontend using the hosting provider's normal process.
6. Check `/health/` and `/ready/`, customer login, owner login, browsing, booking availability, booking approval, test-mode checkout, receipt download, refund status and webhook delivery.
7. Review error logs and database counts. Do not assume a green build proves production correctness.

## Live payment gate

Live payments remain out of scope for this code batch. The authorized merchant account holder must separately complete provider verification, settlement-account verification, live API key setup, webhook endpoint configuration and a supervised end-to-end readiness review. Keep Test Mode enabled until that review is formally complete.


## Transactional notification email

- OTP emails use the configured Django email backend.
- Booking, payment, review and refund in-app notifications are also available as transactional emails when `SEND_TRANSACTIONAL_NOTIFICATION_EMAILS=True`.
- This switch defaults to `False`; enable it only after verifying the SMTP/provider account and sender identity.
- Email delivery is best-effort and runs after the notification database transaction commits. Mail-provider failure is logged without reversing booking/payment/refund state.
- For a Vercel frontend calling a Render backend across sites, configure `SESSION_COOKIE_SAMESITE=None` and `CSRF_COOKIE_SAMESITE=None`, with both secure-cookie settings enabled and HTTPS enforced. Keep the exact frontend origin in both CORS and CSRF trusted-origin configuration.
