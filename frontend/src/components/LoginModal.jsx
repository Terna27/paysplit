import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import { useAuth } from "../AuthContext";

export default function LoginModal({ onClose, onLoggedIn, onForgotPassword, onSwitchToSignup, onNeedsVerification }) {
  const { login, resendCode } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      await login(email, password, remember);
      onLoggedIn();
    } catch (err) {
      // Not verified yet: send a fresh code and open the code pop-up
      if (err.status === 403 && err.data?.needsVerification) {
        await resendCode(email).catch(() => {});
        onNeedsVerification(email.trim().toLowerCase());
        return;
      }
      setErrors(err.messages || ["Something went wrong. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Welcome back!" subtitle="Please enter your details to log in to your account" onClose={onClose}>
      <form onSubmit={handleSubmit} noValidate>
        <label className="field">
          <span>Email</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Enter your email" autoComplete="email" required />
        </label>
        <label className="field">
          <span>Password</span>
          <div className="password-wrap">
            <input type={showPassword ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password" autoComplete="current-password" required />
            <button type="button" className="eye" onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? "Hide password" : "Show password"}>
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
        </label>
        <div className="login-options">
          <label className="checkbox">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Remember me
          </label>
          {onForgotPassword && <button type="button" className="link" disabled={busy}
            onClick={() => onForgotPassword(email.trim())}>Forgot password?</button>}
        </div>
        <ErrorList errors={errors} />
        <button type="submit" className="btn-primary btn-block" disabled={busy}>{busy ? "Logging in…" : "Confirm"}</button>
        <p className="modal-footer">
          Don't have an account? <button type="button" className="link" onClick={onSwitchToSignup}>Create one</button>
        </p>
      </form>
    </Modal>
  );
}
