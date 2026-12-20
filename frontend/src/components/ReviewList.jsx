import React, { useEffect, useState } from "react";
import { api } from "../services/api";

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-IN", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export default function ReviewList({ hotelId, limit }) {
  const [reviews, setReviews] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!hotelId) {
      setReviews([]);
      setSummary(null);
      setError("");
      return;
    }

    let active = true;

    async function loadReviews() {
      try {
        const [reviewData, summaryData] = await Promise.all([
          api.getReviews({ hotel: hotelId, limit: limit || 10 }),
          api.getReviewSummary({ hotel: hotelId }),
        ]);

        if (active) {
          setReviews(Array.isArray(reviewData) ? reviewData : reviewData.results || []);
          setSummary(summaryData);
          setError("");
        }
      } catch (err) {
        if (active) {
          setError("Unable to load reviews.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    loadReviews();

    return () => {
      active = false;
    };
  }, [hotelId, limit]);

  if (loading) {
    return (
      <div className="review-list-loading">
        Loading reviews...
      </div>
    );
  }

  return (
    <section className="review-list">
      {summary && (
        <div className="review-summary">
          <div className="review-summary-rating">
            <span className="review-average">
              {summary.average_rating?.toFixed(1) || "—"}
            </span>
            <span className="review-out-of">/ 5</span>
          </div>
          <div className="review-summary-count">
            {summary.count} review{summary.count !== 1 ? "s" : ""}
          </div>
          <div className="review-distribution">
            {[5, 4, 3, 2, 1].map((score) => {
              const count = summary.distribution?.[String(score)] || 0;
              const percentage = summary.count
                ? Math.round((count / summary.count) * 100)
                : 0;
              return (
                <div key={score} className="review-distribution-row">
                  <span className="review-score">{score}</span>
                  <div className="review-bar">
                    <div
                      className="review-bar-fill"
                      style={{ width: `${percentage}%` }}
                    />
                  </div>
                  <span className="review-count">{count}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {error && <div className="review-error">{error}</div>}

      {reviews.length === 0 && (
        <div className="review-empty">
          <p>No reviews yet. Be the first to share your experience.</p>
        </div>
      )}

      {reviews.length > 0 && (
        <div className="review-items">
          {reviews.map((review) => (
            <article key={review.id} className="review-item">
              <div className="review-header">
                <span className="review-guest-name">
                  {review.guest_name || "Guest"}
                </span>
                <span className="review-rating">{review.rating} / 5</span>
                <span className="review-date">{formatDate(review.created_at)}</span>
              </div>
              <h4 className="review-title">{review.title}</h4>
              <p className="review-comment">{review.comment}</p>
              {review.owner_reply && (
                <div className="review-owner-reply">
                  <strong>Hotel response:</strong>
                  <p>{review.owner_reply}</p>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}