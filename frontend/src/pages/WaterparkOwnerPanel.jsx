import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import "./WaterparkOwnerPanel.css";

function listData(value) {
  if (Array.isArray(value)) return value;
  if (Array.isArray(value?.results)) return value.results;
  if (Array.isArray(value?.data)) return value.data;
  return [];
}

function money(value) {
  return Number(value || 0).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
  });
}

function dateLabel(value) {
  if (!value) return "—";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN");
}

export default function WaterparkOwnerPanel() {
  const [authorized, setAuthorized] = useState(false);
  const [accessDenied, setAccessDenied] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [bookings, setBookings] = useState([]);
  const [packages, setPackages] = useState([]);
  const [slots, setSlots] = useState([]);
  const [images, setImages] = useState([]);

  const [settings, setSettings] = useState({
    booking_enabled: false,
    age_restrictions: "",
    visitor_instructions: "",
    pending_request_expiry_hours: "",
  });

  const [priceDrafts, setPriceDrafts] = useState({});
  const [newSlot, setNewSlot] = useState({
    date: "",
    start_time: "09:00",
    end_time: "13:00",
    max_people: "50",
    max_groups: "10",
    is_active: true,
  });
  const [editingSlot, setEditingSlot] = useState(null);

  const [imageFile, setImageFile] = useState(null);
  const [imageCaption, setImageCaption] = useState("");
  const [imageAlt, setImageAlt] = useState("");
  const [imageSaving, setImageSaving] = useState(false);

  async function loadPanel() {
    setError("");
    setMessage("");

    try {
      const [
        bookingData,
        packageData,
        slotData,
        settingsData,
        imageData,
      ] = await Promise.all([
        api.getOwnerWaterparkBookings(),
        api.getOwnerWaterparkPackages(),
        api.getOwnerWaterparkSlots(),
        api.getOwnerWaterparkSettings(),
        api.getOwnerWaterparkImages(),
      ]);

      setBookings(listData(bookingData));
      setPackages(listData(packageData));
      setSlots(listData(slotData));
      setImages(listData(imageData));

      if (settingsData) {
        setSettings({
          booking_enabled: Boolean(settingsData.booking_enabled),
          age_restrictions: settingsData.age_restrictions || "",
          visitor_instructions: settingsData.visitor_instructions || "",
          pending_request_expiry_hours:
            settingsData.pending_request_expiry_hours ?? "",
        });
      }

      setAuthorized(true);
    } catch (err) {
      const text = String(err.message || "").toLowerCase();

      if (
        text.includes("permission") ||
        text.includes("not allowed") ||
        text.includes("administrator") ||
        text.includes("only the konkan kinara")
      ) {
        setAccessDenied(true);
      } else {
        setError(err.message || "Unable to load Waterpark management.");
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadPanel();
  }, []);

  async function performAction(action, successMessage) {
    setSaving(true);
    setError("");
    setMessage("");

    try {
      await action();
      await loadPanel();
      setMessage(successMessage);
    } catch (err) {
      setError(err.message || "The action could not be completed.");
    } finally {
      setSaving(false);
    }
  }

  async function decideBooking(id, decision) {
    const confirmed = window.confirm(
      decision === "approve"
        ? "Approve this Waterpark booking request? The customer will then need to complete payment."
        : "Reject this Waterpark booking request?"
    );

    if (!confirmed) return;

    await performAction(
      () => api.decideOwnerWaterparkBooking(id, decision),
      decision === "approve"
        ? "Booking approved. Payment is now awaited."
        : "Booking rejected."
    );
  }

  async function savePackagePrice(id) {
    const value = priceDrafts[id];

    if (value === undefined || value === "" || Number(value) < 0) {
      setError("Enter a valid package price.");
      return;
    }

    await performAction(
      () => api.updateOwnerWaterparkPackage(id, {
        price_per_person: Number(value),
      }),
      "Package price updated."
    );
  }

  async function createSlot(event) {
    event.preventDefault();

    await performAction(
      () => api.createOwnerWaterparkSlot({
        ...newSlot,
        max_people: Number(newSlot.max_people),
        max_groups: Number(newSlot.max_groups),
      }),
      "New Waterpark time slot created."
    );

    setNewSlot({
      date: "",
      start_time: "09:00",
      end_time: "13:00",
      max_people: "50",
      max_groups: "10",
      is_active: true,
    });
  }

  async function saveSlot(event) {
    event.preventDefault();
    if (!editingSlot) return;

    await performAction(
      () => api.updateOwnerWaterparkSlot(editingSlot.id, {
        date: editingSlot.date,
        start_time: editingSlot.start_time,
        end_time: editingSlot.end_time,
        max_people: Number(editingSlot.max_people),
        max_groups: Number(editingSlot.max_groups),
        is_active: Boolean(editingSlot.is_active),
      }),
      "Time slot updated."
    );

    setEditingSlot(null);
  }

  async function saveSettings(event) {
    event.preventDefault();

    const expiry = settings.pending_request_expiry_hours;

    await performAction(
      () => api.updateOwnerWaterparkSettings({
        booking_enabled: settings.booking_enabled,
        age_restrictions: settings.age_restrictions,
        visitor_instructions: settings.visitor_instructions,
        pending_request_expiry_hours:
          expiry === "" ? null : Number(expiry),
      }),
      "Waterpark settings saved."
    );
  }

  async function uploadImage(event) {
    event.preventDefault();

    if (!imageFile) {
      setError("Select an image from your device first.");
      return;
    }

    const formData = new FormData();
    formData.append("image", imageFile);
    formData.append("caption", imageCaption);
    formData.append("alt_text", imageAlt);

    setImageSaving(true);
    setError("");
    setMessage("");

    try {
      await api.uploadWaterparkImage(formData);
      setImageFile(null);
      setImageCaption("");
      setImageAlt("");
      event.target.reset();
      await loadPanel();
      setMessage("Waterpark image uploaded successfully.");
    } catch (err) {
      setError(err.message || "Image upload failed.");
    } finally {
      setImageSaving(false);
    }
  }

  async function updateImage(image, changes) {
    await performAction(
      () => api.updateWaterparkImage(image.id, changes),
      "Image details updated."
    );
  }

  async function deleteImage(image) {
    if (!window.confirm("Delete this Waterpark image permanently?")) return;

    await performAction(
      () => api.deleteWaterparkImage(image.id),
      "Image deleted."
    );
  }

  if (loading || accessDenied || !authorized) {
    return null;
  }

  return (
    <section className="wpo-panel">
      <div className="wpo-heading">
        <div>
          <span className="wpo-eyebrow">KONKAN KINARA MANAGEMENT</span>
          <h2>Waterpark Control Centre</h2>
          <p>Manage bookings, visitor capacity, packages, operating slots and photographs.</p>
        </div>
        <button type="button" onClick={loadPanel} disabled={saving}>
          Refresh
        </button>
      </div>

      {error && <div className="wpo-alert wpo-error" role="alert">{error}</div>}
      {message && <div className="wpo-alert wpo-success" role="status">{message}</div>}

      <div className="wpo-stats">
        <article><strong>{bookings.length}</strong><span>Total requests</span></article>
        <article><strong>{bookings.filter(x => x.status === "pending").length}</strong><span>Pending review</span></article>
        <article><strong>{packages.length}</strong><span>Packages</span></article>
        <article><strong>{slots.length}</strong><span>Time slots</span></article>
      </div>

      <section className="wpo-section">
        <div className="wpo-section-title">
          <div><span>01 / RESERVATIONS</span><h3>Booking requests</h3></div>
        </div>

        {bookings.length === 0 ? (
          <p className="wpo-empty">No Waterpark booking requests yet.</p>
        ) : (
          <div className="wpo-list">
            {bookings.map(booking => (
              <article className="wpo-card" key={booking.id}>
                <div className="wpo-card-top">
                  <div>
                    <strong>{booking.customer_name || "Customer"}</strong>
                    <small>Reference: {booking.reference || booking.id}</small>
                  </div>
                  <span className={`wpo-status ${booking.status || ""}`}>
                    {String(booking.status || "unknown").replaceAll("_", " ")}
                  </span>
                </div>
                <p>
                  {booking.package_name || "Waterpark package"} · {booking.ticket_count || 0} ticket(s)
                </p>
                <p>
                  {dateLabel(booking.slot_date)} · {booking.slot_start_time || "—"} – {booking.slot_end_time || "—"}
                </p>
                <strong>₹{money(booking.total_amount)}</strong>
                {booking.decision_note && <p>{booking.decision_note}</p>}

                {booking.status === "pending" && (
                  <div className="wpo-actions">
                    <button
                      type="button"
                      onClick={() => decideBooking(booking.id, "approve")}
                      disabled={saving}
                    >Approve</button>
                    <button
                      type="button"
                      className="wpo-danger"
                      onClick={() => decideBooking(booking.id, "reject")}
                      disabled={saving}
                    >Reject</button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="wpo-section">
        <div className="wpo-section-title">
          <div><span>02 / PRICING</span><h3>Waterpark packages</h3></div>
        </div>
        <p className="wpo-help">
          You can update prices and availability here. Package names and descriptions are currently managed through the existing backend.
        </p>

        <div className="wpo-list">
          {packages.map(item => (
            <article className="wpo-card" key={item.id}>
              <div className="wpo-card-top">
                <strong>{item.name}</strong>
                <span className={`wpo-status ${item.is_active ? "active" : "inactive"}`}>
                  {item.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <label>
                Price per person (₹)
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={priceDrafts[item.id] ?? item.price_per_person ?? ""}
                  onChange={event => setPriceDrafts(current => ({
                    ...current,
                    [item.id]: event.target.value,
                  }))}
                />
              </label>
              <button
                type="button"
                onClick={() => savePackagePrice(item.id)}
                disabled={saving}
              >Save price</button>
            </article>
          ))}
        </div>
      </section>

      <section className="wpo-section">
        <div className="wpo-section-title">
          <div><span>03 / CAPACITY</span><h3>Time slots</h3></div>
        </div>

        <form className="wpo-form" onSubmit={createSlot}>
          <h4>Create a time slot</h4>
          <div className="wpo-form-grid">
            <label>Date<input type="date" min={new Date().toISOString().slice(0, 10)} required value={newSlot.date} onChange={e => setNewSlot({...newSlot, date:e.target.value})}/></label>
            <label>Start time<input type="time" required value={newSlot.start_time} onChange={e => setNewSlot({...newSlot, start_time:e.target.value})}/></label>
            <label>End time<input type="time" required value={newSlot.end_time} onChange={e => setNewSlot({...newSlot, end_time:e.target.value})}/></label>
            <label>Maximum people<input type="number" min="1" required value={newSlot.max_people} onChange={e => setNewSlot({...newSlot, max_people:e.target.value})}/></label>
            <label>Maximum groups<input type="number" min="1" required value={newSlot.max_groups} onChange={e => setNewSlot({...newSlot, max_groups:e.target.value})}/></label>
          </div>
          <button type="submit" disabled={saving}>Create slot</button>
        </form>

        <div className="wpo-list">
          {slots.map(slot => (
            <article className="wpo-card" key={slot.id}>
              {editingSlot?.id === slot.id ? (
                <form onSubmit={saveSlot} className="wpo-form">
                  <h4>Edit time slot</h4>
                  <div className="wpo-form-grid">
                    <label>Date<input type="date" required value={editingSlot.date} onChange={e => setEditingSlot({...editingSlot,date:e.target.value})}/></label>
                    <label>Start<input type="time" required value={editingSlot.start_time?.slice(0,5)} onChange={e => setEditingSlot({...editingSlot,start_time:e.target.value})}/></label>
                    <label>End<input type="time" required value={editingSlot.end_time?.slice(0,5)} onChange={e => setEditingSlot({...editingSlot,end_time:e.target.value})}/></label>
                    <label>Maximum people<input type="number" min="1" required value={editingSlot.max_people} onChange={e => setEditingSlot({...editingSlot,max_people:e.target.value})}/></label>
                    <label>Maximum groups<input type="number" min="1" required value={editingSlot.max_groups} onChange={e => setEditingSlot({...editingSlot,max_groups:e.target.value})}/></label>
                    <label className="wpo-check"><input type="checkbox" checked={Boolean(editingSlot.is_active)} onChange={e => setEditingSlot({...editingSlot,is_active:e.target.checked})}/> Active</label>
                  </div>
                  <div className="wpo-actions">
                    <button type="submit" disabled={saving}>Save changes</button>
                    <button type="button" className="wpo-secondary" onClick={() => setEditingSlot(null)}>Cancel</button>
                  </div>
                </form>
              ) : (
                <>
                  <div className="wpo-card-top">
                    <strong>{dateLabel(slot.date)}</strong>
                    <span className={`wpo-status ${slot.is_active ? "active" : "inactive"}`}>
                      {slot.is_active ? "Active" : "Inactive"}
                    </span>
                  </div>
                  <p>{slot.start_time} – {slot.end_time}</p>
                  <p>Capacity: {slot.max_people} people · {slot.max_groups} groups</p>
                  <button type="button" className="wpo-secondary" onClick={() => setEditingSlot({...slot})}>Edit slot</button>
                </>
              )}
            </article>
          ))}
        </div>
      </section>

      <section className="wpo-section">
        <div className="wpo-section-title">
          <div><span>04 / VISITOR INFORMATION</span><h3>Waterpark settings</h3></div>
        </div>

        <form className="wpo-form" onSubmit={saveSettings}>
          <label className="wpo-check">
            <input
              type="checkbox"
              checked={settings.booking_enabled}
              onChange={e => setSettings({...settings,booking_enabled:e.target.checked})}
            />
            Enable customer bookings
          </label>
          <label>Age restrictions<textarea rows="3" value={settings.age_restrictions} onChange={e => setSettings({...settings,age_restrictions:e.target.value})}/></label>
          <label>Visitor instructions<textarea rows="4" value={settings.visitor_instructions} onChange={e => setSettings({...settings,visitor_instructions:e.target.value})}/></label>
          <label>Pending request expiry (hours)
            <input
              type="number"
              min="1"
              value={settings.pending_request_expiry_hours}
              placeholder="Leave empty for no expiry"
              onChange={e => setSettings({...settings,pending_request_expiry_hours:e.target.value})}
            />
          </label>
          <button type="submit" disabled={saving}>Save Waterpark settings</button>
        </form>
      </section>

      <section className="wpo-section">
        <div className="wpo-section-title">
          <div><span>05 / PHOTOGRAPHS</span><h3>Waterpark gallery</h3></div>
        </div>

        <form className="wpo-form" onSubmit={uploadImage}>
          <h4>Upload from your device</h4>
          <p className="wpo-help">Choose a JPEG, PNG or WEBP image. The backend validates the image and uploads it to Cloudinary.</p>
          <label>Choose photo<input type="file" accept="image/jpeg,image/png,image/webp" required onChange={e => setImageFile(e.target.files?.[0] || null)}/></label>
          <label>Photo caption<input value={imageCaption} maxLength="255" onChange={e => setImageCaption(e.target.value)} placeholder="Describe this photograph"/></label>
          <label>Alternative text<input value={imageAlt} maxLength="255" onChange={e => setImageAlt(e.target.value)} placeholder="Short image description"/></label>
          <button type="submit" disabled={imageSaving}>{imageSaving ? "Uploading..." : "Upload photograph"}</button>
        </form>

        {images.length === 0 ? (
          <p className="wpo-empty">No Waterpark photographs uploaded yet.</p>
        ) : (
          <div className="wpo-image-grid">
            {images.map(image => (
              <article className="wpo-image-card" key={image.id}>
                <img src={image.image_url} alt={image.alt_text || image.caption || "Waterpark photograph"}/>
                <div>
                  <strong>{image.caption || "Waterpark photograph"}</strong>
                  <label className="wpo-check">
                    <input type="checkbox" checked={Boolean(image.is_active)} onChange={e => updateImage(image,{is_active:e.target.checked})}/>
                    Show on public page
                  </label>
                  <button type="button" className="wpo-danger" onClick={() => deleteImage(image)}>Delete photograph</button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </section>
  );
}
