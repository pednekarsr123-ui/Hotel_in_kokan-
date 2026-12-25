import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { showToast } from "../components/ToastViewport";
import { startBookingPayment } from "../services/payment";
import "./Dashboard.css";
import NotificationCenter from "../components/NotificationCenter";
import ReviewForm from "../components/ReviewForm";

function formatCurrency(value) {
  return Number(value || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-IN");
}

function statusLabel(value) {
  return String(value || "unknown").replaceAll("_", " ");
}

function getBookingDisplayStatus(booking, now) {
  if (booking?.status === "awaiting_payment" && booking.hold_expires_at) {
    const deadline = new Date(booking.hold_expires_at).getTime();

    if (Number.isFinite(deadline) && deadline <= now) {
      return "expired";
    }
  }

  return booking?.status || "unknown";
}

function normalizeList(value) {
  if (Array.isArray(value)) return value;

  if (value && typeof value === "object") {
    for (const key of ["results", "payments", "bookings", "refunds", "data"]) {
      if (Array.isArray(value[key])) return value[key];
    }

    if (value.data && typeof value.data === "object") {
      return normalizeList(value.data);
    }
  }

  console.warn("Dashboard API returned a non-array list:", value);
  return [];
}

export default function Dashboard() {
  const [user, setUser] = useState(null);
  const [bookings, setBookings] = useState([]);
  const [currentTime, setCurrentTime] = useState(() => Date.now());
  const [payments, setPayments] = useState([]);
  const [refunds, setRefunds] = useState([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  const [payingBooking, setPayingBooking] = useState(null);

  const [paymentError, setPaymentError] = useState("");
  const [receiptLoading, setReceiptLoading] = useState(null);

  const [refundPayment, setRefundPayment] = useState(null);
  const [refundAmount, setRefundAmount] = useState("");
  const [refundReason, setRefundReason] = useState("");
  const [refundSubmitting, setRefundSubmitting] = useState(false);
  const [refundError, setRefundError] = useState("");

  const [eligibleBookings, setEligibleBookings] = useState([]);
  const [showReviewForm, setShowReviewForm] = useState(false);
  const [reviewSubmitting, setReviewSubmitting] = useState(false);
  const [clearingRecord, setClearingRecord] = useState("");

  async function handleClearRecord(recordType, recordId) {
    const confirmed = window.confirm(
      "Hide this record from your dashboard? The original database record and its status will remain unchanged."
    );
    if (!confirmed) return;

    const key = `${recordType}:${recordId}`;
    setClearingRecord(key);
    try {
      await api.hideDashboardRecord(recordType, recordId);

      if (recordType === "booking") {
        setBookings(current => current.filter(item => item.id !== recordId));
      } else if (recordType === "payment") {
        setPayments(current => current.filter(item => item.id !== recordId));
        if (refundPayment?.id === recordId) {
          setRefundPayment(null);
          setRefundAmount("");
          setRefundReason("");
        }
      } else if (recordType === "refund") {
        setRefunds(current => current.filter(item => item.id !== recordId));
      }

      showToast(
        "Record cleared from your dashboard. The original record remains securely stored.",
        "success",
        { title: "Record cleared" }
      );
    } catch (err) {
      showToast(
        err.message || "Unable to clear this record.",
        "error",
        { title: "Unable to clear record", duration: 7000 }
      );
    } finally {
      setClearingRecord("");
    }
  }

  function canClearCustomerBooking(booking) {
    if (["rejected", "cancelled", "expired"].includes(booking.status)) {
      return true;
    }

    if (booking.status !== "confirmed" || !booking.check_out) {
      return false;
    }

    const now = new Date();
    const today = [
      now.getFullYear(),
      String(now.getMonth() + 1).padStart(2, "0"),
      String(now.getDate()).padStart(2, "0"),
    ].join("-");

    return booking.check_out <= today;
  }

  async function loadDashboard() {
    const [currentUser, bookingData, paymentData, refundData] =
      await Promise.all([
        api.getCurrentUser(),
        api.getBookings(),
        api.getPaymentHistory(),
        api.getRefundRequests(),
      ]);

    setUser(currentUser);
    setBookings(normalizeList(bookingData));
    setPayments(normalizeList(paymentData));
    setRefunds(normalizeList(refundData));

    try {
      const eligible = await api.getReviewEligible();

      setEligibleBookings(
        Array.isArray(eligible)
          ? eligible.map((booking) => ({
            ...booking,
            id: booking.booking_id ?? booking.id,
          }))
          : []
      );
    } catch {
      setEligibleBookings([]);
    }
  }

  useEffect(() => {
    async function initialize() {
      try {
        await loadDashboard();
      } catch (err) {
        setError(err.message || "Unable to load dashboard.");
      } finally {
        setLoading(false);
      }
    }

    initialize();
  }, []);

  useEffect(() => {
    let active = true;

    const clockInterval = window.setInterval(() => {
      setCurrentTime(Date.now());
    }, 1000);

    const bookingInterval = window.setInterval(async () => {
      try {
        const bookingData = await api.getBookings();

        if (active) {
          setBookings(normalizeList(bookingData));
        }
      } catch (err) {
        if (active) {
          console.warn("Automatic booking refresh failed:", err);
        }
      }
    }, 30000);

    return () => {
      active = false;
      window.clearInterval(clockInterval);
      window.clearInterval(bookingInterval);
    };
  }, []);

  async function handleLogout() {
    setLoggingOut(true);
    setError("");

    try {
      await api.logout();
      window.location.hash = "home";
    } catch (err) {
      showToast(
        err.message || "Unable to logout.",
        "error",
        { title: "Logout failed", duration: 7000 }
      );
      setLoggingOut(false);
    }
  }

  async function handlePayment(booking) {
    setPaymentError("");
    setPayingBooking(booking.id);

    await startBookingPayment(
      booking,
      async (result) => {
        showToast(
          result.detail || "Payment verification completed.",
          "success",
          { title: "Payment verified", duration: 7000 }
        );

        try {
          await loadDashboard();
        } catch {
          setPaymentError(
            "Payment was verified. Refresh your dashboard to update the booking."
          );
        }

        setPayingBooking(null);
      },
      (message) => {
        setPaymentError(message);
        setPayingBooking(null);
      }
    );
  }

  async function handleReceipt(payment) {
    setReceiptLoading(payment.id);
    setpaymentErrorSafe("");

    try {
      await api.downloadPaymentReceipt(payment.id);
    } catch (err) {
      showToast(
        err.message || "Unable to download receipt.",
        "error",
        { title: "Receipt download failed", duration: 7000 }
      );
    } finally {
      setReceiptLoading(null);
    }
  }

  function setpaymentErrorSafe(message) {
    setPaymentError(message);
  }

  function openRefundForm(payment) {
    if (refundPayment?.id === payment.id) {
      setRefundPayment(null);
      setRefundAmount("");
      setRefundReason("");
      setRefundError("");
      return;
    }

    setRefundPayment(payment);
    setRefundAmount(payment.amount || "");
    setRefundReason("");

    setRefundError("");
  }

  async function handleRefundSubmit(event) {
    event.preventDefault();

    if (!refundPayment) return;

    setRefundSubmitting(true);
    setRefundError("");


    try {
      const result = await api.createRefundRequest({
        payment_id: refundPayment.id,
        amount: refundAmount,
        reason: refundReason,
      });

      showToast(
      result.detail || "Refund request submitted.",
      "success",
      { title: "Refund request submitted", duration: 7000 }
    );
      setRefundPayment(null);
      setRefundAmount("");
      setRefundReason("");

      await loadDashboard();
    } catch (err) {
      setRefundError(err.message || "Unable to submit refund request.");
    } finally {
      setRefundSubmitting(false);
    }
  }

  if (loading) {
    return (
      <main className="dashboard-loading">
        Loading your dashboard...
      </main>
    );
  }

  if (error && !user) {
    return (
      <main className="dashboard-loading">
        <div className="dashboard-error">{error}</div>
        <a href="#login" className="dashboard-primary-button">
          Login
        </a>
      </main>
    );
  }

  const countStatus = (value) =>
    bookings.filter((booking) => booking.status === value).length;

  const capturedPayments = payments.filter(
    (payment) => payment.status === "captured"
  );

  return (
    <main className="dashboard-page">
      <div className="dashboard-container">
        <div className="dashboard-header">
          <div>
            <p className="dashboard-eyebrow">YOUR PERSONAL SPACE</p>
            <h1>
              Welcome back, <i>{user?.username}</i>
            </h1>
            <p>Manage your account and explore your Konkan journeys.</p>
          </div>

          <button
            className="dashboard-logout"
            onClick={handleLogout}
            disabled={loggingOut}
          >
            {loggingOut ? "Logging out..." : "Logout"}
          </button>
        </div>

        {error && <div className="dashboard-error">{error}</div>}
        {paymentError && (
          <div className="dashboard-error">{paymentError}</div>
        )}
        {refundError && (
          <div className="dashboard-error">{refundError}</div>
        )}

        <NotificationCenter />

        <div className="dashboard-stats">
          <div className="dashboard-stat">
            <span>Total Bookings</span>
            <strong>{bookings.length}</strong>
          </div>
          <div className="dashboard-stat">
            <span>Pending Review</span>
            <strong>{countStatus("pending")}</strong>
          </div>
          <div className="dashboard-stat">
            <span>Awaiting Payment</span>
            <strong>{countStatus("awaiting_payment")}</strong>
          </div>
          <div className="dashboard-stat">
            <span>Confirmed Bookings</span>
            <strong>{countStatus("confirmed")}</strong>
          </div>
        </div>

        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <p className="dashboard-eyebrow">ACCOUNT INFORMATION</p>
              <h2>My Profile</h2>
            </div>
          </div>

          <div className="dashboard-profile">
            <div className="dashboard-avatar">
              {user?.username?.charAt(0).toUpperCase()}
            </div>
            <div>
              <h3>{user?.username}</h3>
              <p>{user?.email}</p>
              <p>{user?.phone_number || "Phone number not provided"}</p>
            </div>
          </div>
        </section>

        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <p className="dashboard-eyebrow">YOUR TRAVEL HISTORY</p>
              <h2>My Bookings</h2>
            </div>
            <a href="#booking" className="dashboard-primary-button">
              + New Booking
            </a>
          </div>

          {bookings.length === 0 ? (
            <div className="dashboard-empty">
              <h3>No bookings yet</h3>
              <p>Your next Konkan adventure starts here.</p>
              <a href="#booking" className="dashboard-primary-button">
                Explore Booking
              </a>
            </div>
          ) : (
            <div className="dashboard-bookings">
              {bookings.map((booking) => (
                <article className="dashboard-booking-card" key={booking.id}>
                  <div className="dashboard-booking-top">
                    <div>
                      <span>BOOKING #{booking.id}</span>
                      <h3>{booking.hotel_name}</h3>
                    </div>
                    <span
                      className={`dashboard-status ${getBookingDisplayStatus(
                        booking,
                        currentTime
                      )}`}
                    >
                      {statusLabel(
                        getBookingDisplayStatus(booking, currentTime)
                      )}
                    </span>
                  </div>

                  <div className="dashboard-booking-details">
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

                  {Number(booking.total_amount) > 0 && (
                    <div className="dashboard-booking-payment">
                      <strong>Booking Price Summary</strong>
                      <p>Total amount: ₹{formatCurrency(booking.total_amount)}</p>
                      <p>Advance: ₹{formatCurrency(booking.advance_amount)}</p>
                      <p>Remaining balance: ₹{formatCurrency(booking.balance_amount)}</p>
                    </div>
                  )}

                  {booking.status === "pending" && (
                    <div className="dashboard-booking-payment">
                      <strong>Pending Owner Review</strong>
                      <p>
                        Your booking request has been received. You will be notified
                        of the owner's decision within 24 hours.
                      </p>
                      {booking.owner_response_due_at && (
                        <p>
                          Owner response deadline:{" "}
                          {formatDate(booking.owner_response_due_at)}
                        </p>
                      )}
                      {(booking.owner_response_overdue === true ||
                        (!booking.owner_response_overdue &&
                          booking.owner_response_due_at &&
                          new Date(booking.owner_response_due_at).getTime() <= Date.now())) && (
                        <p>
                          The 24-hour response deadline has passed. Your request
                          remains pending while the hotel owner reviews it.
                        </p>
                      )}
                    </div>
                  )}

                  {getBookingDisplayStatus(booking, currentTime) ===
                    "awaiting_payment" &&
                    booking.hold_expires_at &&
                    new Date(booking.hold_expires_at).getTime() > currentTime && (
                    <div className="dashboard-booking-payment">
                      <strong>Approved - Advance Payment Required</strong>
                      <p>
                        {booking.hold_expires_at
                          ? `Temporary hold expires: ${formatDate(
                            booking.hold_expires_at
                          )}`
                          : "Your room is temporarily held."}
                      </p>
                      <button
                        className="dashboard-primary-button"
                        onClick={() => handlePayment(booking)}
                        disabled={payingBooking === booking.id}
                      >
                        {payingBooking === booking.id
                          ? "Opening payment..."
                          : "Pay 50% Advance"}
                      </button>
                    </div>
                  )}

                  {booking.status === "confirmed" && (
                    <p>Your booking is confirmed. Thank you for choosing Hotel in Konkan.</p>
                  )}
                  {booking.status === "rejected" && (
                    <p>Your booking request was not accepted by the hotel.</p>
                  )}
                  {getBookingDisplayStatus(booking, currentTime) === "expired" && (
                    <p>Your payment time has expired. Please submit a new booking request.</p>
                  )}
                  {booking.status === "cancelled" && (
                    <p>This booking request has been cancelled.</p>
                  )}
                  {canClearCustomerBooking(booking) && (
                    <div className="dashboard-record-actions">
                      <button
                        type="button"
                        className="dashboard-clear-button"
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

        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <p className="dashboard-eyebrow">TRANSACTION RECORDS</p>
              <h2>Payment History</h2>
            </div>
          </div>

          {payments.length === 0 ? (
            <div className="dashboard-empty">
              <h3>No payment records yet</h3>
              <p>Your payment transactions will appear here.</p>
            </div>
          ) : (
            <div className="dashboard-payment-list">
              {payments.map((payment) => (
                <article className="dashboard-payment-card" key={payment.id}>
                  <div className="dashboard-payment-heading">
                    <div>
                      <h3>{payment.booking_type === "waterpark" ? (payment.package_name || "Waterpark Booking") : (payment.hotel_name || "Hotel Booking")}</h3>
                      <p>
                        Payment #{payment.id} · {payment.booking_type === "waterpark"
                          ? `Waterpark booking ${payment.waterpark_reference || `#${payment.waterpark_booking_id}`}`
                          : `Booking #${payment.booking_id}`}
                      </p>
                    </div>
                    <span className={`dashboard-status ${payment.status}`}>
                      {statusLabel(payment.status)}
                    </span>
                  </div>

                  <div className="dashboard-payment-meta">
                    <div>
                      <span>AMOUNT</span>
                      <strong>
                        {payment.currency || "INR"} {formatCurrency(payment.amount)}
                      </strong>
                    </div>
                    <div>
                      <span>PAYMENT METHOD</span>
                      <strong>{payment.method || "—"}</strong>
                    </div>
                    <div>
                      <span>PAYMENT DATE</span>
                      <strong>{formatDate(payment.paid_at || payment.created_at)}</strong>
                    </div>
                    <div>
                      <span>{payment.booking_type === "waterpark" ? "VISIT DATE" : "CHECK-IN"}</span>
                      <strong>{payment.booking_type === "waterpark" ? (payment.visit_date || "—") : (payment.check_in || "—")}</strong>
                    </div>
                  </div>

                  <div className="dashboard-payment-actions">
                    {["captured", "refunded"].includes(payment.status) && (
                      <button
                        className="dashboard-secondary-button"
                        onClick={() => handleReceipt(payment)}
                        disabled={receiptLoading === payment.id}
                      >
                        {receiptLoading === payment.id
                          ? "Downloading..."
                          : payment.status === "refunded"
                            ? "Download Original Payment Receipt"
                            : "Download PDF Receipt"}
                      </button>
                    )}
                    {payment.status === "captured" && (
                      <button
                        className="dashboard-secondary-button"
                        onClick={() => openRefundForm(payment)}
                      >
                        {refundPayment?.id === payment.id
                          ? "Close Refund Form"
                          : "Request Refund"}
                      </button>
                    )}
                    <button
                      type="button"
                      className="dashboard-clear-button"
                      onClick={() => handleClearRecord("payment", payment.id)}
                      disabled={clearingRecord === `payment:${payment.id}`}
                    >
                      {clearingRecord === `payment:${payment.id}` ? "Clearing..." : "Clear from dashboard"}
                    </button>
                  </div>

                  {refundPayment?.id === payment.id && (
                    <section className="dashboard-refund-form-section">
                      <div className="dashboard-section-heading">
                        <div>
                          <p className="dashboard-eyebrow">REFUND REQUEST</p>
                          <h2>Payment #{refundPayment.id}</h2>
                        </div>
                        <button
                          type="button"
                          className="dashboard-secondary-button"
                          onClick={() => setRefundPayment(null)}
                          disabled={refundSubmitting}
                        >
                          Close
                        </button>
                      </div>

                      <form
                        className="dashboard-refund-form"
                        onSubmit={handleRefundSubmit}
                      >
                        <label>
                          Refund Amount (₹, minimum ₹1.00)
                          <input
                            type="number"
                            min="1.00"
                            step="0.01"
                            max={refundPayment.amount}
                            value={refundAmount}
                            readOnly
                            required
                          />
                        </label>

                        <label>
                          Reason for Refund
                          <textarea
                            value={refundReason}
                            onChange={(event) => setRefundReason(event.target.value)}
                            minLength={10}
                            maxLength={2000}
                            rows={4}
                            placeholder="Explain why you are requesting a refund..."
                            required
                          />
                        </label>

                        <p className="dashboard-refund-hint">
                          Your request will be reviewed. Submitting a request does not
                          automatically process a payment refund.
                        </p>

                        <button
                          className="dashboard-primary-button"
                          type="submit"
                          disabled={refundSubmitting}
                        >
                          {refundSubmitting
                            ? "Submitting..."
                            : "Submit Refund Request"}
                        </button>
                      </form>
                    </section>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="dashboard-section">
          <div className="dashboard-section-heading">
            <div>
              <p className="dashboard-eyebrow">REFUND MANAGEMENT</p>
              <h2>My Refund Requests</h2>
            </div>
          </div>

          {refunds.length === 0 ? (
            <div className="dashboard-empty">
              <h3>No refund requests</h3>
              <p>Any refund requests you submit will be tracked here.</p>
            </div>
          ) : (
            <div className="dashboard-refund-list">
              {refunds.map((refund) => (
                <article className="dashboard-refund-card" key={refund.id}>
                  <div className="dashboard-payment-heading">
                    <div>
                      <h3>{refund.booking_type === "waterpark" ? (refund.package_name || "Waterpark Booking") : (refund.hotel_name || "Hotel Booking")}</h3>
                      <p>Refund #{refund.id} · Payment #{refund.payment_id}</p>
                    </div>
                    <span className={`dashboard-status ${refund.status}`}>
                      {statusLabel(refund.status)}
                    </span>
                  </div>
                  <div className="dashboard-payment-meta">
                    <div>
                      <span>REQUESTED AMOUNT</span>
                      <strong>₹{formatCurrency(refund.amount)}</strong>
                    </div>
                    <div>
                      <span>REQUEST DATE</span>
                      <strong>{formatDate(refund.requested_at)}</strong>
                    </div>
                  </div>
                  <p className="dashboard-refund-reason">{refund.reason}</p>
                  {refund.status === "succeeded" && refund.completion_message && (
                    <div className="dashboard-refund-success" role="status">
                      <strong>Refund processed</strong>
                      <p>{refund.completion_message}</p>
                    </div>
                  )}
                  {refund.review_notes && (
                    <div className="dashboard-refund-notes">
                      <strong>Review notes</strong>
                      <p>{refund.review_notes}</p>
                    </div>
                  )}
                  {["rejected", "succeeded", "failed"].includes(refund.status) && (
                    <div className="dashboard-record-actions">
                      <button
                        type="button"
                        className="dashboard-clear-button"
                        onClick={() => handleClearRecord("refund", refund.id)}
                        disabled={clearingRecord === `refund:${refund.id}`}
                      >
                        {clearingRecord === `refund:${refund.id}` ? "Clearing..." : "Clear from dashboard"}
                      </button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>

        {eligibleBookings.length > 0 && (
          <section className="dashboard-section dashboard-review-section">
            <div className="dashboard-section-heading">
              <div>
                <p className="dashboard-eyebrow">SHARE YOUR EXPERIENCE</p>
                <h2>Write a Review</h2>
              </div>
              {showReviewForm && (
                <button
                  className="dashboard-secondary-button"
                  onClick={() => setShowReviewForm(false)}
                >
                  Cancel
                </button>
              )}
            </div>

            {!showReviewForm && (
              <button
                className="dashboard-primary-button"
                onClick={() => setShowReviewForm(true)}
              >
                + Write a Review
              </button>
            )}

            {showReviewForm && (
              <div className="dashboard-review-form">
                {eligibleBookings.map((booking) => (
                  <article
                    key={booking.id}
                    className="dashboard-review-booking-card"
                  >
                    <div className="dashboard-review-booking-info">
                      <h4>{booking.hotel_name}</h4>
                      <p>
                        {booking.check_in} to {booking.check_out}
                      </p>
                    </div>
                    <ReviewForm
                      key={booking.id}
                      booking={{
                        id: booking.id,
                        hotel_name: booking.hotel_name,
                      }}
                      onSuccess={() => {
                        setShowReviewForm(false);
                        loadDashboard();
                      }}
                    />
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        <div className="dashboard-footer">
          <p>Discover more. Travel slower. Love Konkan.</p>
          <a href="#home">Back to Home</a>
        </div>
      </div>
    </main>
  );
}





