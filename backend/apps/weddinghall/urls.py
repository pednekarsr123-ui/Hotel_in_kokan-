from django.urls import path
from .views import (PublicHallView, MyHallBookingsView, OwnerHallDashboardView,
                    OwnerHallCollectionView, OwnerHallItemView, OwnerHallImageView,
                    OwnerHallBookingDecisionView)

urlpatterns = [
    path("", PublicHallView.as_view(), name="wedding-hall-public"),
    path("my-bookings/", MyHallBookingsView.as_view(), name="wedding-hall-my-bookings"),
    path("owner/", OwnerHallDashboardView.as_view(), name="wedding-hall-owner"),
    path("owner/images/", OwnerHallImageView.as_view(), name="wedding-hall-owner-images"),
    path("owner/images/<int:image_id>/", OwnerHallImageView.as_view(), name="wedding-hall-owner-image"),
    path("owner/<str:resource>/", OwnerHallCollectionView.as_view(), name="wedding-hall-owner-collection"),
    path("owner/<str:resource>/<int:item_id>/", OwnerHallItemView.as_view(), name="wedding-hall-owner-item"),
    path("owner/bookings/<int:booking_id>/<str:decision>/", OwnerHallBookingDecisionView.as_view(), name="wedding-hall-owner-decision"),
]
