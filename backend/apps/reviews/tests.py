from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room
from apps.bookings.models import Booking

from .models import StayReview


class StayReviewAPITests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="review_customer",
            email="review_customer@example.com",
            password="Strong-Test-Password-123!",
        )

        self.other_customer = User.objects.create_user(
            username="review_other_customer",
            email="review_other_customer@example.com",
            password="Strong-Test-Password-123!",
        )

        self.owner = User.objects.create_user(
            username="review_owner",
            email="review_owner@example.com",
            password="Strong-Test-Password-123!",
        )

        self.staff = User.objects.create_superuser(
            username="review_staff",
            email="review_staff@example.com",
            password="Strong-Test-Password-123!",
        )

        self.hotel = Hotel.objects.create(
            name="Review Test Hotel",
            slug="review-test-hotel",
            location="Konkan",
            owner=self.owner,
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Review Test Room",
            price_per_night=2000.00,
            max_guests=2,
            total_rooms=3,
            is_active=True,
        )

        self.booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2024-01-10",
            check_out="2024-01-12",
            guests=2,
            room_count=1,
            total_amount=Decimal("4000.00"),
            advance_amount=Decimal("2000.00"),
            balance_amount=Decimal("2000.00"),
            status="confirmed",
        )

        self.client = APIClient()
        self.client.force_authenticate(self.customer)

    def test_customer_can_create_review_for_confirmed_booking(self):
        response = self.client.post(
            "/api/reviews/",
            {
                "booking": self.booking.id,
                "rating": 5,
                "title": "Wonderful stay",
                "comment": "The room was clean and the staff was friendly.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["rating"], 5)
        self.assertEqual(response.data["title"], "Wonderful stay")

        review = StayReview.objects.get()
        self.assertEqual(review.user, self.customer)
        self.assertEqual(review.hotel, self.hotel)
        self.assertEqual(review.room, self.room)

    def test_customer_cannot_review_pending_booking(self):
        pending_booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-02-10",
            check_out="2030-02-11",
            guests=1,
            room_count=1,
            total_amount=Decimal("2000.00"),
            advance_amount=Decimal("1000.00"),
            balance_amount=Decimal("1000.00"),
            status="pending",
        )

        response = self.client.post(
            "/api/reviews/",
            {
                "booking": pending_booking.id,
                "rating": 5,
                "title": "Great",
                "comment": "Nice place.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(StayReview.objects.count(), 0)

    def test_customer_cannot_review_another_users_booking(self):
        other_booking = Booking.objects.create(
            user=self.other_customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-03-10",
            check_out="2030-03-12",
            guests=1,
            room_count=1,
            total_amount=Decimal("2000.00"),
            advance_amount=Decimal("1000.00"),
            balance_amount=Decimal("1000.00"),
            status="confirmed",
        )

        response = self.client.post(
            "/api/reviews/",
            {
                "booking": other_booking.id,
                "rating": 5,
                "title": "Great",
                "comment": "Nice place.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(StayReview.objects.count(), 0)

    def test_duplicate_review_is_rejected(self):
        StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=4,
            title="First review",
            comment="My first comment.",
        )

        response = self.client.post(
            "/api/reviews/",
            {
                "booking": self.booking.id,
                "rating": 5,
                "title": "Second review",
                "comment": "My second comment.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(StayReview.objects.count(), 1)

    def test_customer_can_edit_own_review(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=3,
            title="Okay stay",
            comment="It was fine.",
        )

        response = self.client.patch(
            f"/api/reviews/{review.id}/",
            {
                "rating": 4,
                "title": "Better than expected",
                "comment": "Actually quite good.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        review.refresh_from_db()
        self.assertEqual(review.rating, 4)
        self.assertEqual(review.title, "Better than expected")

    def test_customer_cannot_edit_another_users_review(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=3,
            title="Okay stay",
            comment="It was fine.",
        )

        self.client.force_authenticate(self.other_customer)

        response = self.client.patch(
            f"/api/reviews/{review.id}/",
            {
                "rating": 5,
                "title": "Hacked review",
                "comment": "Trying to edit someone else's review.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        review.refresh_from_db()
        self.assertEqual(review.rating, 3)

    def test_hotel_owner_can_reply_to_review(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=4,
            title="Good stay",
            comment="Enjoyed the property.",
        )

        self.client.force_authenticate(self.owner)

        response = self.client.post(
            f"/api/reviews/{review.id}/reply/",
            {
                "owner_reply": "Thank you for staying with us!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        review.refresh_from_db()
        self.assertEqual(review.owner_reply, "Thank you for staying with us!")
        self.assertIsNotNone(review.owner_replied_at)

    def test_customer_cannot_reply_to_review(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=4,
            title="Good stay",
            comment="Enjoyed the property.",
        )

        response = self.client.post(
            f"/api/reviews/{review.id}/reply/",
            {
                "owner_reply": "Fake reply",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_staff_can_toggle_published_status(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=3,
            title="Mixed feelings",
            comment="It was okay.",
            is_published=True,
        )

        self.client.force_authenticate(self.staff)

        response = self.client.patch(
            f"/api/reviews/{review.id}/",
            {
                "is_published": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        review.refresh_from_db()
        self.assertFalse(review.is_published)

    def test_customer_cannot_change_published_status(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=3,
            title="Mixed feelings",
            comment="It was okay.",
            is_published=True,
        )

        response = self.client.patch(
            f"/api/reviews/{review.id}/",
            {
                "is_published": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_review_summary_endpoint(self):
        StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=5,
            title="Excellent",
            comment="Loved the property!",
        )

        response = self.client.get(
            "/api/reviews/summary/",
            {"hotel": self.hotel.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["average_rating"], 5.0)
        self.assertEqual(response.data["distribution"]["5"], 1)

    def test_review_eligibility_endpoint(self):
        response = self.client.get("/api/reviews/eligible/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["booking_id"], self.booking.id)

    def test_confirmed_booking_not_yet_checked_out_cannot_be_reviewed(self):
        future_booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=timezone.localdate() + timedelta(days=1),
            check_out=timezone.localdate() + timedelta(days=2),
            guests=1,
            room_count=1,
            total_amount=Decimal("2000.00"),
            advance_amount=Decimal("1000.00"),
            balance_amount=Decimal("1000.00"),
            status="confirmed",
        )

        response = self.client.post(
            "/api/reviews/",
            {
                "booking": future_booking.id,
                "rating": 5,
                "title": "Too early",
                "comment": "Cannot review before checkout.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(StayReview.objects.count(), 0)

    def test_unauthenticated_user_cannot_create_review(self):
        unauth_client = APIClient()

        response = unauth_client.post(
            "/api/reviews/",
            {
                "booking": self.booking.id,
                "rating": 5,
                "title": "Unauth review",
                "comment": "Should not be allowed.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(StayReview.objects.count(), 0)

    def test_customer_cannot_delete_another_customers_review(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=4,
            title="First review",
            comment="My first comment.",
        )

        self.client.force_authenticate(self.other_customer)

        response = self.client.delete(f"/api/reviews/{review.id}/")

        self.assertEqual(response.status_code, 403)
        self.assertTrue(StayReview.objects.filter(pk=review.id).exists())

    def test_unrelated_user_cannot_submit_review_reply(self):
        review = StayReview.objects.create(
            booking=self.booking,
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            rating=4,
            title="Good stay",
            comment="Enjoyed the property.",
        )

        self.client.force_authenticate(self.other_customer)

        response = self.client.post(
            f"/api/reviews/{review.id}/reply/",
            {
                "owner_reply": "Unauthorized reply",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        review.refresh_from_db()
        self.assertEqual(review.owner_reply, "")