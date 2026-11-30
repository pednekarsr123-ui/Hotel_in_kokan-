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

async function request(endpoint, options = {}) {
  const method = (options.method || "GET").toUpperCase();

  const headers = {
    "Content-Type": "application/json",
    ...options.headers,
  };

  if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
    headers["X-CSRFToken"] = await getCsrfToken();
  }

  const [path, query] = endpoint.split("?");
  const url = `${API_URL}/${path}/${query ? `?${query}` : ""}`;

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
  getActivities: () => request("activities"),
  getBlogs: () => request("blogs"),

  getBookings: () => request("bookings"),
  getOwnerBookings: () => request("bookings/owner_bookings"),
  getOwnerDashboard: () => request("hotels/owner_dashboard"),

  getNotifications: () => request("notifications"),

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

  login: (credentials) =>
    request("auth/login", {
      method: "POST",
      body: JSON.stringify(credentials),
    }),

  logout: () =>
    request("auth/logout", {
      method: "POST",
    }),

  getCurrentUser: () => request("auth/me"),

  createPaymentOrder: (bookingId) =>
    request("payments/create-order", {
      method: "POST",
      body: JSON.stringify({ booking_id: bookingId }),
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

  downloadPaymentReceipt: downloadPaymentReceipt,
};
