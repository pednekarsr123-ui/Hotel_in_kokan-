import React, { useState } from "react";
import { api } from "../services/api";
import { showToast } from "../components/ToastViewport";
import "./OwnerLogin.css";
import "./Booking.css";
import "./ForgotPassword.css";

export default function ForgotPassword() {
  const [stage, setStage] = useState("stage1");
  const [form, setForm] = useState({
    username: "",
    email: "",
  });

  const [otp, setOtp] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function handleChange(event) {
    const { name, value } = event.target;

    setForm(previous => ({
      ...previous,
      [name]: value,
    }));

    setError("");
  }

  function handleOtpChange(event) {
    const value = event.target.value.replace(/\D/g, "").slice(0, 6);
    setOtp(value);
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");

    if (stage === "stage1") {
      if (!form.username.trim() || !form.email.trim()) {
        setError("Enter both username and registered email.");
        return;
      }

      setLoading(true);

      try {
        await api.requestPasswordResetOtp({
          username: form.username.trim(),
          email: form.email.trim(),
        });

        setStage("stage2");

        showToast(
          "If an account exists with these credentials, a password reset OTP has been sent to the email on file.",
          "success",
          { duration: 7000 }
        );
      } catch (err) {
        showToast(
          err.message ||
          "Unable to send password reset OTP. Please try again.",
          "error"
        );
      } finally {
        setLoading(false);
      }

      return;
    }

    if (!otp || !newPassword || !confirmPassword) {
      setError("Please complete all the fields.");
      return;
    }

    if (!/^\d{6}$/.test(otp)) {
      setError("Enter a valid six-digit OTP.");
      return;
    }

    if (newPassword.length < 8) {
      setError("Your new password must contain at least 8 characters.");
      return;
    }

    if (newPassword !== confirmPassword) {
      setError("Your passwords do not match.");
      return;
    }

    setLoading(true);

    try {
      await api.resetPassword({
        username: form.username.trim(),
        email: form.email.trim(),
        otp,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });

      showToast(
        "Your password has been reset successfully. You can now log in with your new password.",
        "success",
        { duration: 7000 }
      );

      setStage("stage1");
      setForm({ username: "", email: "" });
      setOtp("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      showToast(
        err.message ||
        "Unable to reset password. Please try again.",
        "error"
      );
    } finally {
      setLoading(false);
    }
  }

  function goBack() {
    setStage("stage1");
    setOtp("");
    setNewPassword("");
    setConfirmPassword("");
    setError("");
  }

  return (
    <main className="owner-login-page booking-auth-page">
      <div className="owner-login-decoration owner-login-decoration-one" />
      <div className="owner-login-decoration owner-login-decoration-two" />

      <section className="owner-login-card booking-auth-card forgot-password-card">
        <a href="#home" className="owner-login-brand">
          HOTEL <span>IN KONKAN</span>
        </a>

        <div className="owner-login-icon">
          <span>✦</span>
        </div>

        <p className="owner-login-eyebrow">
          {stage === "stage1"
            ? "ACCOUNT RECOVERY"
            : "SECURE YOUR ACCOUNT"}
        </p>

        <h1>
          {stage === "stage1" ? (
            <>Forgot your <i>password?</i></>
          ) : (
            <>Create a new <i>password.</i></>
          )}
        </h1>

        <p className="owner-login-description">
          {stage === "stage1"
            ? "It happens. Enter your account details and we'll help you get back to your Konkan journey."
            : "Enter the verification code sent to your registered email and choose a new password."}
        </p>

        <div className="forgot-password-progress">
          <div className={stage === "stage1" ? "active" : "completed"}>
            <span>1</span>
            <small>Verify account</small>
          </div>

          <div className="forgot-password-progress-line" />

          <div className={stage === "stage2" ? "active" : ""}>
            <span>2</span>
            <small>Reset password</small>
          </div>
        </div>

        {error && (
          <div className="owner-login-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          {stage === "stage1" ? (
            <>
              <label htmlFor="forgot-username">Username</label>

              <input
                id="forgot-username"
                type="text"
                name="username"
                value={form.username}
                onChange={handleChange}
                placeholder="Enter your username"
                autoComplete="username"
                required
              />

              <label htmlFor="forgot-email">
                Registered email address
              </label>

              <input
                id="forgot-email"
                type="email"
                name="email"
                value={form.email}
                onChange={handleChange}
                placeholder="Enter your registered email"
                autoComplete="email"
                required
              />

              <button
                className="owner-login-submit"
                type="submit"
                disabled={loading}
              >
                {loading ? "Sending code..." : "Send Verification Code"}
                <span>→</span>
              </button>
            </>
          ) : (
            <>
              <label htmlFor="forgot-otp">Six-digit verification code</label>

              <input
                id="forgot-otp"
                type="text"
                inputMode="numeric"
                name="otp"
                value={otp}
                onChange={handleOtpChange}
                placeholder="Enter your 6-digit OTP"
                autoComplete="one-time-code"
                maxLength={6}
                required
              />

              <label htmlFor="forgot-new-password">
                New password
              </label>

              <input
                id="forgot-new-password"
                type="password"
                value={newPassword}
                onChange={event => {
                  setNewPassword(event.target.value);
                  setError("");
                }}
                placeholder="Create a new password"
                autoComplete="new-password"
                minLength={8}
                required
              />

              <p className="booking-field-hint">
                Use at least 8 characters.
              </p>

              <label htmlFor="forgot-confirm-password">
                Confirm new password
              </label>

              <input
                id="forgot-confirm-password"
                type="password"
                value={confirmPassword}
                onChange={event => {
                  setConfirmPassword(event.target.value);
                  setError("");
                }}
                placeholder="Enter your new password again"
                autoComplete="new-password"
                minLength={8}
                required
              />

              <button
                className="owner-login-submit"
                type="submit"
                disabled={loading}
              >
                {loading ? "Resetting password..." : "Reset Password"}
                <span>→</span>
              </button>

              <button
                className="forgot-password-back"
                type="button"
                onClick={goBack}
                disabled={loading}
              >
                ← Back to account details
              </button>
            </>
          )}
        </form>

        <div className="owner-login-footer">
          <a href="#login">Return to Login</a>
          <a href="#home">Back to Home</a>
        </div>

        <p className="booking-auth-footnote">
          Your account security matters to us. Never share your
          verification code or password with anyone.
        </p>
      </section>
    </main>
  );
}
