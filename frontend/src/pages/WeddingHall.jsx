import React, { useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import "./WeddingHall.css";

const emptyHall = { title: "Mangal Karyalay", description: "", address: "", guest_capacity: "", rental_price: "", amenities: [], wedding_shoot_video_url: "", is_published: false };

export default function WeddingHall({ currentUser, authChecked }) {
  const [payload, setPayload] = useState(null);
  const [hall, setHall] = useState(emptyHall);
  const [slots, setSlots] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [myBookings, setMyBookings] = useState([]);
  const [ownerMode, setOwnerMode] = useState(false);
  const [ownerAllowed, setOwnerAllowed] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [selectedSlot, setSelectedSlot] = useState("");
  const [eventType, setEventType] = useState("Wedding");
  const [guests, setGuests] = useState(100);
  const [notes, setNotes] = useState("");
  const [slotForm, setSlotForm] = useState({ date: "", start_time: "", end_time: "", notes: "" });
  const [decorationForm, setDecorationForm] = useState({ name: "", description: "", price: "" });
  const [shootForm, setShootForm] = useState({ title: "", description: "", video_url: "", price: "" });
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadCaption, setUploadCaption] = useState("");

  async function loadPublic() {
    try {
      const data = await api.getWeddingHall();
      setPayload(data);
      if (data?.hall) setHall(data.hall);
    } catch (e) { setError(e.message); }
  }

  async function loadOwner() {
    try {
      const data = await api.getOwnerWeddingHall();
      setOwnerAllowed(true);
      setHall(data);
      setSlots(data.slots || []);
      setBookings(data.bookings || []);
    } catch { setOwnerAllowed(false); }
  }

  useEffect(() => {
    loadPublic();
    if (currentUser) {
      api.getMyWeddingHallBookings().then(setMyBookings).catch(() => {});
      loadOwner();
    }
  }, [currentUser]);

  const availableSlots = useMemo(() => (payload?.hall?.slots || []).filter((s) => s.is_available && !s.is_booked), [payload]);

  async function submitBooking(e) {
    e.preventDefault(); setError(""); setMessage("");
    if (!currentUser) { window.location.hash = `login?next=${encodeURIComponent("#wedding-hall")}`; return; }
    try {
      await api.createWeddingHallBooking({ slot: Number(selectedSlot), event_type: eventType, expected_guests: Number(guests), customer_notes: notes });
      setMessage("Your hall booking request has been sent to the Rajgad Resort owner for review.");
      setSelectedSlot(""); setNotes("");
      setMyBookings(await api.getMyWeddingHallBookings());
      await loadPublic();
    } catch (e) { setError(e.message); }
  }

  async function saveHall(e) {
    e.preventDefault(); setError(""); setMessage("");
    try {
      const data = await api.updateOwnerWeddingHall({ ...hall, amenities: Array.isArray(hall.amenities) ? hall.amenities : String(hall.amenities || "").split(",").map(x => x.trim()).filter(Boolean), guest_capacity: hall.guest_capacity || null, rental_price: hall.rental_price || null });
      setHall(data); setMessage("Hall information saved."); await loadPublic();
    } catch (e) { setError(e.message); }
  }

  async function addSlot(e) {
    e.preventDefault(); setError("");
    try { await api.createWeddingHallItem("slots", slotForm); setSlotForm({ date: "", start_time: "", end_time: "", notes: "" }); await loadOwner(); await loadPublic(); setMessage("Availability slot added."); }
    catch (e) { setError(e.message); }
  }

  async function addDecoration(e) {
    e.preventDefault(); setError("");
    try { await api.createWeddingHallItem("decorations", { ...decorationForm, price: decorationForm.price || null }); setDecorationForm({ name: "", description: "", price: "" }); await loadOwner(); setMessage("Decoration option added."); }
    catch (e) { setError(e.message); }
  }

  async function addShootService(e) {
    e.preventDefault(); setError("");
    try { await api.createWeddingHallItem("shoot-services", { ...shootForm, price: shootForm.price || null }); setShootForm({ title: "", description: "", video_url: "", price: "" }); await loadOwner(); setMessage("Wedding-shoot service added."); }
    catch (e) { setError(e.message); }
  }

  async function editDecoration(item) {
    const name = window.prompt("Decoration package name", item.name);
    if (name === null) return;
    const price = window.prompt("Price in INR (leave blank if not set)", item.price ?? "");
    if (price === null) return;
    try { await api.updateWeddingHallItem("decorations", item.id, { name: name.trim(), price: price.trim() === "" ? null : price }); await loadOwner(); await loadPublic(); setMessage("Decoration option updated."); }
    catch (e) { setError(e.message); }
  }

  async function toggleSlot(slot) {
    try { await api.updateWeddingHallItem("slots", slot.id, { is_available: !slot.is_available }); await loadOwner(); await loadPublic(); }
    catch (e) { setError(e.message); }
  }

  async function removeItem(resource, id) {
    if (!window.confirm("Delete this item?")) return;
    try { await api.deleteWeddingHallItem(resource, id); await loadOwner(); await loadPublic(); setMessage("Item deleted."); }
    catch (e) { setError(e.message); }
  }

  async function removeImage(id) {
    if (!window.confirm("Delete this photo from the gallery?")) return;
    try { await api.deleteWeddingHallImage(id); await loadOwner(); await loadPublic(); setMessage("Photo deleted."); }
    catch (e) { setError(e.message); }
  }

  async function uploadImage(e) {
    e.preventDefault(); if (!uploadFile) return;
    const form = new FormData(); form.append("image", uploadFile); form.append("caption", uploadCaption);
    try { await api.uploadWeddingHallImage(form); setUploadFile(null); setUploadCaption(""); await loadOwner(); await loadPublic(); setMessage("Photo uploaded."); }
    catch (e) { setError(e.message); }
  }

  async function decide(id, decision) {
    try { await api.decideWeddingHallBooking(id, decision); await loadOwner(); await loadPublic(); setMessage(`Booking request ${decision === "approve" ? "approved" : "rejected"}.`); }
    catch (e) { setError(e.message); }
  }

  async function payHallBooking(booking) {
    setError(""); setMessage("");
    startHallPayment(
      booking,
      async (result) => {
        setMessage(result.detail || "Wedding hall payment verified.");
        try { setMyBookings(await api.getMyWeddingHallBookings()); } catch {}
        await loadPublic();
      },
      (paymentError) => setError(paymentError)
    );
  }

  return <main className="wedding-hall-page">
    <section className="wh-hero">
      <div><span className="wh-eyebrow">RAJGAD RESORT · CELEBRATIONS</span><h1>Make your moments <em>memorable.</em></h1><p>A dedicated venue for weddings, family celebrations and special gatherings in Konkan.</p></div>
      <div className="wh-hero-art"><span>✦</span><strong>Mangal<br/>Karyalay</strong><small>RAJGAD RESORT</small></div>
    </section>
    {(error || message) && <div className={error ? "wh-alert error" : "wh-alert"}>{error || message}</div>}
    {ownerAllowed && <div className="wh-owner-toggle"><button onClick={() => setOwnerMode(!ownerMode)}>{ownerMode ? "View customer page" : "Manage wedding hall"}</button></div>}

    {ownerMode && ownerAllowed ? <section className="wh-owner">
      <h2>Rajgad owner management</h2>
      <form className="wh-form" onSubmit={saveHall}><h3>Hall information</h3>
        <label>Hall title<input value={hall.title || ""} onChange={e => setHall({ ...hall, title: e.target.value })}/></label>
        <label>Description<textarea value={hall.description || ""} onChange={e => setHall({ ...hall, description: e.target.value })}/></label>
        <label>Address<input value={hall.address || ""} onChange={e => setHall({ ...hall, address: e.target.value })}/></label>
        <label>Guest capacity<input type="number" min="1" value={hall.guest_capacity || ""} onChange={e => setHall({ ...hall, guest_capacity: e.target.value })}/></label>
        <label>Rental price (INR)<input type="number" min="0" step="0.01" value={hall.rental_price || ""} onChange={e => setHall({ ...hall, rental_price: e.target.value })}/></label>
        <label>Amenities (comma separated)<input value={Array.isArray(hall.amenities) ? hall.amenities.join(", ") : hall.amenities || ""} onChange={e => setHall({ ...hall, amenities: e.target.value })}/></label>
        <label>Wedding-shoot video URL<input type="url" value={hall.wedding_shoot_video_url || ""} onChange={e => setHall({ ...hall, wedding_shoot_video_url: e.target.value })}/></label>
        <label className="wh-check"><input type="checkbox" checked={!!hall.is_published} onChange={e => setHall({ ...hall, is_published: e.target.checked })}/> Publish hall listing</label>
        <button type="submit">Save hall details</button>
      </form>
      <div className="wh-owner-grid">
        <form className="wh-form" onSubmit={uploadImage}><h3>Gallery photos</h3><input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => setUploadFile(e.target.files?.[0] || null)}/><input placeholder="Photo caption" value={uploadCaption} onChange={e => setUploadCaption(e.target.value)}/><button>Upload photo</button></form>
        <form className="wh-form" onSubmit={addDecoration}><h3>Decoration option</h3><input required placeholder="Package name" value={decorationForm.name} onChange={e => setDecorationForm({ ...decorationForm, name: e.target.value })}/><textarea placeholder="Description" value={decorationForm.description} onChange={e => setDecorationForm({ ...decorationForm, description: e.target.value })}/><input type="number" min="0" step="0.01" placeholder="Price (optional)" value={decorationForm.price} onChange={e => setDecorationForm({ ...decorationForm, price: e.target.value })}/><button>Add decoration</button></form>
        <form className="wh-form" onSubmit={addShootService}><h3>Wedding shoot service</h3><input required placeholder="Service title" value={shootForm.title} onChange={e => setShootForm({ ...shootForm, title: e.target.value })}/><textarea placeholder="Description" value={shootForm.description} onChange={e => setShootForm({ ...shootForm, description: e.target.value })}/><input type="url" placeholder="Video URL (optional)" value={shootForm.video_url} onChange={e => setShootForm({ ...shootForm, video_url: e.target.value })}/><input type="number" min="0" step="0.01" placeholder="Price (optional)" value={shootForm.price} onChange={e => setShootForm({ ...shootForm, price: e.target.value })}/><button>Add shoot service</button></form>
        <form className="wh-form" onSubmit={addSlot}><h3>Available date and time</h3><input required type="date" min={new Date().toISOString().slice(0,10)} value={slotForm.date} onChange={e => setSlotForm({ ...slotForm, date: e.target.value })}/><label>Start time<input required type="time" value={slotForm.start_time} onChange={e => setSlotForm({ ...slotForm, start_time: e.target.value })}/></label><label>End time<input required type="time" value={slotForm.end_time} onChange={e => setSlotForm({ ...slotForm, end_time: e.target.value })}/></label><input placeholder="Notes" value={slotForm.notes} onChange={e => setSlotForm({ ...slotForm, notes: e.target.value })}/><button>Add availability</button></form>
      </div>
      <h3>Gallery and decoration management</h3>
      {(hall.images || []).map(img => <div className="wh-booking-row" key={img.id}><span>{img.caption || img.alt_text || `Photo #${img.id}`}</span><button className="secondary" onClick={() => removeImage(img.id)}>Delete photo</button></div>)}
      {(hall.decoration_packages || []).map(item => <div className="wh-booking-row" key={item.id}><span>{item.name} {item.price != null ? `· ₹${item.price}` : "· Price not set"}</span><div><button onClick={() => editDecoration(item)}>Edit</button><button className="secondary" onClick={() => removeItem("decorations", item.id)}>Delete</button></div></div>)}
      {(hall.shoot_services || []).map(item => <div className="wh-booking-row" key={item.id}><span>{item.title}</span><button className="secondary" onClick={() => removeItem("shoot-services", item.id)}>Delete</button></div>)}
      <h3>Booking requests</h3>{bookings.length === 0 ? <p>No booking requests yet.</p> : bookings.map(b => <article className="wh-booking-row" key={b.id}><div><strong>{b.event_type}</strong><p>{b.customer_email} · {b.expected_guests} guests · {b.slot_details?.date} {b.slot_details?.start_time}</p><small>Status: {b.status}{b.approved_amount != null ? ` · Total: ₹${b.approved_amount} · 50% advance: ₹${b.advance_amount} · Balance: ₹${b.balance_amount}` : ""}</small></div>{b.status === "pending" && <div><button onClick={() => decide(b.id,"approve")}>Approve</button><button className="secondary" onClick={() => decide(b.id,"reject")}>Reject</button></div>}</article>)}
      <h3>Availability slots</h3>{slots.map(s => <div className="wh-booking-row" key={s.id}><span>{s.date} · {s.start_time}–{s.end_time} · {s.is_available ? "Available" : "Unavailable"}</span><button onClick={() => toggleSlot(s)}>{s.is_available ? "Disable" : "Enable"}</button></div>)}
    </section> : <>
      {payload?.published && payload.hall ? <>
        <section className="wh-intro"><div><span className="wh-eyebrow">THE VENUE</span><h2>{payload.hall.title}</h2><p>{payload.hall.description}</p><p>{payload.hall.address}</p><div className="wh-facts">{payload.hall.guest_capacity && <span>Capacity: {payload.hall.guest_capacity} guests</span>}{payload.hall.rental_price && <span>From ₹{payload.hall.rental_price}</span>}</div></div></section>
        <section className="wh-section"><h2>Hall gallery</h2>{payload.hall.images?.length ? <div className="wh-gallery">{payload.hall.images.map(img => <figure key={img.id}><img src={img.image_url} alt={img.alt_text || img.caption || "Rajgad wedding hall"}/>{img.caption && <figcaption>{img.caption}</figcaption>}</figure>)}</div> : <p>Hall photographs will be added by the Rajgad Resort owner.</p>}</section>
        <section className="wh-section"><h2>Decoration options</h2><div className="wh-cards">{payload.hall.decoration_packages?.filter(x => x.is_active).map(item => <article key={item.id}><h3>{item.name}</h3><p>{item.description}</p>{item.price != null && <strong>₹{item.price}</strong>}</article>)}</div></section>
        <section className="wh-section"><h2>Wedding photography & videography</h2>{payload.hall.wedding_shoot_video_url && <a href={payload.hall.wedding_shoot_video_url} target="_blank" rel="noreferrer">Watch wedding-shoot video</a>}{payload.hall.shoot_services?.filter(x => x.is_active).map(x => <p key={x.id}><strong>{x.title}</strong> — {x.description} {x.price != null && `· ₹${x.price}`} {x.video_url && <a href={x.video_url} target="_blank" rel="noreferrer">View video</a>}</p>)}</section>
        <section className="wh-section"><h2>Request your date</h2><form className="wh-form wh-book-form" onSubmit={submitBooking}><label>Available date and time<select required value={selectedSlot} onChange={e => setSelectedSlot(e.target.value)}><option value="">Choose a slot</option>{availableSlots.map(s => <option key={s.id} value={s.id}>{s.date} · {s.start_time}–{s.end_time}</option>)}</select></label><label>Event type<input required value={eventType} onChange={e => setEventType(e.target.value)}/></label><label>Expected guests<input type="number" min="1" required value={guests} onChange={e => setGuests(e.target.value)}/></label><label>Additional notes<textarea value={notes} onChange={e => setNotes(e.target.value)}/></label><button type="submit">Send booking request</button><small>Submitting a request does not confirm the hall or require payment. The owner will review it. If approved, pay the fixed 50% advance from My hall booking requests. The remaining 50% is due later.</small></form></section>
      </> : <section className="wh-unpublished"><h2>Rajgad Mangal Karyalay</h2><p>The wedding-hall listing is being prepared. The Rajgad Resort owner will publish confirmed photographs, capacity, prices and available dates here.</p></section>}
      {currentUser && <section className="wh-section"><h2>My hall booking requests</h2>{myBookings.length ? myBookings.map(b => <article className="wh-booking-row" key={b.id}><div><strong>Request #{b.id} · {b.event_type}</strong><p>{b.slot_details?.date || b.slot} · {b.slot_details?.start_time || ""} · {b.expected_guests} guests</p><small>Status: {b.status}{b.approved_amount != null ? ` · Total: ₹${b.approved_amount} · 50% advance: ₹${b.advance_amount} · Balance: ₹${b.balance_amount}` : ""}</small>{b.status === "approved" && b.payment_expires_at && <small> Pay before: {new Date(b.payment_expires_at).toLocaleString("en-IN")}</small>}</div>{b.status === "approved" && b.payment_expires_at && new Date(b.payment_expires_at).getTime() > Date.now() && <button onClick={() => payHallBooking(b)}>Pay now</button>}{b.status === "approved" && b.payment_expires_at && new Date(b.payment_expires_at).getTime() <= Date.now() && <small>Payment window expired. Please contact the Rajgad Resort owner.</small>}</article>) : <p>You have not submitted a hall request yet.</p>}</section>}
    </>}
  </main>;
}
