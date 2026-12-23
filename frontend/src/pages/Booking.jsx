
import React, { useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import { showToast } from "../components/ToastViewport";
import "./OwnerLogin.css";
import "./Booking.css";

function getToday() {
  const date = new Date();
  const offset = date.getTimezoneOffset();

  return new Date(date.getTime() - offset * 60000)
    .toISOString()
    .split("T")[0];
}

function calculateNights(checkIn, checkOut) {
  if (!checkIn || !checkOut) return 0;

  const start = new Date(`${checkIn}T00:00:00`);
  const end = new Date(`${checkOut}T00:00:00`);

  return Math.max(0, Math.round((end - start) / 86400000));
}

function getBookingParams() {
  return new URLSearchParams(
    window.location.hash.split("?")[1] || ""
  );
}

export default function Booking() {
  const [hotels, setHotels] = useState([]);

  const [form, setForm] = useState({
    hotel: getBookingParams().get("hotel") || "",
    room: getBookingParams().get("room") || "",
    check_in: "",
    check_out: "",
    guests: 1,
    room_count: 1,
    customer_note: "",
  });

  const [loading, setLoading] = useState(false);
  const [availabilityLoading, setAvailabilityLoading] = useState(false);
  const [availability, setAvailability] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.getHotels()
      .then(data => setHotels(data.results || data))
      .catch(() => {
      showToast("Unable to load hotels. Please refresh and try again.", "error");
    });
  }, []);

  const selectedHotel = hotels.find(
    hotel => String(hotel.id) === String(form.hotel)
  );

  const rooms = selectedHotel?.rooms || [];

  const selectedRoom = rooms.find(
    room => String(room.id) === String(form.room)
  );

  const nights = calculateNights(
    form.check_in,
    form.check_out
  );

  const pricePerNight = selectedRoom
    ? Number(selectedRoom.price_per_night)
    : 0;

  const totalPrice = useMemo(
    () => pricePerNight * nights * Number(form.room_count || 1),
    [pricePerNight, nights, form.room_count]
  );

  const advancePrice = totalPrice * 0.5;
  const balancePrice = totalPrice - advancePrice;

  useEffect(() => {
    setAvailability(null);

    if (
      !form.hotel ||
      !form.room ||
      !form.check_in ||
      !form.check_out ||
      form.check_in < getToday() ||
      form.check_out <= form.check_in
    ) {
      setAvailabilityLoading(false);
      return;
    }

    let active = true;

    setAvailabilityLoading(true);

    const timer = setTimeout(async () => {
      try {
        const result = await api.getRoomAvailability({
          hotel: form.hotel,
          room: form.room,
          check_in: form.check_in,
          check_out: form.check_out,
          room_count: form.room_count,
        });

        if (active) {
          setAvailability(result);
        }
      } catch (err) {
        if (active) {
          setAvailability({
            available: false,
            error: err.message || "Unable to check availability.",
          });
        }
      } finally {
        if (active) {
          setAvailabilityLoading(false);
        }
      }
    }, 350);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [
    form.hotel,
    form.room,
    form.check_in,
    form.check_out,
    form.room_count,
  ]);

  function handleChange(event) {
    const { name, value } = event.target;

    setForm(previous => {
      if (name === "hotel") {
        return {
          ...previous,
          hotel: value,
          room: "",
          guests: 1,
          room_count: 1,
        };
      }

      if (name === "room") {
        return {
          ...previous,
          room: value,
          guests: 1,
          room_count: 1,
        };
      }

      return {
        ...previous,
        [name]: value,
      };
    });

    setAvailability(null);
    setMessage("");
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();

    setMessage("");
    setError("");

    if (!form.hotel) {
      setError("Please select a hotel.");
      return;
    }

    if (!form.room || !selectedRoom) {
      setError("Please select a room.");
      return;
    }

    if (!form.check_in || !form.check_out) {
      setError("Please select both check-in and check-out dates.");
      return;
    }

    if (form.check_in < getToday()) {
      setError("Check-in cannot be in the past.");
      return;
    }

    if (form.check_out <= form.check_in) {
      setError("Check-out must be after check-in.");
      return;
    }

    const roomCount = Number(form.room_count);
    const guests = Number(form.guests);

    if (
      !Number.isInteger(roomCount) ||
      roomCount < 1 ||
      roomCount > selectedRoom.total_rooms
    ) {
      setError("Please select a valid room quantity.");
      return;
    }

    const maximumGuests = selectedRoom.max_guests * roomCount;

    if (
      !Number.isInteger(guests) ||
      guests < 1 ||
      guests > maximumGuests
    ) {
      setError(
        `Selected rooms allow up to ${maximumGuests} guests.`
      );
      return;
    }

    if (availabilityLoading || !availability) {
      setError("Please wait while we check room availability.");
      return;
    }

    if (!availability.available) {
      setError(
        availability.error ||
        "Sorry, there are not enough rooms for the selected dates."
      );
      return;
    }

    setLoading(true);

    try {
      await api.createBooking({
        hotel: Number(form.hotel),
        room: Number(form.room),
        check_in: form.check_in,
        check_out: form.check_out,
        guests,
        room_count: roomCount,
        customer_note: form.customer_note,
      });

      showToast(
        "Your booking request has been received. You will be notified of the owner's decision within 24 hours.",
        "success"
      );
      setForm({
        hotel: "",
        room: "",
        check_in: "",
        check_out: "",
        guests: 1,
        room_count: 1,
        customer_note: "",
      });

      setAvailability(null);
      window.location.hash = "dashboard";
    } catch (err) {
      showToast(
        err.message ||
        "Unable to submit booking. Please check availability and try again.",
        "error"
      );
    } finally {
      setLoading(false);
    }
  }

  const canSubmit =
    !loading &&
    !availabilityLoading &&
    availability?.available === true &&
    Boolean(selectedRoom);

  return (
    <main className="owner-login-page booking-auth-page">
      <div className="owner-login-decoration owner-login-decoration-one" />
      <div className="owner-login-decoration owner-login-decoration-two" />

      <section className="owner-login-card booking-auth-card">
        <a href="#home" className="owner-login-brand">
          HOTEL <span>IN KONKAN</span>
        </a>

        <div className="owner-login-icon">
          <span>&#10022;</span>
        </div>

        <p className="owner-login-eyebrow">YOUR KONKAN JOURNEY</p>

        <h1>
          Plan your <i>stay.</i>
        </h1>

        <p className="owner-login-description">
          Choose your preferred hotel and room, then send us your booking request.
        </p>

        {message && (
          <div className="owner-login-success" role="status">
            {message}
          </div>
        )}

        {error && (
          <div className="owner-login-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <label htmlFor="booking-hotel">Select your hotel</label>

          <select
            id="booking-hotel"
            name="hotel"
            value={form.hotel}
            onChange={handleChange}
            required
          >
            <option value="">Choose a hotel</option>

            {hotels.map(hotel => (
              <option key={hotel.id} value={hotel.id}>
                {hotel.name} - {hotel.location}
              </option>
            ))}
          </select>

          {selectedHotel && (
            <div className="booking-hotel-preview">
              {selectedHotel.image_url && (
                <img
                  src={selectedHotel.image_url}
                  alt={selectedHotel.name}
                />
              )}

              <div>
                <h3>{selectedHotel.name}</h3>
                <p>{selectedHotel.location}</p>
                <strong>{rooms.length} room options available</strong>
              </div>
            </div>
          )}

          {selectedHotel && (
            <>
              <label htmlFor="booking-room">Select your room</label>

              <select
                id="booking-room"
                name="room"
                value={form.room}
                onChange={handleChange}
                required
              >
                <option value="">Choose a room</option>

                {rooms.map(room => (
                  <option key={room.id} value={room.id}>
                    {room.name} - &#8377;{room.price_per_night} / night
                    (Maximum {room.max_guests} guests)
                  </option>
                ))}
              </select>
            </>
          )}

          {selectedHotel && rooms.length === 0 && (
            <div className="booking-inline-error">
              No active rooms are currently available for this hotel.
              Please contact the hotel team.
            </div>
          )}

          {selectedRoom && (
            <div className="booking-hotel-preview booking-room-preview">
              <div>
                <h3>{selectedRoom.name}</h3>
                <p>{selectedRoom.description}</p>
                <strong>
                  &#8377;{Number(selectedRoom.price_per_night).toLocaleString("en-IN")} / night
                </strong>
                <p>Maximum guests per room: {selectedRoom.max_guests}</p>
                <p>Total inventory: {selectedRoom.total_rooms}</p>

                {selectedRoom.amenities?.length > 0 && (
                  <p>
                    Amenities: {selectedRoom.amenities.join(", ")}
                  </p>
                )}
              </div>
            </div>
          )}

          <label htmlFor="booking-room-count">Number of rooms</label>

          <input
            id="booking-room-count"
            type="number"
            name="room_count"
            min="1"
            max={selectedRoom?.total_rooms || 1}
            value={form.room_count}
            onChange={handleChange}
            required
            disabled={!selectedRoom}
          />

          <p className="booking-field-hint">
            Select how many rooms you need.
          </p>

          <div className="booking-auth-grid">
            <div>
              <label htmlFor="booking-check-in">Check-in</label>

              <input
                id="booking-check-in"
                type="date"
                name="check_in"
                value={form.check_in}
                onChange={handleChange}
                min={getToday()}
                required
              />
            </div>

            <div>
              <label htmlFor="booking-check-out">Check-out</label>

              <input
                id="booking-check-out"
                type="date"
                name="check_out"
                value={form.check_out}
                onChange={handleChange}
                min={form.check_in || getToday()}
                required
              />
            </div>
          </div>

          {selectedRoom && form.check_in && form.check_out && (
            <div className="booking-price-summary">
              <h3>Room Availability</h3>

              {availabilityLoading && (
                <p>Checking room availability...</p>
              )}

              {!availabilityLoading && availability?.available && (
                <>
                  <p>
                    Available rooms:{" "}
                    <strong>{availability.available_rooms}</strong>
                  </p>

                  <p>
                    Requested rooms:{" "}
                    <strong>{form.room_count}</strong>
                  </p>

                  <p>
                    Total rooms:{" "}
                    <strong>{availability.total_rooms}</strong>
                  </p>

                  <p>
                    Booked rooms:{" "}
                    <strong>{availability.booked_rooms}</strong>
                  </p>
                </>
              )}

              {!availabilityLoading && availability?.available === false && (
                <p className="booking-inline-error">
                  {availability.error ||
                    availability.message ||
                    "Not enough rooms are available for these dates."}
                </p>
              )}
            </div>
          )}

          <label htmlFor="booking-guests">Number of guests</label>

          <input
            id="booking-guests"
            type="number"
            name="guests"
            min="1"
            max={
              selectedRoom
                ? selectedRoom.max_guests * Number(form.room_count)
                : 1
            }
            value={form.guests}
            onChange={handleChange}
            required
            disabled={!selectedRoom}
          />

          {selectedRoom && (
            <p className="booking-field-hint">
              Selected rooms allow up to{" "}
              {selectedRoom.max_guests * Number(form.room_count)} guests.
            </p>
          )}

          <label htmlFor="booking-note">Special requests</label>

          <textarea
            id="booking-note"
            name="customer_note"
            value={form.customer_note}
            onChange={handleChange}
            placeholder="Tell us about any special requirements..."
            rows="4"
          />

          {selectedRoom && nights > 0 && (
            <div className="booking-price-summary">
              <h3>Booking Summary</h3>

              <div>
                <span>Hotel</span>
                <strong>{selectedHotel.name}</strong>
              </div>

              <div>
                <span>Room</span>
                <strong>{selectedRoom.name}</strong>
              </div>

              <div>
                <span>Price per room / night</span>
                <strong>
                  &#8377;{pricePerNight.toLocaleString("en-IN")}
                </strong>
              </div>

              <div>
                <span>Room quantity</span>
                <strong>{form.room_count}</strong>
              </div>

              <div>
                <span>Number of nights</span>
                <strong>{nights}</strong>
              </div>

              <div>
                <span>Guests</span>
                <strong>{form.guests}</strong>
              </div>

              <div className="booking-total">
                <span>Estimated total</span>
                <strong>
                  &#8377;{totalPrice.toLocaleString("en-IN")}
                </strong>
              </div>

              <div>
                <span>50% advance after approval</span>
                <strong>
                  &#8377;{advancePrice.toLocaleString("en-IN")}
                </strong>
              </div>

              <div>
                <span>Remaining balance</span>
                <strong>
                  &#8377;{balancePrice.toLocaleString("en-IN")}
                </strong>
              </div>

              <p>
                This is an estimate. The backend calculates and saves
                the actual booking price using the room's stored rate.
                Advance payment is requested only after owner approval.
              </p>
            </div>
          )}

          <button
            className="owner-login-submit"
            type="submit"
            disabled={!canSubmit}
          >
            {loading
              ? "Submitting..."
              : availabilityLoading
                ? "Checking availability..."
                : "Submit Booking Request"}

            <span>&#8594;</span>
          </button>
        </form>

        <div className="owner-login-footer">
          <a href="#dashboard">My Dashboard</a>
          <a href="#home">Back to Home</a>
        </div>

        <p className="booking-auth-footnote">
          Your request will first be reviewed by the hotel. If approved,
          you will receive a temporary payment window. Your booking becomes
          confirmed only after successful payment verification.
        </p>
      </section>
    </main>
  );
}





