import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api";
import { useAuth } from "../../AuthContext";
import ChangePasswordModal from "../../components/ChangePasswordModal";
import ErrorList from "../../components/ErrorList";
import { shortDate } from "../../format";

// Admin Settings (Figma): the admin's own account, change password, sign out.
// PRD FR-33: the admin can view and edit first name, last name and phone number.
export default function AdminSettings() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [changing, setChanging] = useState(false);
  const [notice, setNotice] = useState("");

  return (
    <div className="narrow">
      <div className="page-head"><div><h1>Settings</h1><p className="muted">Your admin account.</p></div></div>
      {notice && <p className="form-success" role="status">{notice}</p>}
      <AccountDetails user={user} onSaved={() => setNotice("Your details were saved.")} />
      <article className="card">
        <h2 className="card-title">Security</h2>
        <ul className="setting-list">
          <li>
            <span><strong>Password</strong><small className="muted">{user.passwordChangedAt ? `Last changed ${shortDate(user.passwordChangedAt)}` : "Use a strong password only you know."}</small></span>
            <button type="button" className="btn-outline btn-sm" onClick={() => setChanging(true)}>Change password</button>
          </li>
          <li>
            <span><strong>Sign out of admin</strong><small className="muted">Go back to your personal dashboard. You stay signed in.</small></span>
            <button type="button" className="btn-outline btn-sm" onClick={() => navigate("/dashboard")}>Sign out of admin</button>
          </li>
          <li>
            <span><strong>Log out of PaySplit</strong><small className="muted">End your session on this device completely.</small></span>
            <button type="button" className="btn-outline btn-sm danger" onClick={() => { logout(); window.location.assign("/"); }}>Log out</button>
          </li>
        </ul>
      </article>
      {changing && (
        <ChangePasswordModal onClose={() => setChanging(false)}
          onChanged={() => { setChanging(false); setNotice("Your password has been changed."); }} />
      )}
    </div>
  );
}

// The admin's name and phone. It uses the same save as the customer Profile page
// (PUT /api/me/details), which checks the values and writes the change to the audit log.
// A name that was verified with an ID (BVN/NIN) stays locked, the same rule as for every user.
function AccountDetails({ user, onSaved }) {
  const { reloadUser } = useAuth();
  const locked = user.kycStatus === "approved";
  const start = { firstName: user.firstName || "", lastName: user.lastName || "", phone: user.phone || "" };
  const [form, setForm] = useState(start);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const changed = JSON.stringify(form) !== JSON.stringify(start);

  async function submit(e) {
    e.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      await api("/api/me/details", { method: "PUT", body: form });
      await reloadUser();
      onSaved();
    } catch (err) {
      setErrors(err.messages || ["Couldn't save. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card" onSubmit={submit} noValidate>
      <h2 className="card-title">Account</h2>
      <div className="field-row">
        <label className="field"><span>First name</span><input value={form.firstName} onChange={update("firstName")} disabled={locked} /></label>
        <label className="field"><span>Last name</span><input value={form.lastName} onChange={update("lastName")} disabled={locked} /></label>
      </div>
      {locked && <p className="field-hint">🔒 Your name is locked because it was verified with your {user.kycMethod || "ID"}.</p>}
      <div className="field-row">
        <label className="field"><span>Email</span><input value={user.email} disabled /></label>
        <label className="field"><span>Phone number</span>
          <input value={form.phone} onChange={update("phone")} inputMode="tel" placeholder="08012345678" />
        </label>
      </div>
      <p className="muted small">Role: <strong>Admin</strong></p>
      <ErrorList errors={errors} />
      <div className="card-actions">
        <button type="submit" className="btn-primary" disabled={busy || !changed}>{busy ? "Saving…" : "Save changes"}</button>
      </div>
    </form>
  );
}
