import { api } from "./api";

function loadRazorpayScript() {
  return new Promise((resolve) => {
    if (window.Razorpay) {
      resolve(true);
      return;
    }

    const existingScript = document.querySelector(
      'script[src="https://checkout.razorpay.com/v1/checkout.js"]'
    );
    if (existingScript) {
      existingScript.addEventListener("load", () => resolve(true), { once: true });
      existingScript.addEventListener("error", () => resolve(false), { once: true });
      return;
    }

    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

async function startPayment(booking, bookingType, onSuccess, onError) {
  let callbackCompleted = false;
  const reportError = (message) => {
    if (callbackCompleted) return;
    callbackCompleted = true;
    onError(message);
  };

  try {
    const loaded = await loadRazorpayScript();
    if (!loaded || !window.Razorpay) {
      throw new Error("Unable to load the payment checkout.");
    }

    const order = bookingType === "waterpark"
      ? await api.createWaterparkPaymentOrder(booking.id)
      : bookingType === "hall"
        ? await api.createHallPaymentOrder(booking.id)
        : await api.createPaymentOrder(booking.id);

    if (!order.key_id || !order.order_id || !order.payment_id || !order.amount || order.currency !== "INR") {
      throw new Error("Payment order information is incomplete.");
    }

    const label = bookingType === "waterpark"
      ? `Waterpark booking ${booking.reference || `#${booking.id}`}`
      : bookingType === "hall"
        ? `Wedding hall booking #${booking.id}`
        : `Hotel booking #${booking.id}`;

    const checkout = new window.Razorpay({
      key: order.key_id,
      amount: order.amount,
      currency: order.currency,
      name: "Hotel in Konkan",
      description: label,
      order_id: order.order_id,
      handler: async (response) => {
        if (callbackCompleted) return;
        try {
          const result = await api.verifyPayment({
            payment_record_id: order.payment_id,
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature,
          });
          if (result.verified && ["captured", "late_paid_review"].includes(result.status)) {
            callbackCompleted = true;
            onSuccess(result);
          } else {
            reportError(result.detail || "Payment received but requires further review.");
          }
        } catch (error) {
          reportError(error.message || "Payment verification failed.");
        }
      },
      modal: {
        ondismiss: () => reportError("Payment window closed. Your booking request is unchanged. You can retry before its existing payment deadline."),
      },
      theme: { color: "#b68b50" },
    });

    checkout.on("payment.failed", () => reportError("Payment was not completed. Your booking request has not been cancelled. Retry the same required amount before the existing payment deadline."));
    checkout.open();
  } catch (error) {
    reportError(error.message || "Unable to start payment.");
  }
}

export function startBookingPayment(booking, onSuccess, onError) {
  return startPayment(booking, "hotel", onSuccess, onError);
}

export function startWaterparkPayment(booking, onSuccess, onError) {
  return startPayment(booking, "waterpark", onSuccess, onError);
}

export function startHallPayment(booking, onSuccess, onError) {
  return startPayment(booking, "hall", onSuccess, onError);
}
