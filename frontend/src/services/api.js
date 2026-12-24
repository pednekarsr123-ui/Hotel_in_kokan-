
const API_URL = "/api";

async function getCsrfToken() {
  const response = await fetch(`${API_URL}/auth/csrf/`, {
    credentials: "include",
  });

  if (!response.ok) {
    throw new Error("Unable to obtain CSRF token.");
  }

  const data = await response.json();
  return data.csrfToken;
}

const MAX_RETRIES = 3;
const RETRY_DELAY_MS = 1000;

const SAFE_METHODS = ["GET", "HEAD", "OPTIONS"];

async function request(endpoint, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const isSafeMethod = SAFE_METHODS.includes(method);
  const retriesLeft =
    options.retriesLeft !== undefined ? options.retriesLeft : MAX_RETRIES;

  const isFormData =
    typeof FormData !== "undefined" && options.body instanceof FormData;

  const headers = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...options.headers,
  };

  if (isFormData) {
    delete headers["Content-Type"];
  }

  if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
    headers["X-CSRFToken"] = await getCsrfToken();
  }

  const [path, query] = endpoint.split("?");
  const normalizedPath = path.replace(/\/+$/, "");
  const url = `${API_URL}/${normalizedPath}/${query ? `?${query}` : ""}`;

  try {
    const response = await fetch(url, {
      ...options,
      method,
      credentials: "include",
      headers,
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      const errorMessage =
        data.detail ||
        Object.values(data).flat().join(" ") ||
        "Something went wrong";

      throw new Error(errorMessage);
    }

    return data;
  } catch (error) {
    if (isSafeMethod && retriesLeft > 0 && shouldRetry(error)) {
      await new Promise((resolve) =>
        setTimeout(
          resolve,
          RETRY_DELAY_MS * (MAX_RETRIES - retriesLeft + 1)
        )
      );

      return request(endpoint, {
        ...options,
        retriesLeft: retriesLeft - 1,
      });
    }

    throw error;
  }
}

function shouldRetry(error) {
  const message = error.message || "";

  return (
    message.includes("network") ||
    message.includes("fetch") ||
    message.includes("Failed to fetch") ||
    message.includes("Unable to load")
  );
}

async function downloadPaymentReceipt(paymentId) {
  const response = await fetch(
    `${API_URL}/payments/${paymentId}/receipt/`,
    {
      method: "GET",
      credentials: "include",
    }
  );

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || "Unable to download payment receipt.");
  }

  const blob = await response.blob();
  const objectUrl = window.URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = objectUrl;
  link.download = `payment-receipt-${paymentId}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();

  window.URL.revokeObjectURL(objectUrl);
}

export const api = {
  getHotels: () => request("hotels"),
  getDestinations: () => request("destinations"),
  getPackages: () => request("packages"),
  createPackage: (packageData) =>
    request("packages", {
      method: "POST",
      body: JSON.stringify(packageData),
    }),

  updatePackage: (id, packageData) =>
    request(`packages/${id}`, {
      method: "PATCH",
      body: JSON.stringify(packageData),
    }),

  deletePackage: (id) =>
    request(`packages/${id}`, {
      method: "DELETE",
    }),
  getActivities: () => request("activities"),
  getBlogs: () => request("blogs"),

  getBookings: () => request("bookings"),
  getOwnerBookings: () => request("bookings/owner_bookings"),
  getOwnerDashboard: () => request("hotels/owner_dashboard"),

  getNotifications: () => request("notifications"),

  hideDashboardRecord: (recordType, recordId) =>
    request("dashboard/hide-record", {
      method: "POST",
      body: JSON.stringify({
        record_type: recordType,
        record_id: recordId,
      }),
    }),

  markNotificationRead: (id) =>
    request(`notifications/${id}/mark_read`, {
      method: "POST",
    }),

  markAllNotificationsRead: () =>
    request("notifications/mark_all_read", {
      method: "POST",
    }),

  getRooms: () => request("rooms"),

  createRoom: (room) =>
    request("rooms", {
      method: "POST",
      body: JSON.stringify(room),
    }),

  updateRoom: (id, room) =>
    request(`rooms/${id}`, {
      method: "PATCH",
      body: JSON.stringify(room),
    }),

  deleteRoom: (id) =>
    request(`rooms/${id}`, {
      method: "DELETE",
    }),

  getRoomAvailability: (params) =>
    request(`bookings/availability?${new URLSearchParams(params).toString()}`),

  createBooking: (booking) =>
    request("bookings", {
      method: "POST",
      body: JSON.stringify(booking),
    }),

  approveBooking: (id) =>
    request(`bookings/${id}/approve`, {
      method: "POST",
    }),

  confirmBooking: (id) =>
    request(`bookings/${id}/confirm`, {
      method: "POST",
    }),

  rejectBooking: (id) =>
    request(`bookings/${id}/reject`, {
      method: "POST",
    }),

  cancelBooking: (id) =>
    request(`bookings/${id}/cancel`, {
      method: "POST",
    }),

  register: (user) =>
    request("auth/register", {
      method: "POST",
      body: JSON.stringify(user),
    }),

  verifyRegistrationOtp: (data) =>
    request("auth/verify-registration-otp", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  resendRegistrationOtp: (data) =>
    request("auth/resend-registration-otp", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  login: (credentials) =>
    request("auth/login", {
      method: "POST",
      body: JSON.stringify(credentials),
    }),

  ownerLogin: (credentials) =>
    request("auth/owner-login", {
      method: "POST",
      body: JSON.stringify(credentials),
    }),

  logout: () =>
    request("auth/logout", {
      method: "POST",
    }),

  getWaterparkFacilities: () => request("waterpark/facilities"),
  getWaterparkPackages: () => request("waterpark/packages"),
  getWaterparkSlots: () => request("waterpark/slots"),
  getWaterparkSettings: () => request("waterpark/settings"),
  getWaterparkImages: () => request("waterpark/images"),

  createWaterparkBooking: (booking) =>
    request("waterpark/bookings", {
      method: "POST",
      body: JSON.stringify(booking),
    }),

  getMyWaterparkBookings: () =>
    request("waterpark/my-bookings"),

  getOwnerWaterparkBookings: () =>
    request("waterpark/owner/bookings"),

  decideOwnerWaterparkBooking: (id, decision, decisionNote = "") =>
    request(`waterpark/owner/bookings/${id}/${decision}`, {
      method: "POST",
      body: JSON.stringify({ decision_note: decisionNote }),
    }),

  getOwnerWaterparkImages: () =>
    request("waterpark/owner/images"),

  uploadWaterparkImage: (formData) =>
    request("waterpark/owner/images", {
      method: "POST",
      body: formData,
    }),

  updateWaterparkImage: (id, data) =>
    request(`waterpark/owner/images/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  deleteWaterparkImage: (id) =>
    request(`waterpark/owner/images/${id}`, {
      method: "DELETE",
    }),

  getOwnerWaterparkPackages: () =>
    request("waterpark/owner/packages"),

  updateOwnerWaterparkPackage: (id, data) =>
    request(`waterpark/owner/packages/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  getOwnerWaterparkSlots: () =>
    request("waterpark/owner/slots"),

  createOwnerWaterparkSlot: (data) =>
    request("waterpark/owner/slots", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updateOwnerWaterparkSlot: (id, data) =>
    request(`waterpark/owner/slots/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  getOwnerWaterparkSettings: () =>
    request("waterpark/owner/settings"),

  updateOwnerWaterparkSettings: (data) =>
    request("waterpark/owner/settings", {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  getWeddingHall: () => request("wedding-hall"),
  getMyWeddingHallBookings: () => request("wedding-hall/my-bookings"),
  createWeddingHallBooking: (data) => request("wedding-hall/my-bookings", { method: "POST", body: JSON.stringify(data) }),
  getOwnerWeddingHall: () => request("wedding-hall/owner"),
  updateOwnerWeddingHall: (data) => request("wedding-hall/owner", { method: "PATCH", body: JSON.stringify(data) }),
  createWeddingHallItem: (resource, data) => request(`wedding-hall/owner/${resource}`, { method: "POST", body: JSON.stringify(data) }),
  updateWeddingHallItem: (resource, id, data) => request(`wedding-hall/owner/${resource}/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteWeddingHallItem: (resource, id) => request(`wedding-hall/owner/${resource}/${id}`, { method: "DELETE" }),
  uploadWeddingHallImage: (formData) => request("wedding-hall/owner/images", { method: "POST", body: formData }),
  deleteWeddingHallImage: (id) => request(`wedding-hall/owner/images/${id}`, { method: "DELETE" }),
  decideWeddingHallBooking: (id, decision, decision_note = "") => request(`wedding-hall/owner/bookings/${id}/${decision}`, { method: "POST", body: JSON.stringify({ decision_note }) }),

  getCurrentUser: () => request("auth/me"),

  createPaymentOrder: (bookingId) =>
    request("payments/create-order", {
      method: "POST",
      body: JSON.stringify({ booking_id: bookingId }),
    }),

  createWaterparkPaymentOrder: (waterparkBookingId) =>
    request("payments/create-order", {
      method: "POST",
      body: JSON.stringify({ waterpark_booking_id: waterparkBookingId }),
    }),

  createHallPaymentOrder: (hallBookingId) =>
    request("payments/create-order", {
      method: "POST",
      body: JSON.stringify({ hall_booking_id: hallBookingId }),
    }),

  verifyPayment: (paymentData) =>
    request("payments/verify", {
      method: "POST",
      body: JSON.stringify(paymentData),
    }),

  getPaymentHistory: () => request("payments/history"),

  getRefundRequests: () => request("payments/refunds"),

  reviewOwnerRefund: (id, reviewData) =>
    request(`payments/refunds/${id}/review`, {
      method: "POST", body: JSON.stringify(reviewData),
    }),

  processOwnerRefund: (id) =>
    request(`payments/refunds/${id}/process`, {
      method: "POST", body: JSON.stringify({}),
    }),

  createRefundRequest: (refundData) =>
    request("payments/refunds", {
      method: "POST",
      body: JSON.stringify(refundData),
    }),



  getReviews: (params) =>
    request(`reviews?${new URLSearchParams(params || {}).toString()}`),

  getReviewSummary: (params) =>
    request(`reviews/summary?${new URLSearchParams(params || {}).toString()}`),

  getReviewEligible: () => request("reviews/eligible/"),

  createReview: (review) =>
    request("reviews/", {
      method: "POST",
      body: JSON.stringify(review),
    }),

  updateReview: (id, review) =>
    request(`reviews/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(review),
    }),

  deleteReview: (id) =>
    request(`reviews/${id}/`, {
      method: "DELETE",
    }),

  replyToReview: (id, replyData) =>
    request(`reviews/${id}/reply/`, {
      method: "POST",
      body: JSON.stringify(replyData),
    }),

  downloadPaymentReceipt: downloadPaymentReceipt,

  requestPasswordResetOtp: (data) =>
    request("auth/request-password-reset-otp", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  resetPassword: (data) =>
    request("auth/reset-password", {
      method: "POST",
      body: JSON.stringify(data),
    }),

};

