import React, { useState } from "react";
import { api } from "../services/api";
import { showToast } from "../components/ToastViewport";
import "./OwnerLogin.css";

export default function Register() {
  const [form, setForm] = useState({
    username: "",
    email: "",
    phone_number: "",
    password: "",
  });

  const [stage, setStage] = useState("register");
  const [pendingUsername, setPendingUsername] = useState("");
  const [otp, setOtp] = useState("");

  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  function handleChange(event) {
    setForm({
      ...form,
      [event.target.name]: event.target.value,
    });

    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    const username = form.username.trim();
    const email = form.email.trim();
    const phone = form.phone_number.trim();
    const password = form.password;

    if (username.length < 3) {
      setError("Username must contain at least 3 characters.");
      return;
    }

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setError("Please enter a valid email address.");
      return;
    }

    if (phone && !/^[6-9]\d{9}$/.test(phone)) {
      setError("Enter a valid 10-digit Indian mobile number.");
      return;
    }

    if (password.length < 8) {
      setError("Password must contain at least 8 characters.");
      return;
    }

    if (!/[A-Z]/.test(password) || !/[0-9]/.test(password)) {
      setError("Password must include an uppercase letter and a number.");
      return;
    }

    setLoading(true);

    try {
      const response = await api.register({
        username,
        email,
        phone_number: phone,
        password,
      });

      setPendingUsername(response.username || username);

      setForm({
        username,
        email,
        phone_number: phone,
        password: "",
      });

      setStage("verify");

      setSuccess(
        response.detail || "A verification code has been sent to your email."
      );

    } catch (err) {
      showToast(
        err.message || "Registration failed. Please try again.",
        "error",
        { title: "Registration failed", duration: 7000 }
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleVerify(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (!/^\d{6}$/.test(otp)) {
      setError("Please enter a valid six-digit verification code.");
      return;
    }

    setLoading(true);

    try {
      const response = await api.verifyRegistrationOtp({
        username: pendingUsername,
        otp,
      });

      setStage("complete");
      setOtp("");

      setSuccess(
        response.detail || "Your email has been successfully verified."
      );

      showToast("Your email has been verified successfully.", "success");

    } catch (err) {
      showToast(
        err.message || "Verification failed. Please check your code.",
        "error",
        { title: "Email verification failed", duration: 7000 }
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleResend() {
    setError("");
    setSuccess("");
    setResending(true);

    try {
      const response = await api.resendRegistrationOtp({
        username: pendingUsername,
      });

      setSuccess(
        response.detail || "Please check your email for the verification code."
      );

    } catch (err) {
      showToast(
        err.message || "Unable to resend the code. Please try again later.",
        "error",
        { title: "Unable to resend code", duration: 7000 }
      );
    } finally {
      setResending(false);
    }
  }

  return (
    <main className="owner-login-page register-page">
      <div className="owner-login-decoration owner-login-decoration-one" />
      <div className="owner-login-decoration owner-login-decoration-two" />

      <section className="owner-login-card register-card">
        <a href="#home" className="owner-login-brand">
          HOTEL <span>IN KONKAN</span>
        </a>

        <div className="owner-login-icon">
          <span>✦</span>
        </div>

        {stage === "register" && (
          <>
            <p className="owner-login-eyebrow">JOIN OUR COMMUNITY</p>

            <h1>
              Create your <i>Account.</i>
            </h1>

            <p className="owner-login-description">
              Register to book beautiful stays and manage your Konkan journeys.
            </p>

            {success && (
              <div className="owner-login-success" role="status">
                {success}
              </div>
            )}

            {error && (
              <div className="owner-login-error" role="alert">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit}>
              <label htmlFor="register-username">Username</label>
              <input
                id="register-username"
                type="text"
                name="username"
                value={form.username}
                onChange={handleChange}
                placeholder="Choose a username"
                autoComplete="username"
                minLength={3}
                required
              />

              <label htmlFor="register-email">Email Address</label>
              <input
                id="register-email"
                type="email"
                name="email"
                value={form.email}
                onChange={handleChange}
                placeholder="Enter your email"
                autoComplete="email"
                required
              />

              <label htmlFor="register-phone">Phone Number</label>
              <input
                id="register-phone"
                type="tel"
                name="phone_number"
                value={form.phone_number}
                onChange={handleChange}
                placeholder="10-digit mobile number"
                autoComplete="tel"
                maxLength={10}
              />

              <label htmlFor="register-password">Password</label>

              <div className="owner-login-password">
                <input
                  id="register-password"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  value={form.password}
                  onChange={handleChange}
                  placeholder="Create a password"
                  autoComplete="new-password"
                  minLength={8}
                  required
                />

                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>

              <p className="register-password-hint">
                At least 8 characters, one uppercase letter and one number.
              </p>

              <button
                className="owner-login-submit"
                type="submit"
                disabled={loading}
              >
                {loading ? "Creating Account..." : "Create My Account"}
                <span>→</span>
              </button>
            </form>
          </>
        )}

        {stage === "verify" && (
          <>
            <p className="owner-login-eyebrow">EMAIL VERIFICATION</p>

            <h1>
              Verify your <i>Email.</i>
            </h1>

            <p className="owner-login-description">
              A six-digit verification code has been sent to your registered
              email address. Enter it below to activate your account.
            </p>

            <p className="owner-login-description">
              Username: <strong>{pendingUsername}</strong>
            </p>

            {success && (
              <div className="owner-login-success" role="status">
                {success}
              </div>
            )}

            {error && (
              <div className="owner-login-error" role="alert">
                {error}
              </div>
            )}

            <form onSubmit={handleVerify}>
              <label htmlFor="registration-otp">Six-digit code</label>

              <input
                id="registration-otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={otp}
                onChange={(event) => {
                  setOtp(
                    event.target.value.replace(/\D/g, "").slice(0, 6)
                  );
                  setError("");
                }}
                placeholder="Enter verification code"
                maxLength={6}
                required
              />

              <button
                className="owner-login-submit"
                type="submit"
                disabled={loading || otp.length !== 6}
              >
                {loading ? "Verifying..." : "Verify Email"}
                <span>→</span>
              </button>
            </form>

            <button
              type="button"
              className="owner-login-submit"
              onClick={handleResend}
              disabled={resending}
              style={{ marginTop: "12px" }}
            >
              {resending ? "Sending..." : "Resend Verification Code"}
            </button>

            <div className="owner-login-footer">
              <a
                href="#register"
                onClick={(event) => {
                  event.preventDefault();
                  setStage("register");
                  setOtp("");
                  setError("");
                  setSuccess("");
                }}
              >
                Back to Registration
              </a>
            </div>
          </>
        )}

        {stage === "complete" && (
          <>
            <p className="owner-login-eyebrow">REGISTRATION COMPLETE</p>

            <h1>
              Email <i>Verified!</i>
            </h1>

            <div className="owner-login-success" role="status">
              {success}
            </div>

            <p className="owner-login-description">
              Your account is now active. You can sign in using your username
              and password.
            </p>

            <a href="#login" className="owner-login-submit">
              Continue to Login <span>→</span>
            </a>
          </>
        )}

        {stage !== "complete" && (
          <div className="owner-login-footer">
            <a href="#login">Already registered? Login</a>
            <a href="#owner-login">Owner Login</a>
          </div>
        )}
      </section>
    </main>
  );
}
