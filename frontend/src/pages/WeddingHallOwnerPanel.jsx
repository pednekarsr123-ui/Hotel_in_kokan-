import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import "./WeddingHallOwnerPanel.css";

const blankDecoration = { name: "", description: "", price: "" };
const blankShoot = { title: "", description: "", video_url: "", price: "" };
const blankSlot = { date: "", start_time: "09:00", end_time: "18:00", notes: "" };

function money(value) {
  if (value === null || value === undefined || value === "") return "Price not set";
  return `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

function displayDate(value) {
  if (!value) return "—";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric", month: "short", year: "numeric",
  });
}

function isPermissionError(error) {
  const message = String(error?.message || "").toLowerCase();
  return message.includes("permission") || message.includes("not allowed") ||
    message.includes("only the rajgad") || message.includes("forbidden") ||
    message.includes("403");
}

export default function WeddingHallOwnerPanel() {
  const [hall, setHall] = useState(null);
  const [slots, setSlots] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [accessDenied, setAccessDenied] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [decoration, setDecoration] = useState(blankDecoration);
  const [editingDecorationId, setEditingDecorationId] = useState(null);
  const [shoot, setShoot] = useState(blankShoot);
  const [editingShootId, setEditingShootId] = useState(null);
  const [slot, setSlot] = useState(blankSlot);
  const [imageFile, setImageFile] = useState(null);
  const [imageCaption, setImageCaption] = useState("");

  async function loadPanel(showLoading = false) {
    if (showLoading) setLoading(true);
    setError("");
    try {
      const data = await api.getOwnerWeddingHall();
      setHall(data);
      setSlots(Array.isArray(data.slots) ? data.slots : []);
      setBookings(Array.isArray(data.bookings) ? data.bookings : []);
      setAccessDenied(false);
    } catch (err) {
      if (isPermissionError(err)) setAccessDenied(true);
      else setError(err.message || "Unable to load Rajgad wedding hall management.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadPanel(true); }, []);

  async function performAction(action, successText) {
    setSaving(true);
    setError("");
    setMessage("");
    try {
      await action();
      await loadPanel(false);
      setMessage(successText);
    } catch (err) {
      setError(err.message || "The action could not be completed.");
    } finally {
      setSaving(false);
    }
  }

  async function saveHall(event) {
    event.preventDefault();
    const amenities = Array.isArray(hall.amenities)
      ? hall.amenities
      : String(hall.amenities || "").split(",").map((item) => item.trim()).filter(Boolean);
    await performAction(() => api.updateOwnerWeddingHall({
      title: hall.title,
      description: hall.description,
      address: hall.address,
      guest_capacity: hall.guest_capacity || null,
      rental_price: hall.rental_price === "" ? null : hall.rental_price,
      amenities,
      wedding_shoot_video_url: hall.wedding_shoot_video_url || "",
      is_published: Boolean(hall.is_published),
    }), "Wedding hall details saved.");
  }

  async function uploadImage(event) {
    event.preventDefault();
    if (!imageFile) {
      setError("Choose a JPG, PNG or WebP photo first.");
      return;
    }
    if (imageFile.size > 10 * 1024 * 1024) {
      setError("The photo must be 10 MB or smaller.");
      return;
    }
    const body = new FormData();
    body.append("image", imageFile);
    body.append("caption", imageCaption);
    await performAction(() => api.uploadWeddingHallImage(body), "Gallery photo uploaded.");
    setImageFile(null);
    setImageCaption("");
    event.currentTarget?.reset?.();
  }

  async function deleteImage(image) {
    if (!window.confirm("Remove this photo from the wedding hall gallery?")) return;
    await performAction(() => api.deleteWeddingHallImage(image.id), "Gallery photo removed.");
  }

  async function saveDecoration(event) {
    event.preventDefault();
    const data = { ...decoration, price: decoration.price === "" ? null : decoration.price };
    await performAction(
      () => editingDecorationId
        ? api.updateWeddingHallItem("decorations", editingDecorationId, data)
        : api.createWeddingHallItem("decorations", data),
      editingDecorationId ? "Decoration package updated." : "Decoration package added."
    );
    setDecoration(blankDecoration);
    setEditingDecorationId(null);
  }

  function beginEditDecoration(item) {
    setEditingDecorationId(item.id);
    setDecoration({ name: item.name || "", description: item.description || "", price: item.price ?? "" });
  }

  async function deleteDecoration(item) {
    if (!window.confirm(`Delete decoration package “${item.name}”?`)) return;
    await performAction(() => api.deleteWeddingHallItem("decorations", item.id), "Decoration package deleted.");
  }

  async function toggleDecoration(item) {
    await performAction(
      () => api.updateWeddingHallItem("decorations", item.id, { is_active: !item.is_active }),
      item.is_active ? "Decoration package hidden from customers." : "Decoration package activated."
    );
  }

  async function saveShoot(event) {
    event.preventDefault();
    const data = { ...shoot, price: shoot.price === "" ? null : shoot.price };
    await performAction(
      () => editingShootId
        ? api.updateWeddingHallItem("shoot-services", editingShootId, data)
        : api.createWeddingHallItem("shoot-services", data),
      editingShootId ? "Wedding shoot service updated." : "Wedding shoot service added."
    );
    setShoot(blankShoot);
    setEditingShootId(null);
  }

  function beginEditShoot(item) {
    setEditingShootId(item.id);
    setShoot({ title: item.title || "", description: item.description || "", video_url: item.video_url || "", price: item.price ?? "" });
  }

  async function deleteShoot(item) {
    if (!window.confirm(`Delete wedding shoot service “${item.title}”?`)) return;
    await performAction(() => api.deleteWeddingHallItem("shoot-services", item.id), "Wedding shoot service deleted.");
  }

  async function toggleShoot(item) {
    await performAction(
      () => api.updateWeddingHallItem("shoot-services", item.id, { is_active: !item.is_active }),
      item.is_active ? "Wedding shoot service hidden from customers." : "Wedding shoot service activated."
    );
  }

  async function createSlot(event) {
    event.preventDefault();
    await performAction(() => api.createWeddingHallItem("slots", slot), "Availability added.");
    setSlot(blankSlot);
  }

  async function toggleSlot(item) {
    await performAction(
      () => api.updateWeddingHallItem("slots", item.id, { is_available: !item.is_available }),
      item.is_available ? "Availability disabled." : "Availability enabled."
    );
  }

  async function deleteSlot(item) {
    if (!window.confirm(`Delete the availability on ${displayDate(item.date)}?`)) return;
    await performAction(() => api.deleteWeddingHallItem("slots", item.id), "Availability slot deleted.");
  }

  async function decideBooking(item, decision) {
    const label = decision === "approve" ? "approve" : "reject";
    if (!window.confirm(`${label === "approve" ? "Approve" : "Reject"} this wedding hall request?`)) return;
    await performAction(() => api.decideWeddingHallBooking(item.id, decision),
      decision === "approve" ? "Wedding hall request approved." : "Wedding hall request rejected.");
  }

  return (
    <section className="wh-owner-panel" aria-labelledby="wh-owner-panel-title">
      <div className="wh-owner-panel-heading">
        <div>
          <span className="wh-owner-panel-eyebrow">RAJGAD RESORT · OWNER TOOLS</span>
          <h2 id="wh-owner-panel-title">Wedding Hall Management</h2>
          <p>Manage the Mangal Karyalay listing, gallery, decoration packages, shoot services, availability and customer requests.</p>
        </div>
        <button type="button" className="wh-owner-refresh" onClick={() => loadPanel(true)} disabled={loading || saving}>Refresh</button>
      </div>

      {loading && <p className="wh-owner-state">Loading wedding hall management…</p>}
      {accessDenied && !loading && <div className="wh-owner-alert error">This management panel is available only to the Rajgad Resort owner or a site administrator.</div>}
      {error && <div className="wh-owner-alert error" role="alert">{error}</div>}
      {message && <div className="wh-owner-alert success" role="status">{message}</div>}

      {!loading && !accessDenied && hall && <div className="wh-owner-content">
        <form className="wh-owner-card" onSubmit={saveHall}>
          <div className="wh-owner-card-title"><h3>Hall information</h3><span>{hall.is_published ? "Published" : "Unpublished"}</span></div>
          <label>Hall name<input required maxLength="180" value={hall.title || ""} onChange={(e) => setHall({ ...hall, title: e.target.value })}/></label>
          <label>Description<textarea rows="4" value={hall.description || ""} onChange={(e) => setHall({ ...hall, description: e.target.value })}/></label>
          <label>Address<input maxLength="255" value={hall.address || ""} onChange={(e) => setHall({ ...hall, address: e.target.value })}/></label>
          <div className="wh-owner-fields-two">
            <label>Maximum guest capacity<input type="number" min="1" step="1" value={hall.guest_capacity ?? ""} onChange={(e) => setHall({ ...hall, guest_capacity: e.target.value })}/></label>
            <label>Hall rental price (INR)<input type="number" min="0" step="0.01" value={hall.rental_price ?? ""} onChange={(e) => setHall({ ...hall, rental_price: e.target.value })}/></label>
          </div>
          <label>Amenities (separate with commas)<input value={Array.isArray(hall.amenities) ? hall.amenities.join(", ") : hall.amenities || ""} onChange={(e) => setHall({ ...hall, amenities: e.target.value })}/></label>
          <label>Wedding-shoot video URL<input type="url" value={hall.wedding_shoot_video_url || ""} onChange={(e) => setHall({ ...hall, wedding_shoot_video_url: e.target.value })} placeholder="https://…"/></label>
          <label className="wh-owner-publish"><input type="checkbox" checked={Boolean(hall.is_published)} onChange={(e) => setHall({ ...hall, is_published: e.target.checked })}/> Publish the hall listing for customers</label>
          <button type="submit" disabled={saving}>{saving ? "Saving…" : "Save hall information"}</button>
          <small>Leave price or capacity blank until the owner confirms the correct details. Publishing makes the listing visible to customers.</small>
        </form>

        <div className="wh-owner-card">
          <h3>Hall gallery</h3>
          <form onSubmit={uploadImage} className="wh-owner-subform">
            <label>Select photo<input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setImageFile(e.target.files?.[0] || null)}/></label>
            <label>Photo caption<input maxLength="255" value={imageCaption} onChange={(e) => setImageCaption(e.target.value)} placeholder="Example: Main hall interior"/></label>
            <button type="submit" disabled={saving || !imageFile}>Upload photo</button>
            <small>JPG, PNG or WebP; maximum 10 MB. Images are optimized by the image service.</small>
          </form>
          <div className="wh-owner-item-list">
            {(hall.images || []).length === 0 && <p>No hall photos uploaded yet.</p>}
            {(hall.images || []).map((item) => <div className="wh-owner-item" key={item.id}>
              <div className="wh-owner-image-preview">{item.image_url && <img src={item.image_url} alt={item.alt_text || item.caption || "Wedding hall"}/>}</div>
              <span>{item.caption || item.alt_text || `Hall photo #${item.id}`}</span>
              <button type="button" className="wh-owner-danger" onClick={() => deleteImage(item)} disabled={saving}>Delete</button>
            </div>)}
          </div>
        </div>

        <div className="wh-owner-card">
          <h3>{editingDecorationId ? "Edit decoration package" : "Add decoration package"}</h3>
          <form className="wh-owner-subform" onSubmit={saveDecoration}>
            <label>Package name<input required maxLength="150" value={decoration.name} onChange={(e) => setDecoration({ ...decoration, name: e.target.value })}/></label>
            <label>Description<textarea rows="3" value={decoration.description} onChange={(e) => setDecoration({ ...decoration, description: e.target.value })}/></label>
            <label>Price in INR (optional)<input type="number" min="0" step="0.01" value={decoration.price} onChange={(e) => setDecoration({ ...decoration, price: e.target.value })}/></label>
            <div className="wh-owner-actions"><button type="submit" disabled={saving}>{editingDecorationId ? "Save changes" : "Add package"}</button>{editingDecorationId && <button type="button" className="wh-owner-muted" onClick={() => { setEditingDecorationId(null); setDecoration(blankDecoration); }}>Cancel edit</button>}</div>
          </form>
          <div className="wh-owner-item-list">
            {(hall.decoration_packages || []).length === 0 && <p>No decoration packages added yet.</p>}
            {(hall.decoration_packages || []).map((item) => <div className="wh-owner-item" key={item.id}><div><strong>{item.name}</strong><small>{money(item.price)} · {item.is_active ? "Active" : "Inactive"}</small><p>{item.description}</p></div><div className="wh-owner-actions"><button type="button" className="wh-owner-muted" onClick={() => beginEditDecoration(item)}>Edit</button><button type="button" className="wh-owner-muted" onClick={() => toggleDecoration(item)} disabled={saving}>{item.is_active ? "Hide" : "Activate"}</button><button type="button" className="wh-owner-danger" onClick={() => deleteDecoration(item)} disabled={saving}>Delete</button></div></div>)}
          </div>
        </div>

        <div className="wh-owner-card">
          <h3>{editingShootId ? "Edit wedding shoot service" : "Add wedding shoot service"}</h3>
          <form className="wh-owner-subform" onSubmit={saveShoot}>
            <label>Service title<input required maxLength="150" value={shoot.title} onChange={(e) => setShoot({ ...shoot, title: e.target.value })}/></label>
            <label>Description<textarea rows="3" value={shoot.description} onChange={(e) => setShoot({ ...shoot, description: e.target.value })}/></label>
            <label>Video URL (optional)<input type="url" value={shoot.video_url} onChange={(e) => setShoot({ ...shoot, video_url: e.target.value })} placeholder="https://…"/></label>
            <label>Price in INR (optional)<input type="number" min="0" step="0.01" value={shoot.price} onChange={(e) => setShoot({ ...shoot, price: e.target.value })}/></label>
            <div className="wh-owner-actions"><button type="submit" disabled={saving}>{editingShootId ? "Save changes" : "Add service"}</button>{editingShootId && <button type="button" className="wh-owner-muted" onClick={() => { setEditingShootId(null); setShoot(blankShoot); }}>Cancel edit</button>}</div>
          </form>
          <div className="wh-owner-item-list">
            {(hall.shoot_services || []).length === 0 && <p>No wedding-shoot services added yet.</p>}
            {(hall.shoot_services || []).map((item) => <div className="wh-owner-item" key={item.id}><div><strong>{item.title}</strong><small>{money(item.price)} · {item.is_active ? "Active" : "Inactive"}</small><p>{item.description}</p>{item.video_url && <a href={item.video_url} target="_blank" rel="noreferrer">Open video</a>}</div><div className="wh-owner-actions"><button type="button" className="wh-owner-muted" onClick={() => beginEditShoot(item)}>Edit</button><button type="button" className="wh-owner-muted" onClick={() => toggleShoot(item)} disabled={saving}>{item.is_active ? "Hide" : "Activate"}</button><button type="button" className="wh-owner-danger" onClick={() => deleteShoot(item)} disabled={saving}>Delete</button></div></div>)}
          </div>
        </div>

        <div className="wh-owner-card">
          <h3>Add hall availability</h3>
          <form className="wh-owner-subform" onSubmit={createSlot}>
            <label>Date<input type="date" required min={new Date().toISOString().slice(0, 10)} value={slot.date} onChange={(e) => setSlot({ ...slot, date: e.target.value })}/></label>
            <div className="wh-owner-fields-two"><label>Start time<input type="time" required value={slot.start_time} onChange={(e) => setSlot({ ...slot, start_time: e.target.value })}/></label><label>End time<input type="time" required value={slot.end_time} onChange={(e) => setSlot({ ...slot, end_time: e.target.value })}/></label></div>
            <label>Notes (optional)<input maxLength="255" value={slot.notes} onChange={(e) => setSlot({ ...slot, notes: e.target.value })}/></label>
            <button type="submit" disabled={saving}>Add availability</button>
          </form>
          <div className="wh-owner-item-list">
            {slots.length === 0 && <p>No availability dates added yet.</p>}
            {slots.map((item) => <div className="wh-owner-item" key={item.id}><div><strong>{displayDate(item.date)}</strong><small>{item.start_time}–{item.end_time} · {item.is_booked ? "Has a booking request" : item.is_available ? "Available" : "Unavailable"}</small>{item.notes && <p>{item.notes}</p>}</div><div className="wh-owner-actions"><button type="button" className="wh-owner-muted" onClick={() => toggleSlot(item)} disabled={saving || item.is_booked}>{item.is_available ? "Disable" : "Enable"}</button><button type="button" className="wh-owner-danger" onClick={() => deleteSlot(item)} disabled={saving || item.is_booked}>Delete</button></div></div>)}
          </div>
        </div>

        <div className="wh-owner-card wh-owner-bookings">
          <h3>Customer booking requests</h3>
          {bookings.length === 0 && <p>No wedding hall booking requests received yet.</p>}
          {bookings.map((item) => <article className="wh-owner-booking" key={item.id}>
            <div><strong>{item.event_type} · Request #{item.id}</strong><small>{item.customer_email || "Customer email unavailable"} · {item.expected_guests} guests</small><small>{displayDate(item.slot_details?.date)} · {item.slot_details?.start_time || ""}–{item.slot_details?.end_time || ""}</small><span className={`wh-owner-status ${item.status}`}>{String(item.status || "").replaceAll("_", " ")}</span>{item.customer_notes && <p>{item.customer_notes}</p>}</div>
            {item.status === "pending" && <div className="wh-owner-actions"><button type="button" onClick={() => decideBooking(item, "approve")} disabled={saving}>Approve</button><button type="button" className="wh-owner-danger" onClick={() => decideBooking(item, "reject")} disabled={saving}>Reject</button></div>}
          </article>)}
          <small>Approving a request records the hall booking decision only. No hall payment is enabled until the owner confirms the booking and payment policy.</small>
        </div>
      </div>}
    </section>
  );
}
