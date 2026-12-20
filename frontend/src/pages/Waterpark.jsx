import React, { useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import { startWaterparkPayment } from "../services/payment";
import "./Waterpark.css";

function formatDate(value) {
  if (!value) return "";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function formatTime(value) {
  return value ? value.slice(0, 5) : "";
}

function Waterpark({ currentUser, authChecked }) {
  const [facilities, setFacilities] = useState([]);
  const [packages, setPackages] = useState([]);
  const [slots, setSlots] = useState([]);
  const [images, setImages] = useState([]);
  const [settings, setSettings] = useState(null);
  const [myBookings, setMyBookings] = useState([]);
  const [payingBookingId, setPayingBookingId] = useState(null);

  const [selectedPackage, setSelectedPackage] = useState("");
  const [selectedSlot, setSelectedSlot] = useState("");
  const [ticketCount, setTicketCount] = useState(1);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;

    async function loadWaterpark() {
      setLoading(true);
      setError("");

      try {
        const [
          facilityData,
          packageData,
          slotData,
          settingsData,
          imageData,
        ] = await Promise.all([
          api.getWaterparkFacilities(),
          api.getWaterparkPackages(),
          api.getWaterparkSlots(),
          api.getWaterparkSettings(),
          api.getWaterparkImages(),
        ]);

        if (!active) return;

        setFacilities(Array.isArray(facilityData) ? facilityData : []);
        setPackages(Array.isArray(packageData) ? packageData : []);
        setSlots(Array.isArray(slotData) ? slotData : []);
        setSettings(settingsData);
        setImages(Array.isArray(imageData) ? imageData : []);

        if (Array.isArray(packageData) && packageData.length) {
          setSelectedPackage(String(packageData[0].id));
        }
      } catch (err) {
        if (active) {
          setError(err.message || "Unable to load waterpark information.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadWaterpark();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    async function loadMyBookings() {
      if (!authChecked || !currentUser) {
        setMyBookings([]);
        return;
      }
      try {
        const data = await api.getMyWaterparkBookings();
        if (active) setMyBookings(Array.isArray(data) ? data : []);
      } catch (err) {
        if (active) setMyBookings([]);
      }
    }
    loadMyBookings();
    return () => { active = false; };
  }, [authChecked, currentUser?.id]);

  async function refreshMyBookings() {
    if (!currentUser) return;
    const data = await api.getMyWaterparkBookings();
    setMyBookings(Array.isArray(data) ? data : []);
  }

  function handleWaterparkPayment(booking) {
    if (payingBookingId) return;
    setPayingBookingId(booking.id);
    setError("");
    setMessage("");
    startWaterparkPayment(
      booking,
      async (result) => {
        setPayingBookingId(null);
        setMessage(
          result.status === "captured"
            ? "Payment received. Your waterpark booking is confirmed."
            : "Payment was received after the reservation hold expired and needs manager review."
        );
        try { await refreshMyBookings(); } catch (err) { /* refresh can be retried on reload */ }
      },
      (paymentError) => {
        setPayingBookingId(null);
        setError(paymentError || "Unable to complete waterpark payment.");
      }
    );
  }

  const selectedPackageData = useMemo(
    () => packages.find((item) => String(item.id) === selectedPackage),
    [packages, selectedPackage]
  );

  const selectedSlotData = useMemo(
    () => slots.find((item) => String(item.id) === selectedSlot),
    [slots, selectedSlot]
  );

  const availableSlots = slots.filter(
    (slot) =>
      Number(slot.available_people) > 0 &&
      Number(slot.available_groups) > 0
  );

  const totalAmount =
    selectedPackageData &&
    Number.isFinite(Number(selectedPackageData.price_per_person))
      ? Number(selectedPackageData.price_per_person) * ticketCount
      : null;

  async function handleBooking(event) {
    event.preventDefault();
    setError("");
    setMessage("");

    if (!authChecked) {
      setError("Please wait while your login status is checked.");
      return;
    }

    if (!currentUser) {
      window.location.hash = `login?next=${encodeURIComponent("#waterpark")}`;
      return;
    }

    if (currentUser.is_staff) {
      setError("Please use a customer account to request waterpark tickets.");
      return;
    }

    if (!settings?.booking_enabled) {
      setError("Waterpark bookings are currently unavailable.");
      return;
    }

    if (!selectedPackage || !selectedSlot) {
      setError("Please select a package and available time slot.");
      return;
    }

    if (!Number.isInteger(Number(ticketCount)) || Number(ticketCount) < 1) {
      setError("Please enter at least one ticket.");
      return;
    }

    setSubmitting(true);

    try {
      const result = await api.createWaterparkBooking({
        package_id: Number(selectedPackage),
        slot_id: Number(selectedSlot),
        ticket_count: Number(ticketCount),
      });

      setMessage(
        result.message ||
        "Your request has been submitted and is pending owner approval."
      );

      setSelectedSlot("");
      setTicketCount(1);
      await refreshMyBookings();

      const refreshedSlots = await api.getWaterparkSlots();
      setSlots(Array.isArray(refreshedSlots) ? refreshedSlots : []);
    } catch (err) {
      setError(err.message || "Unable to submit your booking request.");
    } finally {
      setSubmitting(false);
    }
  }

  const heroImage = images[0]?.image_url;

  return (
    <main className="wp-page">

      <section className="wp-hero">
        {heroImage && (
          <img className="wp-hero-image" src={heroImage} alt="Waterpark" />
        )}
        <div className="wp-hero-shade" />

        <div className="wp-hero-content">
          <span className="wp-kicker">KONKAN KINARA · SHIRODA</span>
          <h1>A refreshing escape, surrounded by nature.</h1>
          <p>
            Discover the waterpark experience at Konkan Kinara.
            Explore the facilities and plan your visit.
          </p>
          <a href="#wp-experiences" className="wp-hero-link">
            DISCOVER THE EXPERIENCE <span>↗</span>
          </a>
        </div>

        <div className="wp-hero-caption">
          <span>01</span>
          <span>YOUR KONKAN EXPERIENCE</span>
        </div>
      </section>

      <section className="wp-intro" id="wp-experiences">
        <div>
          <span className="wp-section-label">A PLACE TO UNWIND</span>
          <h2>Make room for a little more fun.</h2>
        </div>
        <p>
          Enjoy a refreshing visit with facilities and experiences
          managed by the Konkan Kinara waterpark team.
          Check the latest visitor information before planning your day.
        </p>
      </section>

      {loading && (
        <div className="wp-message">Loading waterpark information...</div>
      )}

      {error && (
        <div className="wp-message wp-error" role="alert">{error}</div>
      )}

      {message && (
        <div className="wp-message wp-success" role="status">{message}</div>
      )}

      {!loading && (
        <>
          <section className="wp-facilities wp-container">
            <div className="wp-section-heading">
              <div>
                <span className="wp-section-label">EXPLORE</span>
                <h2>Experiences & facilities</h2>
              </div>
              <span className="wp-heading-number">01 — FACILITIES</span>
            </div>

            {facilities.length > 0 ? (
              <div className="wp-facility-grid">
                {facilities.map((facility, index) => {
                  const facilityImage =
                    facility.images?.[0]?.image_url ||
                    images.find((image) => image.facility === facility.id)?.image_url;

                  return (
                    <article className="wp-facility-card" key={facility.id}>
                      <div className="wp-facility-image">
                        {facilityImage ? (
                          <img src={facilityImage} alt={facility.name} loading="lazy" />
                        ) : (
                          <div className="wp-image-placeholder">KONKAN KINARA</div>
                        )}
                        <span className="wp-image-index">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                      </div>
                      <div className="wp-facility-copy">
                        <h3>{facility.name}</h3>
                        <p>{facility.description}</p>
                      </div>
                    </article>
                  );
                })}
              </div>
            ) : (
              <p className="wp-empty">
                Waterpark facility details will appear here when published by the manager.
              </p>
            )}
          </section>

          <section className="wp-gallery-section">
            <div className="wp-container">
              <div className="wp-section-heading">
                <div>
                  <span className="wp-section-label">A CLOSER LOOK</span>
                  <h2>Moments at the waterpark.</h2>
                </div>
                <span className="wp-heading-number">02 — GALLERY</span>
              </div>

              {images.length > 0 ? (
                <div className="wp-gallery-grid">
                  {images.map((image, index) => (
                    <figure
                      className={`wp-gallery-item wp-gallery-item-${index % 3}`}
                      key={image.id}
                    >
                      <img
                        src={image.image_url}
                        alt={image.alt_text || image.caption || "Waterpark"}
                        loading="lazy"
                      />
                      {image.caption && <figcaption>{image.caption}</figcaption>}
                    </figure>
                  ))}
                </div>
              ) : (
                <p className="wp-empty">
                  Waterpark photographs will appear here when uploaded by the manager.
                </p>
              )}
            </div>
          </section>

          {(settings?.age_restrictions || settings?.visitor_instructions) && (
            <section className="wp-visitor wp-container">
              <div>
                <span className="wp-section-label">BEFORE YOU VISIT</span>
                <h2>Good to know.</h2>
              </div>
              <div className="wp-visitor-details">
                {settings.age_restrictions && (
                  <article>
                    <span>01</span>
                    <h3>Age restrictions</h3>
                    <p>{settings.age_restrictions}</p>
                  </article>
                )}
                {settings.visitor_instructions && (
                  <article>
                    <span>02</span>
                    <h3>Visitor instructions</h3>
                    <p>{settings.visitor_instructions}</p>
                  </article>
                )}
              </div>
            </section>
          )}

          <section className="wp-packages wp-container" id="wp-packages">
            <div className="wp-section-heading">
              <div>
                <span className="wp-section-label">CHOOSE YOUR VISIT</span>
                <h2>Packages & tickets</h2>
              </div>
              <span className="wp-heading-number">03 — PACKAGES</span>
            </div>

            {packages.length > 0 ? (
              <div className="wp-package-grid">
                {packages.map((item, index) => (
                  <article
                    className={`wp-package-card ${
                      selectedPackage === String(item.id) ? "wp-package-selected" : ""
                    }`}
                    key={item.id}
                  >
                    <span className="wp-package-index">
                      PACKAGE {String(index + 1).padStart(2, "0")}
                    </span>
                    <h3>{item.name}</h3>
                    <p>{item.description}</p>
                    <div className="wp-package-price">
                      {item.price_per_person !== null &&
                      item.price_per_person !== undefined
                        ? <>₹{Number(item.price_per_person).toLocaleString("en-IN")} <small>/ person</small></>
                        : <small>Price not published</small>}
                    </div>
                    <button
                      type="button"
                      className="wp-package-link"
                      onClick={() => {
                        setSelectedPackage(String(item.id));
                        document.getElementById("wp-booking")?.scrollIntoView({
                          behavior: "smooth",
                        });
                      }}
                    >
                      SELECT PACKAGE <span>↗</span>
                    </button>
                  </article>
                ))}
              </div>
            ) : (
              <p className="wp-empty">
                No active packages have been published yet.
              </p>
            )}
          </section>

          <section className="wp-booking-wrap" id="wp-booking">
            <div className="wp-booking-inner wp-container">
              <div className="wp-booking-intro">
                <span className="wp-section-label">PLAN YOUR DAY</span>
                <h2>Your waterpark visit starts here.</h2>
                <p>
                  Choose your package and preferred time slot.
                  Your request will be reviewed by the waterpark owner.
                </p>
                <div className="wp-booking-note">
                  <span>IMPORTANT</span>
                  A booking request is not a confirmed booking.
                  Wait for the owner's approval.
                </div>
              </div>

              <div className="wp-booking-panel">
                {!settings?.booking_enabled ? (
                  <div className="wp-booking-disabled">
                    <span className="wp-section-label">ONLINE BOOKINGS</span>
                    <h3>Booking is not open yet.</h3>
                    <p>
                      Online booking is currently disabled.
                      Please check again later.
                    </p>
                  </div>
                ) : (
                  <form onSubmit={handleBooking}>
                    <label>
                      Select package
                      <select
                        value={selectedPackage}
                        onChange={(event) => setSelectedPackage(event.target.value)}
                        required
                      >
                        <option value="">Choose a package</option>
                        {packages.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.name} — ₹{item.price_per_person} per person
                          </option>
                        ))}
                      </select>
                    </label>

                    <label>
                      Select date & time
                      <select
                        value={selectedSlot}
                        onChange={(event) => setSelectedSlot(event.target.value)}
                        required
                      >
                        <option value="">Choose an available slot</option>
                        {availableSlots.map((slot) => (
                          <option key={slot.id} value={slot.id}>
                            {formatDate(slot.date)} · {formatTime(slot.start_time)}
                            {" – "}{formatTime(slot.end_time)}
                            {" · "}{slot.available_people} people available
                          </option>
                        ))}
                      </select>
                    </label>

                    <label>
                      Number of tickets
                      <input
                        type="number"
                        min="1"
                        max={selectedSlotData?.available_people || 32767}
                        value={ticketCount}
                        onChange={(event) =>
                          setTicketCount(Number(event.target.value))
                        }
                        required
                      />
                    </label>

                    {selectedPackageData && (
                      <div className="wp-total">
                        <span>Estimated total</span>
                        <strong>
                          {totalAmount === null
                            ? "Price unavailable"
                            : `₹${totalAmount.toLocaleString("en-IN", {
                                minimumFractionDigits: 2,
                              })}`}
                        </strong>
                      </div>
                    )}

                    <button
                      type="submit"
                      className="wp-submit"
                      disabled={
                        submitting ||
                        !packages.length ||
                        !availableSlots.length
                      }
                    >
                      {submitting ? "Submitting..." : "Request booking"}
                      <span>↗</span>
                    </button>
                  </form>
                )}

                {settings?.booking_enabled && packages.length === 0 && (
                  <p className="wp-empty">
                    No active priced packages are available.
                  </p>
                )}

                {settings?.booking_enabled && slots.length === 0 && (
                  <p className="wp-empty">
                    No future time slots are available.
                  </p>
                )}
              </div>
            </div>
          </section>

          {currentUser && (
            <section className="wp-my-bookings wp-container">
              <div className="wp-section-heading">
                <div>
                  <span className="wp-section-label">YOUR ACCOUNT</span>
                  <h2>My waterpark bookings</h2>
                </div>
              </div>
              {myBookings.length === 0 ? (
                <p className="wp-empty">Your waterpark booking requests will appear here.</p>
              ) : (
                <div className="wp-my-booking-list">
                  {myBookings.map((booking) => (
                    <article className="wp-my-booking-card" key={booking.id}>
                      <div>
                        <strong>{booking.package_name || "Waterpark package"}</strong>
                        <p>Reference: {booking.reference}</p>
                        <p>{formatDate(booking.slot_date)} · {formatTime(booking.slot_start_time)} – {formatTime(booking.slot_end_time)}</p>
                        <p>{booking.ticket_count} ticket(s) · ₹{Number(booking.total_amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</p>
                      </div>
                      <div className="wp-my-booking-actions">
                        <span className={`wp-booking-status wp-status-${booking.status}`}>
                          {booking.status_display || booking.status}
                        </span>
                        {booking.status === "awaiting_payment" && (
                          <button
                            type="button"
                            className="wp-submit"
                            disabled={payingBookingId === booking.id}
                            onClick={() => handleWaterparkPayment(booking)}
                          >
                            {payingBookingId === booking.id ? "Opening payment..." : "Pay now"}
                          </button>
                        )}
                        {booking.status === "confirmed" && <span className="wp-paid-label">Payment confirmed</span>}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}
        </>
      )}
    </main>
  );
}

export default Waterpark;
