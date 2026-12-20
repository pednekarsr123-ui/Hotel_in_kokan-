from django.urls import path

from .views import (
    WaterparkFacilityListView,
    WaterparkPackageListView,
    WaterparkSlotListView,
    WaterparkBookingCreateView,
    MyWaterparkBookingsView,
    OwnerWaterparkBookingsView,
    OwnerWaterparkBookingDecisionView,
)

from .owner_views import (
    OwnerWaterparkPackageListView,
    OwnerWaterparkPackageDetailView,
    OwnerWaterparkSlotListView,
    OwnerWaterparkSlotDetailView,
    OwnerWaterparkSettingsView,
)

from .media_views import (
    WaterparkPublicSettingsView,
    WaterparkPublicImageListView,
    OwnerWaterparkImageListUploadView,
    OwnerWaterparkImageDetailView,
)


urlpatterns = [
    # Public waterpark information
    path(
        "facilities/",
        WaterparkFacilityListView.as_view(),
        name="waterpark-facilities",
    ),
    path(
        "packages/",
        WaterparkPackageListView.as_view(),
        name="waterpark-packages",
    ),
    path(
        "slots/",
        WaterparkSlotListView.as_view(),
        name="waterpark-slots",
    ),
    path(
        "settings/",
        WaterparkPublicSettingsView.as_view(),
        name="waterpark-public-settings",
    ),
    path(
        "images/",
        WaterparkPublicImageListView.as_view(),
        name="waterpark-public-images",
    ),

    # Customer booking
    path(
        "bookings/",
        WaterparkBookingCreateView.as_view(),
        name="waterpark-booking-create",
    ),
    path(
        "my-bookings/",
        MyWaterparkBookingsView.as_view(),
        name="waterpark-my-bookings",
    ),

    # Owner booking management
    path(
        "owner/bookings/",
        OwnerWaterparkBookingsView.as_view(),
        name="waterpark-owner-bookings",
    ),
    path(
        "owner/bookings/<int:booking_id>/<str:decision>/",
        OwnerWaterparkBookingDecisionView.as_view(),
        name="waterpark-owner-booking-decision",
    ),

    # Owner package management
    path(
        "owner/packages/",
        OwnerWaterparkPackageListView.as_view(),
        name="waterpark-owner-packages",
    ),
    path(
        "owner/packages/<int:package_id>/",
        OwnerWaterparkPackageDetailView.as_view(),
        name="waterpark-owner-package-detail",
    ),

    # Owner slot management
    path(
        "owner/slots/",
        OwnerWaterparkSlotListView.as_view(),
        name="waterpark-owner-slots",
    ),
    path(
        "owner/slots/<int:slot_id>/",
        OwnerWaterparkSlotDetailView.as_view(),
        name="waterpark-owner-slot-detail",
    ),

    # Owner settings
    path(
        "owner/settings/",
        OwnerWaterparkSettingsView.as_view(),
        name="waterpark-owner-settings",
    ),

    # Owner image management
    path(
        "owner/images/",
        OwnerWaterparkImageListUploadView.as_view(),
        name="waterpark-owner-images",
    ),
    path(
        "owner/images/<int:image_id>/",
        OwnerWaterparkImageDetailView.as_view(),
        name="waterpark-owner-image-detail",
    ),
]
