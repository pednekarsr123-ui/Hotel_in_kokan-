# Hotel in Konkan

Premium coastal hotel and tourism booking platform for the Konkan region.

## Application stack

- Frontend: React 19 + Vite
- Backend: Django 5.2 + Django REST Framework
- Database: PostgreSQL
- Authentication: Django sessions with CSRF protection
- Payments: Razorpay Checkout (Test Mode only in the current code)
- Receipts: server-generated PDF
- Separate Rajgad Mangal Karyalay wedding/function-hall listing, gallery, owner management, availability and booking requests

## Local development on Windows

### Backend

```powershell
cls
cd D:\Hotel_in_Konkan\backend
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py check
python manage.py runserver
```

Create the PostgreSQL database and configure `backend/.env` privately before running the server. Never commit or share `.env`.

### Frontend

```powershell
cls
cd D:\Hotel_in_Konkan\frontend
npm ci
npm run dev
```

Local URLs:

- Frontend: http://localhost:5173
- Backend: http://127.0.0.1:8000
- Django admin: http://127.0.0.1:8000/admin/
- Liveness: http://127.0.0.1:8000/health/
- Readiness (checks database): http://127.0.0.1:8000/ready/

## Database safety

- Do not reset the production or local application database to run tests.
- The full verification script uses the dedicated Django test database `test_hotelinkonkan_test_db` by setting `DB_NAME=hotelinkonkan_test_db` and disabling `DATABASE_URL` for that process.
- Never run `flush`, delete the PostgreSQL database, or restore an old dump over a current database unless the owner has explicitly approved a recovery plan.
- Take a verified PostgreSQL backup before applying migrations to a deployment.

## Payments and refunds

- The current payment utilities intentionally reject Live Mode and require a `rzp_test_` key.
- Use sandbox credentials only during development.
- Refund requests are reviewed by authorized staff; approval is not itself a refund. The provider refund operation and its final webhook state are separate steps.
- Do not initiate a provider refund against an actual customer's payment during development.
- Live payment activation requires the authorized merchant account holder to complete provider onboarding, settlement-account verification, webhook setup and a separate production readiness review.

## Rajgad wedding / function hall

The `apps.weddinghall` Django app and `WeddingHall.jsx` customer/owner page provide a separate Rajgad Resort Mangal Karyalay feature. Only the Rajgad Resort owner (hotel slug `rajgad-resort`) and site staff/superusers can manage it. The Konkan Kinara waterpark owner is not granted hall management access.

The owner must enter confirmed venue capacity, prices, amenities, photographs, decoration options, video links and available dates. These values are deliberately blank/unpublished until supplied. Customer requests are pending owner review; no hall payment button or refund policy is enabled because the hall payment/deposit, cancellation and refund rules have not been confirmed.

Hall gallery uploads use the existing Cloudinary environment configuration and accept validated JPEG, PNG and WebP images up to 10 MB, with Cloudinary resizing/format optimization. Configure the existing Cloudinary variables privately in `backend/.env` before using photo uploads.

## Booking hold expiry

The management command is:

```powershell
cls
cd D:\Hotel_in_Konkan\backend
python manage.py expire_booking_holds
```

Configure it as a scheduled task/cron job in the hosting platform (for example, every 5–10 minutes). The booking availability and owner-booking endpoints also call expiry logic, but that is not a substitute for a scheduled job.

## Tests and build

Run the comprehensive local verification script included at the project root:

`HotelInKonkan_Full_Project_Test.ps1`

It runs Django system/migration checks, the complete backend test suite using the isolated PostgreSQL test database, and the frontend production build. It does not run migrations against the application database or deploy anything.

## Backups and deployment

See `ops/PRODUCTION_OPERATIONS.md` for backup, scheduled hold expiry, deployment and monitoring guidance. Never commit credentials, customer data, payment identifiers, database dumps or backups.

## Current status

This repository has significant customer, owner, booking, review, payment, receipt and refund-request functionality. It is not certified production-ready merely because local tests pass. Complete provider onboarding, real webhook delivery tests, browser/device testing, accessibility review, restore drills, monitoring and an independent security review before accepting live payments.


## Dashboard Clear Record behavior

The dashboard Clear action hides an eligible notification, booking, payment-history item or refund from only the currently signed-in user's dashboard. It does not delete the underlying database record, alter a booking/payment/refund status, or affect another user's view.

- Notifications can be hidden by their recipient.
- Customers can hide rejected, cancelled or expired bookings, and confirmed bookings after checkout.
- Hotel owners can hide rejected, cancelled or expired reservations. Active reservations remain visible.
- Payment-history entries can be hidden independently by the customer or relevant hotel owner. The owner reservation card's payment status remains unchanged.
- Only rejected, succeeded or failed refunds can be hidden. Pending, approved and processing refunds remain visible.
- Reviews are not included in Clear Record.

The visibility table is user-scoped and uses record type plus record ID. Financial, booking, notification and review source records are preserved.
