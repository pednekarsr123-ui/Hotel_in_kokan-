import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { showToast } from "./ToastViewport";
import "./NotificationCenter.css";

export default function NotificationCenter() {
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [processing, setProcessing] = useState(false);
  const [clearingId, setClearingId] = useState(null);

  async function loadNotifications() {
    try {
      setError("");
      const data = await api.getNotifications();
      setNotifications(data.results || data);
    } catch (err) {
      setError(err.message || "Unable to load notifications.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadNotifications();
  }, []);

  async function markRead(id) {
    try {
      await api.markNotificationRead(id);

      setNotifications(current =>
        current.map(item =>
          item.id === id ? { ...item, is_read: true } : item
        )
      );

      showToast("Notification marked as read.", "success", {
        title: "Updated",
      });
    } catch (err) {
      showToast(
        err.message || "Unable to update notification.",
        "error",
        { title: "Update failed", duration: 7000 }
      );
    }
  }

  async function clearNotification(id) {
    setClearingId(id);
    setError("");

    try {
      await api.hideDashboardRecord("notification", id);
      setNotifications(current => current.filter(item => item.id !== id));

      showToast("Notification cleared from your dashboard.", "success", {
        title: "Notification cleared",
      });
    } catch (err) {
      showToast(
        err.message || "Unable to clear notification.",
        "error",
        { title: "Unable to clear notification", duration: 7000 }
      );
    } finally {
      setClearingId(null);
    }
  }

  async function markAllRead() {
    setProcessing(true);
    setError("");

    try {
      await api.markAllNotificationsRead();

      setNotifications(current =>
        current.map(item => ({ ...item, is_read: true }))
      );

      showToast("All notifications have been marked as read.", "success", {
        title: "All caught up",
      });
    } catch (err) {
      showToast(
        err.message || "Unable to update notifications.",
        "error",
        { title: "Update failed", duration: 7000 }
      );
    } finally {
      setProcessing(false);
    }
  }

  const unreadCount = notifications.filter(
    item => !item.is_read
  ).length;

  return (
    <section className="notification-center">
      <div className="notification-heading">
        <div>
          <p className="notification-eyebrow">UPDATES</p>
          <h2>Notifications</h2>
          <span>{unreadCount} unread notification(s)</span>
        </div>

        <div className="notification-controls">
          <button onClick={loadNotifications}>
            Refresh
          </button>

          {unreadCount > 0 && (
            <button
              onClick={markAllRead}
              disabled={processing}
            >
              {processing ? "Updating..." : "Mark all read"}
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="notification-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <p className="notification-empty">
          Loading notifications...
        </p>
      ) : notifications.length === 0 ? (
        <div className="notification-empty">
          No notifications yet.
        </div>
      ) : (
        <div className="notification-list">
          {notifications.map(item => (
            <article
              key={item.id}
              className={`notification-item ${item.is_read ? "read" : "unread"}`}
            >
              <div className="notification-item-content">
                <div className="notification-item-title">
                  <h3>{item.title}</h3>

                  {!item.is_read && (
                    <span className="notification-new">
                      NEW
                    </span>
                  )}
                </div>

                <p>{item.message}</p>

                <div className="notification-meta">
                  <span>{item.hotel_name}</span>
                  <span>Booking #{item.booking_id}</span>
                  <span>
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                </div>
              </div>

              <div className="notification-item-actions">
                {!item.is_read && (
                  <button
                    className="notification-read-button"
                    onClick={() => markRead(item.id)}
                  >
                    Mark read
                  </button>
                )}

                <button
                  className="notification-read-button notification-clear-button"
                  onClick={() => clearNotification(item.id)}
                  disabled={clearingId === item.id}
                >
                  {clearingId === item.id ? "Clearing..." : "Clear"}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
