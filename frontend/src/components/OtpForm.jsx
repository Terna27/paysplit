import { useState } from "react";
import ErrorList from "./ErrorList";
import { api } from "../api";

// Monnify can hold a transfer until a one-time code is entered.
// In sandbox the code is emailed to the email address registered on the PaySplit Monnify account.
export default function OtpForm({ transferId, onDone }) {
  const [code, setCode] = useState("");
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      onDone(await api(`/api/transfers/${transferId}/authorize`, { method: "POST", body: { code } }));
    } catch (err) {
      setErrors(err.messages);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="otp-form">
      <p>Our payment partner needs a one-time code to release this transfer. Enter the code sent to the PaySplit business email.</p>
      <div className="otp-row">
        <input inputMode="numeric" maxLength={8} value={code} placeholder="Code"
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} aria-label="One-time code" />
        <button type="submit" className="btn-primary" disabled={busy || code.length < 4}>{busy ? "Checking…" : "Confirm"}</button>
      </div>
      <ErrorList errors={errors} />
    </form>
  );
}
