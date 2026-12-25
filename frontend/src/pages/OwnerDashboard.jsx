
import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import WaterparkOwnerPanel from "./WaterparkOwnerPanel";
import WeddingHallOwnerPanel from "./WeddingHallOwnerPanel";
import { showToast } from "../components/ToastViewport";
import "./OwnerDashboard.css";
import NotificationCenter from "../components/NotificationCenter";

function formatDateTime(value) {
  if (!value) return "Not applicable";

  return new Date(value).toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatCurrency(value) {
  return Number(value || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export default function OwnerDashboard() {
  const [user, setUser] = useState(null);
  const [hotels, setHotels] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [ownerRefunds, setOwnerRefunds] = useState([]);
  const [ownerPayments, setOwnerPayments] = useState([]);
  const [refundActionId, setRefundActionId] = useState(null);
  const [packages, setPackages] = useState([]);
  const [packageFormHotelId, setPackageFormHotelId] = useState(null);
  const [editingPackageId, setEditingPackageId] = useState(null);
  const [packageSaving, setPackageSaving] = useState(false);
  const [packageActionId, setPackageActionId] = useState(null);
  const [packageForm, setPackageForm] = useState({
    name: "", slug: "", duration: "", price: "", description: "", image_url: "",
  });
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  function setMessage(message) {
    if (message) {
      showToast(message, "success", { title: "Action completed" });
    }
  }
  const [processingId, setProcessingId] = useState(null);
  const [loggingOut, setLoggingOut] = useState(false);
  const [filter, setFilter] = useState("all");
  const [managedReviews, setManagedReviews] = useState([]);
  const [reviewLoading, setReviewLoading] = useState(false);
  const [reviewError, setReviewError] = useState("");
  const [replyDrafts, setReplyDrafts] = useState({});
  const [replyingReviewId, setReplyingReviewId] = useState(null);
  const [clearingRecord, setClearingRecord] = useState("");

  const [roomFormHotelId, setRoomFormHotelId] = useState(null);
  const [editingRoomId, setEditingRoomId] = useState(null);
  const [roomSaving, setRoomSaving] = useState(false);
  const [roomActionId, setRoomActionId] = useState(null);
  const [roomForm, setRoomForm] = useState({
    name: "",
    description: "",
    price_per_night: "",
    max_guests: "2",
    total_rooms: "1",
    image_url: "",
    amenities: "",
  });


  async function handleClearRecord(recordType, recordId) {
    const confirmed = window.confirm(
      "Hide this record from your owner dashboard? The original database record and its status will remain unchanged."
    );
    if (!confirmed) return;

    const key = `${recordType}:${recordId}`;
    setClearingRecord(key);
    setError("");

    try {
      await api.hideDashboardRecord(recordType, recordId);

      if (recordType === "booking") {
        setBookings(current => current.filter(item => item.id !== recordId));
      } else if (recordType === "refund") {
        setOwnerRefunds(current => current.filter(item => item.id !== recordId));
      } else if (recordType === "payment") {
        setOwnerPayments(current => current.filter(item => item.id !== recordId));
      }

      setMessage("Record cleared from your owner dashboard. The original record remains stored.");
    } catch (err) {
      showToast(err.message || "Unable to clear this record.", "error", { title: "Unable to clear record", duration: 7000 });
    } finally {
      setClearingRecord("");
    }
  }

  async function loadDashboard() {
    const [dashboardResult, bookingResult, packageResult] = await Promise.allSettled([
      api.getOwnerDashboard(),
      api.getOwnerBookings(),
      api.getPackages(),
    ]);

    if (dashboardResult.status === "fulfilled") {
      setHotels(dashboardResult.value.hotels || []);
    }

    if (bookingResult.status === "fulfilled") {
      const data = bookingResult.value;
      setBookings(
        Array.isArray(data)
          ? data
          : Array.isArray(data?.results)
            ? data.results
            : []
      );
    } else {
      setBookings([]);
    }

    if (packageResult.status === "fulfilled") {
      const data = packageResult.value;
      setPackages(
        Array.isArray(data)
          ? data
          : Array.isArray(data?.results)
            ? data.results
            : []
      );
    } else {
      setPackages([]);
      console.warn("Owner packages could not be loaded:", packageResult.reason);
    }

    if (dashboardResult.status === "rejected") {
      throw dashboardResult.reason;
    }

    if (bookingResult.status === "rejected") {
      throw bookingResult.reason;
    }
    try {
      const paymentData = await api.getPaymentHistory();
      setOwnerPayments(Array.isArray(paymentData) ? paymentData : paymentData.results || []);
    } catch (paymentError) {
      setOwnerPayments([]);
      console.warn("Owner payment history could not be loaded:", paymentError);
    }

    try {
      const refundData = await api.getRefundRequests();
      setOwnerRefunds(Array.isArray(refundData) ? refundData : refundData.results || []);
    } catch (refundError) {
      setOwnerRefunds([]);
      console.warn("Owner refund requests could not be loaded:", refundError);
    }

    setReviewLoading(true);
    setReviewError("");

    try {
      const reviewData = await api.getReviews({ managed: 1, limit: 50 });
      setManagedReviews(
        Array.isArray(reviewData) ? reviewData : reviewData.results || []
      );
    } catch (error) {
      setManagedReviews([]);
      setReviewError(error.message || "Unable to load reviews.");
    } finally {
      setReviewLoading(false);
    }
  }

  useEffect(() => {
    async function initialize() {
      try {
        const currentUser = await api.getCurrentUser();

        if (!currentUser.is_owner && !currentUser.is_admin) {
          window.location.hash = "owner-login";
          return;
        }

        setUser(currentUser);
        await loadDashboard();
      } catch (err) {
        setError(
          err.message || "Unable to load owner dashboard."
        );
      } finally {
        setLoading(false);
      }
    }

    initialize();
  }, []);

  async function handleRefresh() {
    setRefreshing(true);
    setError("");

    try {
      await loadDashboard();
      setMessage("Dashboard updated successfully.");
    } catch (err) {
      showToast(err.message || "Unable to refresh dashboard.", "error", { title: "Refresh failed", duration: 7000 });
    } finally {
      setRefreshing(false);
    }
  }

  async function handleOwnerRefundAction(refund, action) {
    const confirmation = action === "approve"
      ? `Approve and submit refund request #${refund.id} to Razorpay Test Mode?`
      : action === "process"
        ? `Retry / refresh Razorpay refund #${refund.id}?`
        : `Reject refund request #${refund.id}?`;

    if (!window.confirm(confirmation)) return;

    setRefundActionId(refund.id);
    setError("");

    try {
      if (action === "approve") {
        await api.reviewOwnerRefund(refund.id, { action: "approve" });

        try {
          const result = await api.processOwnerRefund(refund.id);

          if (result.status === "succeeded") {
            setMessage(`Refund #${refund.id} successfully processed by Razorpay Test Mode.`);
          } else if (result.status === "processing") {
            setMessage(`Refund #${refund.id} submitted to Razorpay. Status: Processing.`);
          } else {
            setMessage(`Refund #${refund.id} provider status: ${result.status}.`);
          }
        } catch (processError) {
          await loadDashboard();
          throw new Error(
            `Refund #${refund.id} was approved, but Razorpay processing needs attention: ${processError.message}`
          );
        }
      } else if (action === "process") {
        const result = await api.processOwnerRefund(refund.id);

        if (result.status === "succeeded") {
          setMessage(`Refund #${refund.id} successfully processed by Razorpay Test Mode.`);
        } else {
          setMessage(`Refund #${refund.id} provider status: ${result.status}.`);
        }
      } else {
        await api.reviewOwnerRefund(refund.id, { action: "reject" });
        setMessage(`Refund request #${refund.id} rejected.`);
      }

      await loadDashboard();
    } catch (err) {
      showToast(err.message || "Unable to update refund request.", "error", { title: "Refund update failed", duration: 8000 });
    } finally {
      setRefundActionId(null);
    }
  }

  async function handleBookingAction(id, action) {
    setProcessingId(id);
    setError("");

    try {
      if (action === "reject") {
        if (!window.confirm(`Reject booking request #${id}?`)) {
          return;
        }

        await api.rejectBooking(id);
        setMessage(`Booking request #${id} rejected.`);
      } else if (action === "cancel") {
        if (!window.confirm(`Cancel booking #${id}?`)) {
          return;
        }

        await api.cancelBooking(id);
        setMessage(`Booking #${id} cancelled.`);
      } else {
        await api.approveBooking(id);

        setMessage(
          `Booking #${id} approved. The customer now has a temporary payment hold.`
        );
      }

      await loadDashboard();
    } catch (err) {
      showToast(err.message || "Unable to update booking.", "error", { title: "Booking update failed", duration: 7000 });
    } finally {
      setProcessingId(null);
    }
  }


  function resetRoomForm() {
    setRoomForm({
      name: "",
      description: "",
      price_per_night: "",
      max_guests: "2",
      total_rooms: "1",
      image_url: "",
      amenities: "",
    });
  }

  function openNewRoomForm(hotelId) {
    setRoomFormHotelId(hotelId);
    setEditingRoomId(null);
    resetRoomForm();
    setError("");
  }

  function openEditRoomForm(hotelId, room) {
    setRoomFormHotelId(hotelId);
    setEditingRoomId(room.id);
    setRoomForm({
      name: room.name || "",
      description: room.description || "",
      price_per_night: String(room.price_per_night ?? ""),
      max_guests: String(room.max_guests ?? 2),
      total_rooms: String(room.total_rooms ?? 1),
      image_url: room.image_url || "",
      amenities: Array.isArray(room.amenities)
        ? room.amenities.join(", ")
        : "",
    });
    setError("");
  }

  function closeRoomForm() {
    setRoomFormHotelId(null);
    setEditingRoomId(null);
    resetRoomForm();
  }

  async function handleRoomSubmit(event, hotelId) {
    event.preventDefault();

    const price = Number(roomForm.price_per_night);
    const maxGuests = Number(roomForm.max_guests);
    const totalRooms = Number(roomForm.total_rooms);

    if (!roomForm.name.trim()) {
      setError("Please enter a room name.");
      return;
    }

    if (!Number.isFinite(price) || price <= 0) {
      setError("Enter a valid room price greater than zero.");
      return;
    }

    if (!Number.isInteger(maxGuests) || maxGuests < 1) {
      setError("Maximum guests must be at least 1.");
      return;
    }

    if (!Number.isInteger(totalRooms) || totalRooms < 1) {
      setError("Total rooms must be at least 1.");
      return;
    }

    const payload = {
      hotel: hotelId,
      name: roomForm.name.trim(),
      description: roomForm.description.trim(),
      price_per_night: price,
      max_guests: maxGuests,
      total_rooms: totalRooms,
      image_url: roomForm.image_url.trim(),
      amenities: roomForm.amenities
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean),
    };

    setRoomSaving(true);
    setError("");

    try {
      if (editingRoomId !== null) {
        await api.updateRoom(editingRoomId, payload);
        setMessage("Room details updated successfully.");
      } else {
        await api.createRoom(payload);
        setMessage("New room added successfully.");
      }

      closeRoomForm();
      await loadDashboard();
    } catch (err) {
      showToast(err.message || "Unable to save room details.", "error", { title: "Room save failed", duration: 7000 });
    } finally {
      setRoomSaving(false);
    }
  }

  async function handleRoomStatus(room) {
    const nextActiveState = !room.is_active;
    const actionText = nextActiveState ? "reactivate" : "deactivate";

    if (!window.confirm(`Are you sure you want to ${actionText} "${room.name}"?`)) {
      return;
    }

    setRoomActionId(room.id);
    setError("");

    try {
      await api.updateRoom(room.id, { is_active: nextActiveState });

      setMessage(
        nextActiveState
          ? `${room.name} is active again.`
          : `${room.name} has been deactivated. Existing booking history is preserved.`
      );

      await loadDashboard();
    } catch (err) {
      showToast(err.message || `Unable to ${actionText} room.`, "error", { title: "Room status update failed", duration: 7000 });
    } finally {
      setRoomActionId(null);
    }
  }

  function resetPackageForm() {
    setPackageForm({ name: "", slug: "", duration: "", price: "", description: "", image_url: "" });
  }

  function makePackageSlug(value) {
    return value.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  }

  function openNewPackageForm(hotelId) {
    setPackageFormHotelId(hotelId);
    setEditingPackageId(null);
    resetPackageForm();
    setError("");
  }

  function openEditPackageForm(hotelId, item) {
    setPackageFormHotelId(hotelId);
    setEditingPackageId(item.id);
    setPackageForm({
      name: item.name || "", slug: item.slug || "", duration: item.duration || "",
      price: String(item.price ?? ""), description: item.description || "",
      image_url: item.image_url || "",
    });
    setError("");
  }

  function closePackageForm() {
    setPackageFormHotelId(null);
    setEditingPackageId(null);
    resetPackageForm();
  }

  async function handlePackageSubmit(event, hotelId) {
    event.preventDefault();
    const price = Number(packageForm.price);
    if (!packageForm.name.trim() || !packageForm.duration.trim()) {
      setError("Enter the package name and duration.");
      return;
    }
    if (!packageForm.slug.trim()) {
      setError("Enter a package URL slug.");
      return;
    }
    if (!Number.isFinite(price) || price <= 0) {
      setError("Enter a valid package price greater than zero.");
      return;
    }
    if (!packageForm.description.trim()) {
      setError("Enter a short package description.");
      return;
    }

    const payload = {
      hotel: hotelId, name: packageForm.name.trim(), slug: packageForm.slug.trim(),
      duration: packageForm.duration.trim(), price,
      description: packageForm.description.trim(), image_url: packageForm.image_url.trim(),
      is_active: true,
    };
    setPackageSaving(true);
    setError("");
    try {
      if (editingPackageId !== null) {
        delete payload.hotel;
        delete payload.is_active;
        await api.updatePackage(editingPackageId, payload);
        setMessage("Package details updated.");
      } else {
        await api.createPackage(payload);
        setMessage("New hotel package added.");
      }
      closePackageForm();
      await loadDashboard();
    } catch (err) {
      showToast(err.message || "Unable to save package.", "error", { title: "Package save failed", duration: 7000 });
    } finally {
      setPackageSaving(false);
    }
  }

  async function handlePackageStatus(item) {
    const nextActive = !item.is_active;
    const action = nextActive ? "reactivate" : "deactivate";
    if (!window.confirm(`Are you sure you want to ${action} "${item.name}"?`)) return;
    setPackageActionId(item.id);
    setError("");
    try {
      await api.updatePackage(item.id, { is_active: nextActive });
      setMessage(nextActive ? `${item.name} is active again.` : `${item.name} has been deactivated.`);
      await loadDashboard();
    } catch (err) {
      showToast(err.message || `Unable to ${action} package.`, "error", { title: "Package update failed", duration: 7000 });
    } finally {
      setPackageActionId(null);
    }
  }

  async function handleDeletePackage(item) {
    if (!window.confirm(`Permanently delete "${item.name}"? This cannot be undone.`)) return;
    setPackageActionId(item.id);
    setError("");
    try {
      await api.deletePackage(item.id);
      setMessage(`${item.name} was deleted.`);
      await loadDashboard();
    } catch (err) {
      showToast(err.message || "Unable to delete package.", "error", { title: "Package deletion failed", duration: 7000 });
    } finally {
      setPackageActionId(null);
    }
  }

  async function handleReviewReply(reviewId) {
    const replyText = (replyDrafts[reviewId] || "").trim();

    if (replyText.length < 2) {
      setReviewError("Please enter a reply with at least 2 characters.");
      return;
    }

    if (replyText.length > 1500) {
      setReviewError("Your reply cannot exceed 1500 characters.");
      return;
    }

    setReplyingReviewId(reviewId);
    setReviewError("");

    try {
      const updatedReview = await api.replyToReview(reviewId, {
        owner_reply: replyText,
      });

      setManagedReviews((current) =>
        current.map((review) =>
          review.id === reviewId ? updatedReview : review
        )
      );

      setReplyDrafts((current) => ({
        ...current,
        [reviewId]: "",
      }));

      showToast("Your response has been saved successfully.", "success", {
        title: "Review reply posted",
      });
    } catch (error) {
      setReviewError(error.message || "Unable to submit your reply.");
    } finally {
      setReplyingReviewId(null);
    }
  }

  async function handleLogout() {
    setLoggingOut(true);

    try {
      await api.logout();
      window.location.hash = "home";
    } catch (err) {
      showToast(err.message || "Unable to logout.", "error", { title: "Logout failed", duration: 7000 });
      setLoggingOut(false);
    }
  }

  const total = bookings.length;

  const countStatus = (value) =>
    bookings.filter(
      (booking) => booking.status === value
    ).length;

  const pending = countStatus("pending");
  const awaitingPayment = countStatus("awaiting_payment");
  const confirmed = countStatus("confirmed");
  const rejected = countStatus("rejected");
  const cancelled = countStatus("cancelled");
  const expired = countStatus("expired");

  const filteredBookings =
    filter === "all"
      ? bookings
      : bookings.filter(
          (booking) => booking.status === filter
        );

  if (loading) {
    return (
      <main className="owner-loading">
        <div className="owner-loader" />
        <p>Preparing your management dashboard...</p>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="owner-loading">
        <div className="owner-access-card">
          <h2>Owner Access Required</h2>
          <p>
            {error || "Please sign in with an authorized account."}
          </p>

          <a
            href="#owner-login"
            className="owner-primary-button"
          >
            Owner Login
          </a>
        </div>
      </main>
    );
  }

  const filters = [
    ["all", "All Bookings", total],
    ["pending", "Pending Review", pending],
    ["awaiting_payment", "Awaiting Payment", awaitingPayment],
    ["confirmed", "Confirmed", confirmed],
    ["rejected", "Rejected", rejected],
    ["cancelled", "Cancelled", cancelled],
    ["expired", "Expired", expired],
  ];

  return (
    <main className="owner-page">
      <div className="owner-container">
        <header className="owner-header">
          <a href="#home" className="owner-brand">
            HOTEL <span>IN KONKAN</span>
            <small>MANAGEMENT PORTAL</small>
          </a>

          <div className="owner-header-right">
            <div className="owner-profile">
              <div className="owner-avatar">
                {user.username?.charAt(0).toUpperCase()}
              </div>

              <div>
                <strong>{user.username}</strong>
                <span>
                  {user.is_admin ? "Administrator" : "Hotel Owner"}
                </span>
              </div>
            </div>

            <button
              className="owner-logout"
              onClick={handleLogout}
              disabled={loggingOut}
            >
              {loggingOut ? "Logging out..." : "Logout"}
            </button>
          </div>
        </header>

        <section className="owner-welcome">
          <div>
            <p className="owner-eyebrow">
              OVERVIEW / MANAGEMENT
            </p>

            <h1>
              Welcome back, <i>{user.username}.</i>
            </h1>

            <p className="owner-welcome-description">
              Manage your assigned hotel operations and reservations.
            </p>
          </div>

          <div className="owner-date">
            <span>MANAGEMENT PANEL</span>
            <strong>{hotels.length} Hotel(s)</strong>
            <small>Hotel operations and guest management</small>
          </div>
        </section>

        {error && (
          <div className="owner-alert owner-alert-error">
            {error}
          </div>
        )}



        <NotificationCenter />

        <section className="owner-stats">
          {[
            ["TOTAL BOOKINGS", total, "All reservations"],
            ["PENDING REVIEW", pending, "Waiting for your decision"],
            ["AWAITING PAYMENT", awaitingPayment, "Temporary room holds"],
            ["CONFIRMED", confirmed, "Payment confirmation stage"],
          ].map(([label, value, description]) => (
            <article className="owner-stat-card" key={label}>
              <div className="owner-stat-top">
                <span>{label}</span>
              </div>

              <strong>{value}</strong>
              <p>{description}</p>
            </article>
          ))}
        </section>

        <section className="owner-bookings-section">
          <div className="owner-section-heading">
            <div>
              <p className="owner-eyebrow">YOUR PROPERTIES</p>
              <h2>Hotel Management</h2>

              <p className="owner-section-description">
                Only hotels assigned to your account appear here.
              </p>
            </div>

            <button
              className="owner-refresh"
              onClick={handleRefresh}
              disabled={refreshing}
            >
              {refreshing ? "Refreshing..." : "Refresh"}
            </button>
          </div>

          <div className="owner-booking-list">
            {hotels.map((hotel) => (
              <article
                className="owner-booking-card"
                key={hotel.id}
              >
                <div className="owner-booking-top">
                  <div>
                    <span className="owner-booking-number">
                      HOTEL #{hotel.id}
                    </span>

                    <h3>{hotel.name}</h3>
                    <p>{hotel.location}</p>
                  </div>

                  <span
                    className={`owner-status ${
                      hotel.is_active ? "confirmed" : "cancelled"
                    }`}
                  >
                    {hotel.is_active ? "Active" : "Inactive"}
                  </span>
                </div>

                <div className="owner-card-divider" />

                <div className="owner-booking-details">
                  <div>
                    <span>ROOM TYPES</span>
                    <strong>{hotel.rooms?.length || 0}</strong>
                  </div>

                  <div>
                    <span>BOOKINGS</span>
                    <strong>
                      {hotel.statistics?.total_bookings || 0}
                    </strong>
                  </div>

                  <div>
                    <span>PENDING</span>
                    <strong>
                      {hotel.statistics?.pending || 0}
                    </strong>
                  </div>

                  <div>
                    <span>CONFIRMED</span>
                    <strong>
                      {hotel.statistics?.confirmed || 0}
                    </strong>
                  </div>
                </div>

                <section className="owner-room-manager">
                  <div className="owner-room-manager-heading">
                    <div>
                      <span className="owner-detail-label">ROOM INVENTORY</span>
                      <h4>Manage room types</h4>
                      <p>Add rooms, update prices and inventory, or temporarily deactivate a room.</p>
                    </div>
                    <button
                      type="button"
                      className="owner-room-add"
                      onClick={() => openNewRoomForm(hotel.id)}
                      disabled={roomSaving}
                    >
                      + Add Room
                    </button>
                  </div>

                  {hotel.rooms?.length ? (
                    <div className="owner-room-list">
                      {hotel.rooms.map((room) => (
                        <article className="owner-room-item" key={room.id}>
                          <div className="owner-room-item-info">
                            <div className="owner-room-item-title">
                              <strong>{room.name}</strong>
                              <span className={`owner-room-state ${room.is_active ? "active" : "inactive"}`}>
                                {room.is_active ? "Active" : "Inactive"}
                              </span>
                            </div>
                            <p>
                              INR {formatCurrency(room.price_per_night)} / night
                              {" | "}{room.total_rooms} room(s)
                              {" | "}Up to {room.max_guests} guest(s)
                            </p>
                            {room.amenities?.length > 0 && (
                              <small>{room.amenities.join(", ")}</small>
                            )}
                          </div>

                          <div className="owner-room-item-actions">
                            <button
                              type="button"
                              onClick={() => openEditRoomForm(hotel.id, room)}
                              disabled={roomSaving || roomActionId === room.id}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className={room.is_active ? "owner-room-deactivate" : "owner-room-reactivate"}
                              onClick={() => handleRoomStatus(room)}
                              disabled={roomSaving || roomActionId === room.id}
                            >
                              {roomActionId === room.id
                                ? "Saving..."
                                : room.is_active ? "Deactivate" : "Reactivate"}
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  ) : (
                    <p className="owner-room-empty">No rooms registered yet. Add your first room type.</p>
                  )}

                  {roomFormHotelId === hotel.id && (
                    <form
                      className="owner-room-form"
                      onSubmit={(event) => handleRoomSubmit(event, hotel.id)}
                    >
                      <div className="owner-room-form-heading">
                        <div>
                          <span className="owner-detail-label">
                            {editingRoomId !== null ? "EDIT ROOM" : "NEW ROOM"}
                          </span>
                          <h4>{editingRoomId !== null ? "Update room details" : "Add a room type"}</h4>
                        </div>
                        <button
                          type="button"
                          className="owner-room-close"
                          onClick={closeRoomForm}
                          disabled={roomSaving}
                        >
                          Close
                        </button>
                      </div>

                      <div className="owner-room-form-grid">
                        <label>
                          Room name *
                          <input
                            type="text"
                            value={roomForm.name}
                            onChange={(event) => setRoomForm({ ...roomForm, name: event.target.value })}
                            maxLength={120}
                            required
                          />
                        </label>

                        <label>
                          Price per night (?) *
                          <input
                            type="number"
                            value={roomForm.price_per_night}
                            onChange={(event) => setRoomForm({ ...roomForm, price_per_night: event.target.value })}
                            min="0.01"
                            step="0.01"
                            required
                          />
                        </label>

                        <label>
                          Maximum guests *
                          <input
                            type="number"
                            value={roomForm.max_guests}
                            onChange={(event) => setRoomForm({ ...roomForm, max_guests: event.target.value })}
                            min="1"
                            step="1"
                            required
                          />
                        </label>

                        <label>
                          Total rooms *
                          <input
                            type="number"
                            value={roomForm.total_rooms}
                            onChange={(event) => setRoomForm({ ...roomForm, total_rooms: event.target.value })}
                            min="1"
                            step="1"
                            required
                          />
                        </label>

                        <label className="owner-room-form-wide">
                          Image URL
                          <input
                            type="url"
                            value={roomForm.image_url}
                            onChange={(event) => setRoomForm({ ...roomForm, image_url: event.target.value })}
                          />
                        </label>

                        <label className="owner-room-form-wide">
                          Amenities (comma-separated)
                          <input
                            type="text"
                            value={roomForm.amenities}
                            onChange={(event) => setRoomForm({ ...roomForm, amenities: event.target.value })}
                            placeholder="Air Conditioning, TV, Hot Water"
                          />
                        </label>

                        <label className="owner-room-form-wide">
                          Description
                          <textarea
                            value={roomForm.description}
                            onChange={(event) => setRoomForm({ ...roomForm, description: event.target.value })}
                            rows="3"
                          />
                        </label>
                      </div>

                      <div className="owner-room-form-actions">
                        <button type="button" className="owner-room-close" onClick={closeRoomForm} disabled={roomSaving}>
                          Cancel
                        </button>
                        <button type="submit" className="owner-room-save" disabled={roomSaving}>
                          {roomSaving ? "Saving..." : editingRoomId !== null ? "Save Changes" : "Add Room"}
                        </button>
                      </div>
                    </form>
                  )}
                </section>
                <section className="owner-package-manager">
                  <div className="owner-room-manager-heading">
                    <div>
                      <span className="owner-detail-label">HOTEL PACKAGES</span>
                      <h4>Manage tour packages</h4>
                      <p>Create and manage packages for {hotel.name}. Existing website promotions remain separate.</p>
                    </div>
                    <button type="button" className="owner-room-add"
                      onClick={() => openNewPackageForm(hotel.id)} disabled={packageSaving}>
                      + Add Package
                    </button>
                  </div>

                  {packages.filter((item) => Number(item.hotel) === Number(hotel.id)).length ? (
                    <div className="owner-package-list">
                      {packages.filter((item) => Number(item.hotel) === Number(hotel.id)).map((item) => (
                        <article className="owner-package-item" key={item.id}>
                          <div className="owner-room-item-info">
                            <div className="owner-room-item-title">
                              <strong>{item.name}</strong>
                              <span className={`owner-room-state ${item.is_active ? "active" : "inactive"}`}>
                                {item.is_active ? "Active" : "Inactive"}
                              </span>
                            </div>
                            <p>{item.duration} {" | "}INR {formatCurrency(item.price)}</p>
                            <small>/{item.slug}</small>
                            {item.description && <p>{item.description}</p>}
                          </div>
                          <div className="owner-room-item-actions">
                            <button type="button" onClick={() => openEditPackageForm(hotel.id, item)}
                              disabled={packageSaving || packageActionId === item.id}>Edit</button>
                            <button type="button"
                              className={item.is_active ? "owner-room-deactivate" : "owner-room-reactivate"}
                              onClick={() => handlePackageStatus(item)}
                              disabled={packageSaving || packageActionId === item.id}>
                              {packageActionId === item.id ? "Saving..." : item.is_active ? "Deactivate" : "Reactivate"}
                            </button>
                            <button type="button" className="owner-package-delete"
                              onClick={() => handleDeletePackage(item)}
                              disabled={packageSaving || packageActionId === item.id}>Delete</button>
                          </div>
                        </article>
                      ))}
                    </div>
                  ) : (
                    <p className="owner-room-empty">No packages added for this hotel yet. Add the first package when ready.</p>
                  )}

                  {packageFormHotelId === hotel.id && (
                    <form className="owner-room-form owner-package-form"
                      onSubmit={(event) => handlePackageSubmit(event, hotel.id)}>
                      <div className="owner-room-form-heading">
                        <div>
                          <span className="owner-detail-label">
                            {editingPackageId !== null ? "EDIT PACKAGE" : "NEW PACKAGE"}
                          </span>
                          <h4>{editingPackageId !== null ? "Update package details" : "Add a hotel package"}</h4>
                        </div>
                        <button type="button" className="owner-room-close"
                          onClick={closePackageForm} disabled={packageSaving}>Close</button>
                      </div>
                      <div className="owner-room-form-grid">
                        <label>Package name *
                          <input type="text" value={packageForm.name}
                            onChange={(event) => {
                              const name = event.target.value;
                              setPackageForm((current) => ({
                                ...current, name,
                                slug: editingPackageId === null ? makePackageSlug(name) : current.slug,
                              }));
                            }} maxLength={180} required />
                        </label>
                        <label>URL slug *
                          <input type="text" value={packageForm.slug}
                            onChange={(event) => setPackageForm({ ...packageForm, slug: makePackageSlug(event.target.value) })}
                            required />
                        </label>
                        <label>Duration *
                          <input type="text" value={packageForm.duration}
                            onChange={(event) => setPackageForm({ ...packageForm, duration: event.target.value })}
                            placeholder="2 Days / 1 Night" maxLength={80} required />
                        </label>
                        <label>Price (INR) *
                          <input type="number" value={packageForm.price}
                            onChange={(event) => setPackageForm({ ...packageForm, price: event.target.value })}
                            min="0.01" step="0.01" required />
                        </label>
                        <label className="owner-room-form-wide">Image URL
                          <input type="url" value={packageForm.image_url}
                            onChange={(event) => setPackageForm({ ...packageForm, image_url: event.target.value })} />
                        </label>
                        <label className="owner-room-form-wide">Description *
                          <textarea value={packageForm.description}
                            onChange={(event) => setPackageForm({ ...packageForm, description: event.target.value })}
                            rows="3" required />
                        </label>
                      </div>
                      <div className="owner-room-form-actions">
                        <button type="button" className="owner-room-close"
                          onClick={closePackageForm} disabled={packageSaving}>Cancel</button>
                        <button type="submit" className="owner-room-save" disabled={packageSaving}>
                          {packageSaving ? "Saving..." : editingPackageId !== null ? "Save Changes" : "Add Package"}
                        </button>
                      </div>
                    </form>
                  )}
                </section>
              </article>
            ))}

            {hotels.length === 0 && (
              <div className="owner-empty">
                <h3>No hotel assigned</h3>
                <p>
                  Your account currently has no assigned hotel.
                  Contact the administrator for access.
                </p>
              </div>
            )}
          </div>
        </section>

        <section className="owner-bookings-section">
          <div className="owner-section-heading">
            <div>

              <p className="owner-eyebrow">GUEST SERVICES</p>
              <h2>Reservation Management</h2>

              <p className="owner-section-description">
                Approve or reject requests. Approved bookings receive
                a temporary payment hold.
              </p>
            </div>
          </div>

          <div className="owner-filter-bar">
            {filters.map(([value, label, count]) => (
              <button
                key={value}
                className={
                  filter === value
                    ? "owner-filter active"
                    : "owner-filter"
                }
                onClick={() => setFilter(value)}
              >
                {label}
                <span>{count}</span>
              </button>
            ))}
          </div>

          {filteredBookings.length === 0 ? (
            <div className="owner-empty">
              <h3>No reservations found</h3>
              <p>
                Reservations for your assigned hotels will appear here.
              </p>
            </div>
          ) : (
            <div className="owner-booking-list">
              {filteredBookings.map((booking) => (
                <article
                  className="owner-booking-card"
                  key={booking.id}
                >
                  <div className="owner-booking-top">
                    <div>
                      <span className="owner-booking-number">
                        RESERVATION #{booking.id}
                      </span>

                      <h3>{booking.hotel_name}</h3>

                      <p className="owner-room-name">
                        {booking.room_name || "Room not specified"}
                      </p>
                    </div>

                    <span className={`owner-status ${booking.status}`}>
                      {booking.status.replaceAll("_", " ")}
                    </span>
                  </div>

                  <div className="owner-card-divider" />

                  <div className="owner-booking-content">
                    <div className="owner-customer">
                      <span className="owner-detail-label">
                        GUEST INFORMATION
                      </span>

                      <h4>{booking.customer_name}</h4>

                      <p>
                        <span>Email</span>
                        {booking.customer_email}
                      </p>

                      <p>
                        <span>Phone</span>
                        {booking.customer_phone || "Not provided"}
                      </p>
                    </div>

                    <div className="owner-booking-details">
                      <div>
                        <span>CHECK-IN</span>
                        <strong>{booking.check_in}</strong>
                      </div>

                      <div>
                        <span>CHECK-OUT</span>
                        <strong>{booking.check_out}</strong>
                      </div>

                      <div>
                        <span>GUESTS</span>
                        <strong>{booking.guests}</strong>
                      </div>

                      <div>
                        <span>ROOMS</span>
                        <strong>{booking.room_count || 1}</strong>
                      </div>
                    </div>
                  </div>

                  {Number(booking.total_amount) > 0 && (
                    <div className="owner-note">
                      <span>BOOKING PRICE SUMMARY</span>

                      <p>
                        Total amount: ₹
                        {formatCurrency(booking.total_amount)}
                      </p>

                      <p>
                        50% advance: ₹
                        {formatCurrency(booking.advance_amount)}
                      </p>

                      <p>
                        Remaining balance: ₹
                        {formatCurrency(booking.balance_amount)}
                      </p>

                      <p>
                        Payment status:{" "}
                        {booking.latest_payment_status || "Not paid"}
                      </p>
                      {booking.latest_payment_id && (
                        <button
                          type="button"
                          className="owner-clear-record"
                          onClick={() => handleClearRecord("payment", booking.latest_payment_id)}
                          disabled={clearingRecord === `payment:${booking.latest_payment_id}`}
                        >
                          {clearingRecord === `payment:${booking.latest_payment_id}` ? "Clearing..." : "Clear payment history entry"}
                        </button>
                      )}
                    </div>
                  )}

                  {booking.status === "pending" && (
                    <div className="owner-note">
                      <span>OWNER RESPONSE DEADLINE</span>
                      {booking.owner_response_due_at ? (
                        <p>{formatDateTime(booking.owner_response_due_at)}</p>
                      ) : (
                        <p>Response deadline not available.</p>
                      )}
                      {(booking.owner_response_overdue === true ||
                        (!booking.owner_response_overdue &&
                          booking.owner_response_due_at &&
                          new Date(booking.owner_response_due_at).getTime() <= Date.now())) && (
                        <p>
                          OVERDUE: The 24-hour response deadline has passed.
                          Please review this booking request.
                        </p>
                      )}
                    </div>
                  )}

                  {booking.hold_expires_at && (
                    <div className="owner-note">
                      <span>PAYMENT HOLD DEADLINE</span>
                      <p>{formatDateTime(booking.hold_expires_at)}</p>
                    </div>
                  )}

                  {booking.customer_note && (
                    <div className="owner-note">
                      <span>GUEST NOTE</span>
                      <p>{booking.customer_note}</p>
                    </div>
                  )}

                  {booking.status === "pending" && (
                    <div className="owner-actions">
                      <button
                        className="owner-confirm"
                        onClick={() =>
                          handleBookingAction(booking.id, "approve")
                        }
                        disabled={processingId === booking.id}
                      >
                        {processingId === booking.id
                          ? "Processing..."
                          : "Approve & Request Payment"}
                      </button>

                      <button
                        className="owner-cancel"
                        onClick={() =>
                          handleBookingAction(booking.id, "reject")
                        }
                        disabled={processingId === booking.id}
                      >
                        Reject Request
                      </button>
                    </div>
                  )}

                  {booking.status === "awaiting_payment" && (
                    <div className="owner-actions">
                      <button
                        className="owner-cancel"
                        onClick={() =>
                          handleBookingAction(booking.id, "cancel")
                        }
                        disabled={processingId === booking.id}
                      >
                        Cancel Payment Hold
                      </button>
                    </div>
                  )}

                  {["rejected", "cancelled", "expired"].includes(booking.status) && (
                    <div className="owner-actions owner-record-actions">
                      <button
                        type="button"
                        className="owner-clear-record"
                        onClick={() => handleClearRecord("booking", booking.id)}
                        disabled={clearingRecord === `booking:${booking.id}`}
                      >
                        {clearingRecord === `booking:${booking.id}` ? "Clearing..." : "Clear from dashboard"}
                      </button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="owner-bookings-section owner-payments-section">
          <div className="owner-section-heading">
            <div>
              <p className="owner-eyebrow">VERIFIED TRANSACTIONS</p>
              <h2>Payment History</h2>
              <p className="owner-section-description">
                Payments for hotels assigned to your account and, where permitted, Konkan Kinara waterpark bookings.
              </p>
            </div>
          </div>
          {ownerPayments.length === 0 ? (
            <div className="owner-empty"><h3>No payment records</h3><p>Verified customer transactions will appear here.</p></div>
          ) : (
            <div className="owner-booking-list">
              {ownerPayments.map((payment) => (
                <article className="owner-booking-card" key={payment.id}>
                  <div className="owner-booking-top">
                    <div>
                      <span className="owner-booking-number">PAYMENT #{payment.id}</span>
                      <h3>{payment.booking_type === "waterpark" ? (payment.package_name || "Waterpark booking") : (payment.hotel_name || "Hotel booking")}</h3>
                      <p className="owner-room-name">
                        {payment.booking_type === "waterpark"
                          ? `Waterpark ${payment.waterpark_reference || `booking #${payment.waterpark_booking_id}`}`
                          : `Booking #${payment.booking_id}`}
                      </p>
                    </div>
                    <span className={`owner-status ${payment.status}`}>{String(payment.status || "").replaceAll("_", " ")}</span>
                  </div>
                  <div className="owner-refund-details">
                    <p><strong>Amount:</strong> {payment.currency || "INR"} {formatCurrency(payment.amount)}</p>
                    <p><strong>Method:</strong> {payment.method || "Not available"}</p>
                    <p><strong>Recorded:</strong> {formatDateTime(payment.paid_at || payment.created_at)}</p>
                    {payment.booking_type === "waterpark" ? (
                      <p><strong>Visit:</strong> {payment.visit_date || "—"} · {payment.slot_start_time || ""}</p>
                    ) : (
                      <p><strong>Check-in:</strong> {payment.check_in || "—"}</p>
                    )}
                  </div>
                  <div className="owner-actions">
                    <button
                      type="button"
                      className="owner-clear-record"
                      onClick={() => handleClearRecord("payment", payment.id)}
                      disabled={clearingRecord === `payment:${payment.id}`}
                    >
                      {clearingRecord === `payment:${payment.id}` ? "Clearing..." : "Clear from dashboard"}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="owner-bookings-section owner-refunds-section">
          <div className="owner-section-heading">
            <div>
              <p className="owner-eyebrow">PAYMENT SUPPORT</p>
              <h2>Refund Management</h2>
              <p className="owner-section-description">Review requests for your assigned hotels. Provider processing is restricted to Razorpay test credentials.</p>
            </div>
          </div>
          {ownerRefunds.length === 0 ? (
            <div className="owner-empty"><h3>No refund requests</h3><p>Customer refund requests for your assigned hotels will appear here.</p></div>
          ) : (
            <div className="owner-booking-list">
              {ownerRefunds.map((refund) => (
                <article className="owner-booking-card owner-refund-card" key={refund.id}>
                  <div className="owner-booking-top">
                    <div>
                      <span className="owner-booking-number">REFUND REQUEST #{refund.id}</span>
                      <h3>{refund.booking_type === "waterpark" ? (refund.package_name || "Waterpark refund") : (refund.hotel_name || "Hotel refund")}</h3>
                      <p className="owner-room-name">
                        {refund.booking_type === "waterpark"
                          ? `Waterpark booking ${refund.waterpark_reference || `#${refund.waterpark_booking_id}`}`
                          : `Booking #${refund.booking_id}`} · Payment #{refund.payment_id}
                      </p>
                    </div>
                    <span className={`owner-status ${refund.status}`}>{String(refund.status || "").replaceAll("_", " ")}</span>
                  </div>
                  <div className="owner-refund-details">
                    <p><strong>Amount:</strong> ₹{formatCurrency(refund.amount)}</p>
                    <p><strong>Reason:</strong> {refund.reason}</p>
                    {refund.review_notes ? <p><strong>Review notes:</strong> {refund.review_notes}</p> : null}
                    <p><strong>Requested:</strong> {formatDateTime(refund.requested_at)}</p>
                    {refund.status === "succeeded" && refund.completion_message ? (
                      <div className="owner-refund-success" role="status">
                        <strong>Refund processed</strong>
                        <p>{refund.completion_message}</p>
                      </div>
                    ) : null}
                    {refund.provider_refund_id ? (
                      <p><strong>Razorpay Refund ID:</strong> {refund.provider_refund_id}</p>
                    ) : null}
                    {refund.processed_at ? (
                      <p><strong>Processed:</strong> {formatDateTime(refund.processed_at)}</p>
                    ) : null}
                  </div>
                  <div className="owner-actions owner-refund-actions">
                    {refund.status === "pending" && <>
                      <button type="button" className="owner-confirm" disabled={refundActionId === refund.id} onClick={() => handleOwnerRefundAction(refund, "approve")}>
                        {refundActionId === refund.id ? "Please wait..." : "Approve and Pay Refund (Test Mode)"}
                      </button>
                      <button type="button" className="owner-reject" disabled={refundActionId === refund.id} onClick={() => handleOwnerRefundAction(refund, "reject")}>Reject</button>
                    </>}
                    {["approved", "processing"].includes(refund.status) && (
                      <button type="button" className="owner-confirm" disabled={refundActionId === refund.id} onClick={() => handleOwnerRefundAction(refund, "process")}>
                        {refundActionId === refund.id ? "Please wait..." : "Retry / Refresh Razorpay Status"}
                      </button>
                    )}
                    {["rejected", "succeeded", "failed"].includes(refund.status) && (
                      <button
                        type="button"
                        className="owner-clear-record"
                        onClick={() => handleClearRecord("refund", refund.id)}
                        disabled={clearingRecord === `refund:${refund.id}`}
                      >
                        {clearingRecord === `refund:${refund.id}` ? "Clearing..." : "Clear from dashboard"}
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="owner-bookings-section owner-reviews-section">
          <div className="owner-section-heading">
            <div>
              <p className="owner-eyebrow">GUEST FEEDBACK</p>
              <h2>Guest Reviews</h2>
              <p className="owner-section-description">
                Read guest feedback for your properties and respond to reviews.
              </p>
            </div>
            <span className="owner-review-count">
              {managedReviews.length} Reviews
            </span>
          </div>

          {reviewError && (
            <div className="owner-review-error" role="alert">
              {reviewError}
            </div>
          )}

          {reviewLoading ? (
            <div className="owner-empty">
              <p>Loading guest reviews...</p>
            </div>
          ) : managedReviews.length === 0 ? (
            <div className="owner-empty">
              <h3>No reviews yet</h3>
              <p>Guest reviews for your properties will appear here.</p>
            </div>
          ) : (
            <div className="owner-review-list">
              {managedReviews.map((review) => (
                <article className="owner-review-card" key={review.id}>
                  <div className="owner-review-top">
                    <div>
                      <span className="owner-detail-label">
                        {review.hotel_name || "Your property"}
                      </span>
                      <h3>{review.title}</h3>
                      <p className="owner-review-guest">
                        {review.guest_name || "Guest"}
                        {review.room_name ? ` · ${review.room_name}` : ""}
                      </p>
                    </div>
                    <div
                      className="owner-review-rating"
                      aria-label={`${review.rating} out of 5 stars`}
                    >
                      {"★".repeat(Number(review.rating) || 0)}
                      {"☆".repeat(5 - (Number(review.rating) || 0))}
                    </div>
                  </div>

                  <p className="owner-review-comment">{review.comment}</p>

                  {review.owner_reply && (
                    <div className="owner-review-existing-reply">
                      <strong>Your response</strong>
                      <p>{review.owner_reply}</p>
                    </div>
                  )}

                  <div className="owner-review-reply">
                    <label htmlFor={`owner-review-reply-${review.id}`}>
                      {review.owner_reply ? "Update your response" : "Write a response"}
                    </label>
                    <textarea
                      id={`owner-review-reply-${review.id}`}
                      rows={3}
                      maxLength={1500}
                      value={replyDrafts[review.id] ?? review.owner_reply ?? ""}
                      onChange={(event) =>
                        setReplyDrafts((current) => ({
                          ...current,
                          [review.id]: event.target.value,
                        }))
                      }
                      placeholder="Thank your guest and respond to their feedback..."
                    />
                    <div className="owner-review-reply-footer">
                      <span>
                        {(replyDrafts[review.id] ?? review.owner_reply ?? "").length}/1500
                      </span>
                      <button
                        type="button"
                        className="owner-confirm"
                        onClick={() => handleReviewReply(review.id)}
                        disabled={replyingReviewId === review.id}
                      >
                        {replyingReviewId === review.id
                          ? "Submitting..."
                          : review.owner_reply
                            ? "Update Reply"
                            : "Post Reply"}
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        {(user?.is_admin || hotels.some((hotel) => hotel.slug === "rajgad-resort")) && (
          <WeddingHallOwnerPanel />
        )}

        <WaterparkOwnerPanel />

        <footer className="owner-footer">
          <div>
            <strong>
              HOTEL <span>IN KONKAN</span>
            </strong>

            <p>Premium Hospitality Management</p>
          </div>

          <a href="#home">Back to Website</a>
        </footer>
      </div>
    </main>
  );
}






