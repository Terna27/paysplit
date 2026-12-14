import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import { useApi } from "../hooks/useApi";
import ErrorList from "../components/ErrorList";
import Avatar from "../components/Avatar";
import ChangePasswordModal from "../components/ChangePasswordModal";
import { CopyIcon } from "../components/Icons";
import { naira, koboToInput, calendarDate, shortDate } from "../format";
import { CATEGORY_COLOURS } from "../constants";

// Profile & Settings (Figma): left = who I am, right = things I can change
export default function Profile() {
  const { user } = useAuth();
  const payday = useApi("/api/payday");
  const [changingPassword, setChangingPassword] = useState(false);
  const [notice, setNotice] = useState("");

  return (
    <div className="profile-page">
      <div className="page-head">
        <div>
          <nav className="breadcrumb" aria-label="Breadcrumb"><Link to="/dashboard">Dashboard</Link> › <span>Profile &amp; Settings</span></nav>
          <h1>Profile &amp; Settings</h1>
          <p className="muted">Manage your personal details, salary source, notifications and security.</p>
        </div>
      </div>

      {notice && <p className="form-success" role="status">{notice}</p>}

      <div className="profile-layout">
        <div className="profile-col">
          <ProfileSummary user={user} />
          <AccountDetails user={user} />
          <MyWallets />
          <HelpCard />
        </div>
        <div className="profile-col">
          <PersonalDetails user={user} onSaved={setNotice} />
          {payday.data ? <IncomeSource key={payday.data.expectedSalaryDay} user={payday.data} onSaved={message => { setNotice(message); payday.reload(); }} />
            : payday.error ? <button className="btn-outline" onClick={payday.reload}>Retry loading payday</button> : <p>Loading payday…</p>}
          <NotificationSettings user={user} />
          <Security user={user} onChangePassword={() => setChangingPassword(true)} />
        </div>
      </div>

      {changingPassword && (
        <ChangePasswordModal
          onClose={() => setChangingPassword(false)}
          onChanged={() => { setChangingPassword(false); setNotice("Your password has been changed."); }}
        />
      )}
    </div>
  );
}

// ---------- Left column ----------

function ProfileSummary({ user }) {
  const memberSince = user.memberSince && Number.isFinite(Date.parse(user.memberSince)) && new Date(user.memberSince).toLocaleDateString("en-NG", { month: "long", year: "numeric" });
  return (
    <article className="card profile-summary">
      <ProfilePhoto user={user} />
      <h2 className="profile-name">{user.firstName} {user.lastName}</h2>
      <span className={`pill ${user.kycStatus === "approved" ? "pill-success" : "pill-in_review"}`}>
        {user.kycStatus === "approved" ? "✓ Verified" : "Not verified"}
      </span>
      <dl className="pc-details">
        <dt>Account ID</dt><dd className="break">{user.accountId}</dd>
        {memberSince && <><dt>Member since</dt><dd>{memberSince}</dd></>}
        <dt>Email</dt><dd className="break">{user.email}</dd>
      </dl>
    </article>
  );
}

// Turn the chosen picture into a small square JPEG (the middle of the picture, 256 x 256)
// before uploading, so it's about 15 KB however big the original was.
function shrinkToSquare(file, size = 256) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const side = Math.min(img.width, img.height);
      const canvas = document.createElement("canvas");
      canvas.width = size;
      canvas.height = size;
      canvas.getContext("2d").drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, size, size);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("unreadable")); };
    img.src = url;
  });
}

// Profile photo: choose a picture -> preview -> Save (or Cancel). Remove goes back to initials.
function ProfilePhoto({ user }) {
  const { reloadUser } = useAuth();
  const [preview, setPreview] = useState(null);   // the shrunk picture waiting to be saved
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function choose(e) {
    const file = e.target.files?.[0];
    e.target.value = "";   // so choosing the same file again still works
    if (!file) return;
    setErrors([]);
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) return setErrors(["Please choose a JPG, PNG or WebP image."]);
    if (file.size > 5 * 1024 * 1024) return setErrors(["That picture is bigger than 5 MB. Please choose a smaller one."]);
    try {
      setPreview(await shrinkToSquare(file));
    } catch {
      setErrors(["We couldn't read that picture. Please try another one."]);
    }
  }

  async function save(method, body) {
    setErrors([]);
    setBusy(true);
    try {
      await api("/api/me/avatar", { method, body });
      await reloadUser();
      setPreview(null);
    } catch (err) {
      setErrors(err.messages || ["Couldn't save your photo. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="profile-photo">
      <Avatar person={preview ? { ...user, avatarUrl: preview } : user} size="xl" />
      {preview ? (
        <div className="photo-actions">
          <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => save("PUT", { image: preview })}>{busy ? "Saving…" : "Save photo"}</button>
          <button type="button" className="btn-outline btn-sm" disabled={busy} onClick={() => setPreview(null)}>Cancel</button>
        </div>
      ) : (
        <div className="photo-actions">
          {/* the real file input is hidden; the label is the visible, keyboard-friendly button */}
          <label className="btn-outline btn-sm photo-upload">
            {user.avatarUrl ? "Change photo" : "Upload photo"}
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={choose} className="sr-only" />
          </label>
          {user.avatarUrl && (
            <button type="button" className="btn-ghost btn-sm" disabled={busy} onClick={() => save("DELETE")}>Remove</button>
          )}
        </div>
      )}
      <ErrorList errors={errors} />
    </div>
  );
}

function AccountDetails({ user }) {
  const [copied, setCopied] = useState(false);
  const {data, loading, error, reload} = useApi(user.kycComplete ? "/api/salary-account" : null);
  const account = data?.status === "active" && data.accountNumber ? data : null;

  async function copy() {
    try {
      await navigator.clipboard.writeText(account.accountNumber);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { /* copying can be blocked; the number is still visible */ }
  }

  return (
    <article className="card">
      <h2>Salary account details</h2>
      {user.kycComplete && loading ? <p>Loading salary account…</p>
        : user.kycComplete && error ? <button className="btn-outline" onClick={reload}>Retry loading account</button>
        : account ? (
        <>
          <dl className="pc-details">
            <dt>Account Number</dt>
            <dd className="pc-number">{account.accountNumber}
              <button type="button" className="copy-btn" onClick={copy} aria-label="Copy account number">
                {copied ? <small className="good">Copied</small> : <CopyIcon />}
              </button>
            </dd>
            <dt>Account Name</dt><dd>{account.accountName || "—"}</dd>
            <dt>Bank</dt><dd>{account.bankName}</dd>
          </dl>
          <p className="muted tiny">{account.sandbox ? "Sandbox account for testing only." : "Salary account details"}</p>
        </>
      ) : (
        <p className="muted small">{user.kycComplete ? "Salary account status " + (data?.status || user.accountStatus || "unavailable").replaceAll("_"," ") : <Link to="/kyc">Complete identity verification</Link>}</p>
      )}
    </article>
  );
}

function MyWallets() {
  const { data: wallets } = useApi("/api/wallets");
  return (
    <article className="card">
      <h2 className="row-between">My wallets <Link to="/wallets" className="small">Manage ›</Link></h2>
      {!wallets ? <p className="muted small">Loading…</p> : wallets.length === 0 ? (
        <p className="muted small">No wallets yet. <Link to="/wallets?new=1">Create one</Link></p>
      ) : (
        <ul className="mini-wallets">
          {wallets.slice(0, 4).map((w) => (
            <li key={w.id}>
              <span className="dot" style={{ background: w.accentColor || CATEGORY_COLOURS[w.category] || "#64748b" }} aria-hidden="true" />
              <Link to={`/wallets/${w.id}`}>{w.name}</Link>
              <span>{naira(w.balanceKobo)}</span>
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}

function HelpCard() {
  return (
    <article className="card help-card">
      <h2>Help</h2>
      <details>
        <summary>When does my salary get split?</summary>
        <p>As soon as your employer's payment lands in your PaySplit salary account and is confirmed. Your rules run in priority order.</p>
      </details>
      <details>
        <summary>Can I take money back out of a wallet?</summary>
        <p>Yes. Open the wallet and use "Move to salary account" or "Send money". Wallet targets never lock your money.</p>
      </details>
      <details>
        <summary>Why can't I change my name?</summary>
        <p>After verification your name must match your BVN or NIN record, so it is locked to keep your account safe.</p>
      </details>
    </article>
  );
}

// ---------- Right column ----------

// Runs a save and keeps track of busy + errors for one card
function useSave(onSaved) {
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  async function save(work, message) {
    setErrors([]);
    setBusy(true);
    try {
      await work();
      onSaved?.(message);
    } catch (err) {
      setErrors(err.messages || ["Couldn't save. Please try again."]);
    } finally {
      setBusy(false);
    }
  }
  return { errors, busy, save };
}

function PersonalDetails({ user, onSaved }) {
  const { reloadUser } = useAuth();
  const locked = user.kycStatus === "approved" || user.kycStatus === "pending";
  const start = { firstName: "", lastName: "", phone: user.phone || "" };
  const [form, setForm] = useState(start);
  const { errors, busy, save } = useSave(onSaved);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const changed = JSON.stringify(form) !== JSON.stringify(start);

  function submit(e) {
    e.preventDefault();
    save(async () => {
      await api("/api/me/details", { method: "PUT", body: form });
      await reloadUser();
    }, "Your personal details were saved.");
  }

  return (
    <form className="card" onSubmit={submit} noValidate>
      <h2 className="card-title">Personal details</h2>
      <div className="field-row">
        <label className="field"><span>First name</span><input value={form.firstName} onChange={update("firstName")} disabled={locked} /></label>
        <label className="field"><span>Last name</span><input value={form.lastName} onChange={update("lastName")} disabled={locked} /></label>
      </div>
      {locked && <p className="field-hint">Verified personal details are locked. The API does not return saved names or phone numbers.</p>}
      <div className="field-row">
        <label className="field"><span>Email</span><input value={user.email} disabled /></label>
        <label className="field"><span>Phone number</span>
          <input disabled={locked} value={form.phone} onChange={update("phone")} inputMode="tel" placeholder={locked ? "Private" : "08012345678"} />
        </label>
      </div>
      <ErrorList errors={errors} />
      <div className="card-actions">
        <button type="submit" className="btn-primary" disabled={locked || busy || !changed}>{busy ? "Saving…" : "Save changes"}</button>
      </div>
    </form>
  );
}

function IncomeSource({ user, onSaved }) {

  const start = {
    employer: user.employer || "",
    salary: koboToInput(user.monthlySalaryKobo),
    payday: user.expectedSalaryDay ? String(user.expectedSalaryDay) : "",
  };
  const [form, setForm] = useState(start);
  const { errors, busy, save } = useSave(onSaved);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const changed = JSON.stringify(form) !== JSON.stringify(start);

  function submit(e) {
    e.preventDefault();
    save(async () => {
      await api("/api/me/income", {
        method: "PUT",
        body: { expectedSalaryDay: form.payday.trim() ? Number(form.payday) : null },
      });

    }, "Your payday was saved.");
  }

  return (
    <form className="card" onSubmit={submit} noValidate>
      <h2 className="card-title">Salary income source</h2>
      <p className="muted small">Used to plan your splits and estimate your next payday. Splits always use the salary that actually arrives.</p>
      <div className="field-row">
        <label className="field"><span>Payday (day of month)</span><input type="number" min="1" max="31" value={form.payday} onChange={update("payday")} inputMode="numeric" maxLength={2} placeholder="e.g. 25" /></label>
      </div>
      {user.nextExpectedSalaryDate && <p className="muted small">Next expected salary: <strong>{calendarDate(user.nextExpectedSalaryDate)}</strong></p>}
      <ErrorList errors={errors} />
      <div className="card-actions">
        <button type="submit" className="btn-primary" disabled={busy || !changed}>{busy ? "Saving…" : "Save changes"}</button>
      </div>
    </form>
  );
}

// An on/off switch
function Toggle({ checked, onChange, disabled, label }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} className="switch"
      disabled={disabled} onClick={() => onChange(!checked)}>
      <span />
    </button>
  );
}

function NotificationSettings({ user }) {
  const { reloadUser } = useAuth();
  const [errors, setErrors] = useState([]);

  // body = { inApp } or { email }
  async function save(body) {
    setErrors([]);
    try {
      await api("/api/me/notifications", { method: "PUT", body });
      await reloadUser();
    } catch (err) {
      setErrors(err.messages || ["Couldn't save."]);
    }
  }

  return (
    <article className="card">
      <h2 className="card-title">Notifications</h2>
      <ul className="setting-list">
        <li>
          <span><strong>In-app alerts</strong><small className="muted">Salary received, splits, transfers and verification updates</small></span>
          <Toggle checked={user.notifyInApp} onChange={(v) => save({ inApp: v })} label="In-app alerts" />
        </li>
        <li>
          <span><strong>Email updates</strong><small className="muted">Salary received, a receipt for each transfer, and a monthly split summary</small></span>
          <Toggle checked={user.notifyEmail} onChange={(v) => save({ email: v })} label="Email updates" />
        </li>
        <li className="soon">
          <span><strong>SMS alerts</strong><small className="muted">Coming soon</small></span>
          <Toggle checked={false} onChange={() => {}} disabled label="SMS alerts (coming soon)" />
        </li>
      </ul>
      <p className="muted tiny">Security codes, verification results and failed-transfer alerts are always emailed, because they affect your account.</p>
      <ErrorList errors={errors} />
    </article>
  );
}

function Security({ user, onChangePassword }) {
  return (
    <article className="card">
      <h2 className="card-title">Security</h2>
      <ul className="setting-list">
        <li>
          <span><strong>Password</strong>
            <small className="muted">{user.passwordChangedAt ? `Last changed ${shortDate(user.passwordChangedAt)}` : "Keep it private; PaySplit will never ask for it."}</small>
          </span>
          <button type="button" className="btn-outline btn-sm" onClick={onChangePassword}>Change password</button>
        </li>
        <li>
          <span><strong>Identity verification</strong>
            <small className="muted">{user.kycStatus === "approved" ? `Verified with your ${user.kycMethod || "ID"}` : "Not verified yet"}</small>
          </span>
          {user.kycStatus === "approved"
            ? <span className="pill pill-success">Verified</span>
            : <Link to="/kyc" className="btn-primary btn-sm">Verify now</Link>}
        </li>
      </ul>
    </article>
  );
}
