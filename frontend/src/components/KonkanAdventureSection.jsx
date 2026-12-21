export default function KonkanAdventureSection() {
  return (
    <section className="konkan-adventure-section" id="packages">
      <div className="konkan-adventure-heading">
        <p className="konkan-adventure-eyebrow">
          STAY | DINE | RELAX | EXPLORE
        </p>

        <h2>Plan Your Perfect Konkan Getaway!</h2>

        <p>
          Enjoy delicious Malvani food, comfortable accommodation,
          and exciting water adventures at one destination!
        </p>
      </div>

      <div className="konkan-adventure-poster">
        <img
          src="/hotels/konkan-stay-adventure-poster.webp"
          alt="Hotel Kokan Kinara Rooms and Restaurant with Raj Water Sports and Scuba Diving promotional poster"
          loading="lazy"
        />
      </div>

      <div className="konkan-adventure-information">
        <article className="konkan-adventure-card">
          <span className="konkan-adventure-label">STAY & DINE</span>
          <h3>Hotel Kokan Kinara</h3>
          <p>Rooms & Restaurant</p>
          <ul>
            <li>AC & Non-AC Rooms</li>
            <li>Special Malvani Seafood</li>
            <li>Chinese & Indian Food</li>
          </ul>
        </article>

        <article className="konkan-adventure-card">
          <span className="konkan-adventure-label">ADVENTURE & FUN</span>
          <h3>Raj Water Sports & Scuba Diving</h3>
          <ul>
            <li>Parasailing</li>
            <li>Jet Ski</li>
            <li>Banana Ride</li>
            <li>Bumper Ride</li>
            <li>Flying Fish Ride</li>
            <li>Duck Ride</li>
            <li>Disco Ride</li>
            <li>Scuba Diving</li>
            <li>Dolphin Safari</li>
          </ul>
        </article>
      </div>

      <div className="konkan-adventure-contact">
        <h3>For Enquiries & Bookings</h3>
        <p>
          Contact the team for hotel, restaurant and water-sports
          enquiries.
        </p>

        <div className="konkan-adventure-phone-list">
          <a href="tel:9765847129">9765847129</a>
          <a href="tel:9067008666">9067008666</a>
          <a href="tel:7066068098">7066068098</a>
        </div>
      </div>

      <div className="konkan-adventure-footer">
        <h3>Come with family and friends and make your trip memorable!</h3>
        <p>Hotel Stay | Delicious Food | Adventure & Fun</p>
      </div>
    </section>
  );
}
