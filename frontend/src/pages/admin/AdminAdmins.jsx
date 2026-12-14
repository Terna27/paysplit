import { useState } from "react";
import { api } from "../../api";
import { useApi } from "../../hooks/useApi";
import { shortDate } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import ErrorList from "../../components/ErrorList";
import StatusPill from "../../components/StatusPill";
import Modal from "../../components/Modal";
import { SearchIcon } from "../../components/Icons";

// Admins: find a user by email and give them admin access, or remove someone's access.
// The server enforces the rules; this page just explains them.
export default function AdminAdmins() {
  const admins = useApi("/api/admin/admins");
  const [email, setEmail] = useState("");
  const [found, setFound] = useState(null);       // the user the search found
  const [errors, setErrors] = useState([]);
  const [searching, setSearching] = useState(false);
  const [confirm, setConfirm] = useState(null);   // { type: "grant" | "remove", person }
  const [notice, setNotice] = useState("");

  async function search(e) {
    e.preventDefault();
    setErrors([]); setFound(null); setNotice("");
    setSearching(true);
    try {
      setFound(await api(`/api/admin/admins/lookup?email=${encodeURIComponent(email.trim())}`));
    } catch (err) {
      setErrors(err.messages || ["Couldn't search. Please try again."]);
    } finally {
      setSearching(false);
    }
  }

  function done(message) {
    setConfirm(null); setFound(null); setEmail("");
    setNotice(message);
    admins.reload();
  }

  const adminCount = admins.data?.length || 0;

  return (
    <div className="narrow-wide">
      <div className="page-head">
        <div>
          <h1>Admins</h1>
          <p className="muted">Give a PaySplit user admin access by searching their email. They're notified straight away.</p>
        </div>
      </div>

      {notice && <p className="form-success" role="status">{notice}</p>}

      <article className="card">
        <h2 className="card-title">Make a user an admin</h2>
        <form className="toolbar" onSubmit={search} noValidate>
          <label className="search-box">
            <SearchIcon />
            <span className="sr-only">User's email</span>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Enter the user's email, e.g. ada@example.com" />
          </label>
          <button type="submit" className="btn-primary" disabled={searching || !email.trim()}>{searching ? "Searching…" : "Search"}</button>
        </form>
        <ErrorList errors={errors} />

        {found && (
          <div className="found-user">
            <span className="avatar" aria-hidden="true">{found.name.split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase()}</span>
            <span className="found-info">
              <strong>{found.name}</strong>
              <small className="muted">{found.email} · joined {shortDate(found.createdAt)}</small>
            </span>
            <StatusPill status={found.kycStatus} />
            {found.role === "admin" ? (
              <span className="pill pill-active">Already an admin</span>
            ) : (
              <button type="button" className="btn-primary btn-sm" onClick={() => setConfirm({ type: "grant", person: found })}>Make admin</button>
            )}
          </div>
        )}
      </article>

      <article className="card">
        <h2 className="card-title">Current admins {admins.data && <span className="muted small">({adminCount})</span>}</h2>
        {admins.loading && !admins.data && <p className="muted">Loading…</p>}
        {admins.error && <ErrorBox error={admins.error} onRetry={admins.reload} />}
        {admins.data && (
          <ul className="admin-list">
            {admins.data.map((a) => (
              <li key={a.id}>
                <span><strong>{a.name}{a.isYou && " (you)"}</strong><small className="muted">{a.email}</small></span>
                <span className="pill pill-active">Admin</span>
                {a.isYou || adminCount <= 1 ? (
                  <small className="muted" title={a.isYou ? "Another admin must remove your access" : "PaySplit must always have an admin"}>
                    {a.isYou ? "Can't remove yourself" : "Last admin"}
                  </small>
                ) : (
                  <button type="button" className="btn-outline btn-sm danger" onClick={() => setConfirm({ type: "remove", person: a })}>Remove access</button>
                )}
              </li>
            ))}
          </ul>
        )}
        <p className="muted tiny">Rules: only admins can change admin access · you can't remove your own access · PaySplit always keeps at least one admin · every change is recorded in the audit log.</p>
      </article>

      {confirm && <ConfirmRole confirm={confirm} onClose={() => setConfirm(null)} onDone={done} />}
    </div>
  );
}

// "Are you sure?" before giving or removing admin access
function ConfirmRole({ confirm, onClose, onDone }) {
  const { type, person } = confirm;
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const granting = type === "grant";

  async function go() {
    setErrors([]); setBusy(true);
    try {
      if (granting) {
        await api("/api/admin/admins", { method: "POST", body: { email: person.email } });
        onDone(`${person.name} is now an admin and has been notified.`);
      } else {
        await api(`/api/admin/admins/${person.id}`, { method: "DELETE" });
        onDone(`${person.name}'s admin access was removed and they have been notified.`);
      }
    } catch (err) {
      setErrors(err.messages || ["That didn't work. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={granting ? "Give admin access?" : "Remove admin access?"} onClose={onClose} showLogo={false}>
      <p>
        {granting
          ? <><strong>{person.name}</strong> ({person.email}) will be able to see every user, review identity checks, send test salary payments and manage admins.</>
          : <><strong>{person.name}</strong> ({person.email}) will lose access to the admin area. Their own PaySplit account isn't affected.</>}
      </p>
      <p className="muted small">They'll get a notification straight away.</p>
      <ErrorList errors={errors} />
      <div className="modal-actions">
        <button type="button" className="btn-outline" onClick={onClose} disabled={busy}>Cancel</button>
        <button type="button" className={granting ? "btn-primary" : "btn-primary danger-fill"} onClick={go} disabled={busy}>
          {busy ? "Saving…" : granting ? "Make admin" : "Remove access"}
        </button>
      </div>
    </Modal>
  );
}
