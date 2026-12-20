
import React, { useEffect, useRef, useState } from "react";
import "./ToastViewport.css";

const DEFAULT_DURATION = 5000;
const MAX_VISIBLE_TOASTS = 4;

export function showToast(message, type = "info", options = {}) {
  if (typeof window === "undefined" || !message) return;

  window.dispatchEvent(
    new CustomEvent("hotelinkonkan:toast", {
      detail: {
        message: String(message),
        type,
        title: options.title || "",
        duration: options.duration,
      },
    })
  );
}

const toastConfig = {
  success: {
    title: "Success",
    icon: "✓",
  },
  error: {
    title: "Something went wrong",
    icon: "!",
  },
  warning: {
    title: "Please note",
    icon: "⚠",
  },
  info: {
    title: "Information",
    icon: "i",
  },
};

export default function ToastViewport() {
  const [toasts, setToasts] = useState([]);
  const timers = useRef(new Map());

  useEffect(() => {
    function dismissToast(id) {
      const timer = timers.current.get(id);

      if (timer) {
        window.clearTimeout(timer);
        timers.current.delete(id);
      }

      setToasts((current) =>
        current.filter((toast) => toast.id !== id)
      );
    }

    function handleToast(event) {
      const detail = event.detail || {};
      const message = detail.message;

      if (!message) return;

      const type = Object.hasOwn(toastConfig, detail.type)
        ? detail.type
        : "info";

      const duration = Number.isFinite(detail.duration)
        ? Math.max(1500, Math.min(detail.duration, 15000))
        : DEFAULT_DURATION;

      const id = `${Date.now()}-${Math.random()}`;

      const toast = {
        id,
        message: String(message),
        type,
        title: detail.title || toastConfig[type].title,
        duration,
      };

      setToasts((current) => {
        const next = [...current, toast];
        const removed = next.length > MAX_VISIBLE_TOASTS
          ? next.slice(0, next.length - MAX_VISIBLE_TOASTS)
          : [];

        removed.forEach((item) => {
          const timer = timers.current.get(item.id);
          if (timer) window.clearTimeout(timer);
          timers.current.delete(item.id);
        });

        return next.slice(-MAX_VISIBLE_TOASTS);
      });

      const timer = window.setTimeout(
        () => dismissToast(id),
        duration
      );

      timers.current.set(id, timer);
    }

    window.addEventListener("hotelinkonkan:toast", handleToast);

    return () => {
      window.removeEventListener("hotelinkonkan:toast", handleToast);

      timers.current.forEach((timer) => {
        window.clearTimeout(timer);
      });

      timers.current.clear();
    };
  }, []);

  function dismiss(id) {
    const timer = timers.current.get(id);

    if (timer) {
      window.clearTimeout(timer);
      timers.current.delete(id);
    }

    setToasts((current) =>
      current.filter((toast) => toast.id !== id)
    );
  }

  return (
    <div
      className="hik-toast-viewport"
      aria-label="Website notifications"
      aria-relevant="additions"
    >
      {toasts.map((toast) => {
        const config = toastConfig[toast.type];

        return (
          <article
            key={toast.id}
            className={`hik-toast hik-toast-${toast.type}`}
            role={toast.type === "error" ? "alert" : "status"}
            aria-live={toast.type === "error" ? "assertive" : "polite"}
            style={{
              "--toast-duration": `${toast.duration}ms`,
            }}
          >
            <div className="hik-toast-icon-wrap" aria-hidden="true">
              <span className="hik-toast-icon">
                {config.icon}
              </span>
            </div>

            <div className="hik-toast-content">
              <strong className="hik-toast-title">
                {toast.title}
              </strong>

              <p className="hik-toast-message">
                {toast.message}
              </p>
            </div>

            <button
              type="button"
              className="hik-toast-close"
              onClick={() => dismiss(toast.id)}
              aria-label="Dismiss notification"
            >
              ×
            </button>

            <span className="hik-toast-progress" />
          </article>
        );
      })}
    </div>
  );
}
