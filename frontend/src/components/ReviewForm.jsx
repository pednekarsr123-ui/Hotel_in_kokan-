import React, { useState } from "react";
import { api } from "../services/api";
import { showToast } from "./ToastViewport";

export default function ReviewForm({ booking, onSuccess }) {
  const [form, setForm] = useState({
    rating: 5,
    title: "",
    comment: "",
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");


  function handleChange(event) {
    const { name, value } = event.target;
    setForm((prev) => ({ ...prev, [name]: value }));
    setError("");
  }

  function handleRating(value) {
    setForm((prev) => ({ ...prev, rating: Number(value) }));
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");


    if (!form.title.trim()) {
      setError("Please enter a review title.");
      return;
    }

    if (form.title.trim().length < 3) {
      setError("Title must be at least 3 characters.");
      return;
    }

    if (!form.comment.trim()) {
      setError("Please enter your review comment.");
      return;
    }

    if (form.comment.trim().length < 10) {
      setError("Comment must be at least 10 characters.");
      return;
    }

    setLoading(true);

    try {
      await api.createReview({
        booking: booking.id,
        rating: form.rating,
        title: form.title.trim(),
        comment: form.comment.trim(),
      });

      showToast("Thank you for sharing your review!", "success");
      setForm({ rating: 5, title: "", comment: "" });

      if (onSuccess) {
        onSuccess();
      }
    } catch (err) {
      showToast(
        err.message || "Unable to submit review. Please try again.",
        "error"
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="review-form">
      <h3>Write a Review</h3>
      <p>Share your experience staying at {booking.hotel_name || "this hotel"}.</p>

      {error && (
        <div className="review-error" role="alert">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit}>
        <div className="review-rating">
          <label>Rating</label>
          <div className="review-stars">
            {[5, 4, 3, 2, 1].map((star) => (
              <button
                type="button"
                key={star}
                className={`review-star ${form.rating >= star ? "active" : ""}`}
                onClick={() => handleRating(star)}
                aria-label={`Rate ${star} star${star > 1 ? "s" : ""}`}
              >
                ★
              </button>
            ))}
          </div>
          <input
            type="hidden"
            name="rating"
            value={form.rating}
          />
        </div>

        <div className="review-field">
          <label htmlFor="review-title">Title</label>
          <input
            id="review-title"
            name="title"
            type="text"
            value={form.title}
            onChange={handleChange}
            placeholder="Summarize your stay"
            maxLength="120"
            required
          />
        </div>

        <div className="review-field">
          <label htmlFor="review-comment">Comment</label>
          <textarea
            id="review-comment"
            name="comment"
            value={form.comment}
            onChange={handleChange}
            placeholder="Tell us about your stay..."
            rows="5"
            maxLength="1500"
            required
          />
        </div>

        <button
          type="submit"
          className="review-submit"
          disabled={loading}
        >
          {loading ? "Submitting..." : "Submit Review"}
        </button>
      </form>
    </div>
  );
}
