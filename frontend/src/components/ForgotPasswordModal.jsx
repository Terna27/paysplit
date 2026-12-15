import { useEffect, useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import { useAuth } from "../AuthContext";

export default function ForgotPasswordModal({ initialEmail = "", onClose, onBackToLogin }) {
  const { requestPasswordReset, resetPassword } = useAuth();
  const [step, setStep] = useState("email");
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState([]);
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown(cooldown - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  async function sendCode(e) {
    e?.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      const res = await requestPasswordReset(email);
      setInfo(res.message);
      setCode("");
      setCooldown(60);
      setStep("reset");
    } catch (err) {
      setErrors(err.messages || ["Something went wrong. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  async function submitReset(e) {
    e.preventDefault();
    if (code.length < 6) return setErrors(["Enter the full code from your email."]);
    setErrors([]);
    setBusy(true);
    try {
      await resetPassword({ email, code, password, confirmPassword });
      setPassword("");
      setConfirmPassword("");
      setCode("");
      setStep("done");
    } catch (err) {
      setErrors(err.messages || ["Something went wrong. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  if (step === "done") return (
    <Modal title="Password updated" subtitle="Sign in with your new password." onClose={onClose}>
      <button type="button" className="btn-primary btn-block" onClick={onBackToLogin}>Go to login</button>
    </Modal>
  );
  if (step === "email") {
    return (
      <Modal title="Forgot your password?" subtitle="Enter your account email and we'll send you a code to reset it." onClose={onClose}>
        <form onSubmit={sendCode} noValidate>
          <label className="field">
            <span>Email</span>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Enter your email" autoComplete="email" required />
          </label>
          <ErrorList errors={errors} />
          <button type="submit" className="btn-primary btn-block" disabled={busy || !email.trim()}>{busy ? "Sending…" : "Send code"}</button>
          <p className="modal-footer">
            Remembered it? <button type="button" className="link" onClick={onBackToLogin}>Back to login</button>
          </p>
        </form>
      </Modal>
    );
  }

  return (
    <Modal title="Reset your password" subtitle={`Enter the code we sent to ${email.trim().toLowerCase()} and choose a new password.`} onClose={onClose}>
      <form onSubmit={submitReset} noValidate>
        <label className="field"><span>Recovery code</span>
          <input inputMode="numeric" autoComplete="one-time-code" value={code}
            onChange={e=>setCode(e.target.value.replace(/\D/g,"").slice(0,10))} required />
        </label>
        <p className="field-hint center">
          Didn't get a code?{" "}
          <button type="button" className="link" onClick={() => sendCode()} disabled={cooldown > 0 || busy}>
            {cooldown > 0 ? `Resend in ${cooldown}s` : "Click to resend"}
          </button>
          <br />Can't find it? Check your Spam folder.
        </p>
        <label className="field">
          <span>New password</span>
          <div className="password-wrap">
            <input type={showPassword ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)}
              placeholder="8 to 256 characters" autoComplete="new-password" />
            <button type="button" className="eye" onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? "Hide password" : "Show password"}>
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
        </label>
        <label className="field">
          <span>Confirm new password</span>
          <input type={showPassword ? "text" : "password"} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)}
            placeholder="Type it again" autoComplete="new-password" />
        </label>
        {info && <p className="form-info" role="status">{info}</p>}
        <ErrorList errors={errors} />
        <button type="submit" className="btn-primary btn-block" disabled={busy}>{busy ? "Saving…" : "Reset password"}</button>
        <p className="modal-footer">
          Wrong email? <button type="button" className="link" disabled={busy} onClick={() => { setCode(""); setPassword(""); setConfirmPassword(""); setStep("email"); setErrors([]); setInfo(""); }}>Change it</button>
        </p>
      </form>
    </Modal>
  );
}
