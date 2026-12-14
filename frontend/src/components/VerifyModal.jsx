import { useEffect, useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import CodeBoxes, { CODE_LENGTH } from "./CodeBoxes";
import { useAuth } from "../AuthContext";

export default function VerifyModal({ email, onClose, onVerified }) {
  const { verifyEmail, resendCode } = useAuth();
  const [digits, setDigits] = useState(() => Array(CODE_LENGTH).fill(""));
  const [errors, setErrors] = useState([]);
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const [cooldown, setCooldown] = useState(0);   // seconds until "resend" is allowed again

  // Count the resend cooldown down, one second at a time
  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown(cooldown - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  async function handleSubmit(e) {
    e.preventDefault();
    const code = digits.join("");
    if (code.length !== CODE_LENGTH) return setErrors(["Enter all 6 digits of the code."]);
    setErrors([]);
    setBusy(true);
    try {
      await verifyEmail(email, code);
      onVerified();
    } catch (err) {
      setErrors(err.messages || ["Something went wrong. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  async function handleResend() {
    setErrors([]);
    try {
      const res = await resendCode(email);
      setInfo(res.message);
      setCooldown(60);
    } catch (err) {
      setErrors(err.messages || ["Couldn't resend the code."]);
    }
  }

  return (
    <Modal title="Please check your email" subtitle={`We've sent a code to ${email}`} onClose={onClose}>
      <form onSubmit={handleSubmit}>
        <CodeBoxes digits={digits} onChange={setDigits} />
        <p className="field-hint center">
          Didn't get a code?{" "}
          <button type="button" className="link" onClick={handleResend} disabled={cooldown > 0}>
            {cooldown > 0 ? `Resend in ${cooldown}s` : "Click to resend"}
          </button>
          <br />Can't find it? Check your Spam folder.
        </p>
        {info && <p className="form-info" role="status">{info}</p>}
        <ErrorList errors={errors} />
        <button type="submit" className="btn-primary btn-block" disabled={busy}>{busy ? "Verifying…" : "Verify email"}</button>
      </form>
    </Modal>
  );
}
