import { useEffect, useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import CodeBoxes, { CODE_LENGTH } from "./CodeBoxes";
import { useAuth } from "../AuthContext";

// Forgot password, in two steps:
//   1. email  -> we email a 6-digit code
//   2. code + new password + confirm -> password changed and you're logged in
// Used by the landing page and by the admin sign-in page.
export default function ForgotPasswordModal({ initialEmail = "", onClose, onDone, onBackToLogin }) {
  const { requestPasswordReset, resetPassword } = useAuth();
  const [step, setStep] = useState("email");
  const [email, setEmail] = useState(initialEmail);
  const [digits, setDigits] = useState(() => Array(CODE_LENGTH).fill(""));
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
    const code = digits.join("");
    if (code.length !== CODE_LENGTH) return setErrors(["Enter all 6 digits of the code."]);
    setErrors([]);
    setBusy(true);
    try {
      const me = await resetPassword({ email, code, password, confirmPassword });
      onDone(me);
    } catch (err) {
      setErrors(err.messages || ["Something went wrong. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  if (step === "email") {
    return (
      <Modal title="Forgot your password?" subtitle="Enter your account email and we'll send you a 6-digit code to reset it." onClose={onClose}>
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
        <CodeBoxes digits={digits} onChange={setDigits} />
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
              placeholder="At least 8 characters, with a letter and a number" autoComplete="new-password" />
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
          Wrong email? <button type="button" className="link" onClick={() => { setStep("email"); setErrors([]); setInfo(""); }}>Change it</button>
        </p>
      </form>
    </Modal>
  );
}
