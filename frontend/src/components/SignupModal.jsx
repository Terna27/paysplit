import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import { useAuth } from "../AuthContext";

export default function SignupModal({ onClose, onDone, onSwitchToLogin }) {
  const { signup } = useAuth();
  const [form, setForm] = useState({ firstName: "", lastName: "", email: "", password: "", confirmPassword: "" });
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  async function handleSubmit(e) {
    e.preventDefault();
    setErrors([]);
    if (form.password !== form.confirmPassword) return setErrors(["Passwords do not match"]);
    setBusy(true);
    try {
      await signup(form);
      onDone(form.email.trim().toLowerCase());
    } catch (err) {
      setErrors(err.messages || ["Something went wrong. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Create an account" subtitle="Enter your details to create your PaySplit account" onClose={onClose}>
      <form onSubmit={handleSubmit} noValidate>
        <div className="field-row">
          <label className="field">
            <span>First Name</span>
            <input value={form.firstName} onChange={update("firstName")} placeholder="Enter first name" autoComplete="given-name" required />
          </label>
          <label className="field">
            <span>Last Name</span>
            <input value={form.lastName} onChange={update("lastName")} placeholder="Enter last name" autoComplete="family-name" required />
          </label>
        </div>
        <label className="field">
          <span>Email</span>
          <input type="email" value={form.email} onChange={update("email")} placeholder="Enter your email" autoComplete="email" required />
        </label>
        <label className="field">
          <span>Password</span>
          <input type="password" value={form.password} onChange={update("password")} placeholder="Create a password"
            autoComplete="new-password" aria-describedby="pw-hint" required />
        </label>
        <p id="pw-hint" className="field-hint">At least 8 characters, including a letter and a number.</p>
        <label className="field">
          <span>Confirm Password</span>
          <input type="password" value={form.confirmPassword} onChange={update("confirmPassword")} placeholder="Re-enter your password"
            autoComplete="new-password" required />
        </label>

        <ErrorList errors={errors} />
        <button type="submit" className="btn-primary btn-block" disabled={busy}>{busy ? "Creating account…" : "Confirm"}</button>
        <p className="modal-footer">
          Already have an account? <button type="button" className="link" onClick={onSwitchToLogin}>Sign in</button>
        </p>
      </form>
    </Modal>
  );
}
