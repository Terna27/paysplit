import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import { useAuth } from "../AuthContext";

// "Change Password" (Figma): current, new, confirm
export default function ChangePasswordModal({ onClose, onChanged }) {
  const { changePassword } = useAuth();
  const [form, setForm] = useState({ currentPassword: "", password: "", confirmPassword: "" });
  const [show, setShow] = useState(false);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const type = show ? "text" : "password";

  async function save(e) {
    e.preventDefault();
    setErrors([]);
    if (form.password !== form.confirmPassword) return setErrors(["Passwords do not match"]);
    setBusy(true);
    try {
      await changePassword(form);
      onChanged();
    } catch (err) {
      setErrors(err.messages || ["We couldn't change your password."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Change Password" subtitle="Use at least 8 characters with a letter and a number." onClose={onClose} showLogo={false}>
      <form onSubmit={save} noValidate>
        <label className="field"><span>Current password</span>
          <input type={type} value={form.currentPassword} onChange={update("currentPassword")} autoComplete="current-password" />
        </label>
        <label className="field"><span>New password</span>
          <input type={type} value={form.password} onChange={update("password")} autoComplete="new-password" placeholder="At least 8 characters" />
        </label>
        <label className="field"><span>Confirm new password</span>
          <input type={type} value={form.confirmPassword} onChange={update("confirmPassword")} autoComplete="new-password" placeholder="Type it again" />
        </label>
        <label className="checkbox">
          <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} /> Show passwords
        </label>
        <ErrorList errors={errors} />
        <div className="modal-actions">
          <button type="button" className="btn-outline" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn-primary" disabled={busy || !form.currentPassword || !form.password}>
            {busy ? "Saving…" : "Update password"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
