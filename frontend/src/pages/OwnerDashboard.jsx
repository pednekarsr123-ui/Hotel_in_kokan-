
import React, { useEffect, useState } from "react";
import { api } from "../services/api";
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
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [processingId, setProcessingId] = useState(null);
  const [loggingOut, setLoggingOut] = useState(false);
  const [filter, setFilter] = useState("all");

  async function loadDashboard() {
    const [dashboardData, bookingData] = await Promise.all([
      api.getOwnerDashboard(),
      api.getOwnerBookings(),
    ]);

    setHotels(dashboardData.hotels || []);
    setBookings(bookingData.results || bookingData);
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
    setMessage("");

    try {
      await loadDashboard();
      setMessage("Dashboard updated successfully.");
    } catch (err) {
      setError(err.message || "Unable to refresh dashboard.");
    } finally {
      setRefreshing(false);
    }
  }

  async function handleBookingAction(id, action) {
    setProcessingId(id);
    setError("");
    setMessage("");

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
      setError(err.message || "Unable to update booking.");
    } finally {
      setProcessingId(null);
    }
  }

  async function handleLogout() {
    setLoggingOut(true);

    try {
      await api.logout();
      window.location.hash = "home";
    } catch (err) {
      setError(err.message || "Unable to logout.");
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

        {message && (
          <div className="owner-alert owner-alert-success">
            {message}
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

                <div className="owner-note">
                  <span>ROOM INVENTORY</span>

                  {hotel.rooms?.length ? (
                    hotel.rooms.map((room) => (
                      <p key={room.id}>
                        {room.name} — {room.total_rooms} room(s)
                      </p>
                    ))
                  ) : (
                    <p>No rooms registered.</p>
                  )}
                </div>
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
                </article>
              ))}
            </div>
          )}
        </section>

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
