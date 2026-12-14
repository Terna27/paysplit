import { useApi } from "../hooks/useApi";
import { useState } from "react";
import { Link } from "react-router-dom";
import { CloseIcon, CopyIcon } from "./Icons";
import Avatar from "./Avatar";

// Opens from the photo + name in the top bar (Figma "profile" modal)
export default function ProfileCard({ user, onClose, onSignOut, onViewProfile }) {
  const [copied, setCopied] = useState(false);
  const {data, loading, error, reload} = useApi(user.kycComplete ? "/api/salary-account" : null);
  const account = data?.status === "active" && data.accountNumber ? data : null;

  async function copyNumber() {
    try {
      await navigator.clipboard.writeText(account.accountNumber);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* copying can be blocked by the browser; the number is still visible */
    }
  }

  return (
    <div className="profile-card">
      <div className="pc-head">
        <Avatar person={user} size="lg" />
        <div>
          <strong>{user.firstName} {user.lastName}</strong>
          <small className={user.kycStatus === "approved" ? "good" : "muted"}>
            {user.kycStatus === "approved" ? "Verified" : "Not verified"}
          </small>
        </div>
        <button type="button" className="icon-close" onClick={onClose} aria-label="Close"><CloseIcon /></button>
      </div>

      {user.kycComplete && loading ? <p>Loading salary account…</p>
        : user.kycComplete && error ? <button className="btn-outline" onClick={reload}>Retry loading account</button>
        : account ? (
        <dl className="pc-details">
          <dt>Account Number</dt>
          <dd className="pc-number">
            {account.accountNumber}
            <button type="button" className="copy-btn" onClick={copyNumber} aria-label="Copy account number">
              {copied ? <small className="good">Copied</small> : <CopyIcon />}
            </button>
          </dd>
          <dt>Account Name</dt><dd>{account.accountName || "—"}</dd>
          <dt>Bank Name</dt><dd>{account.bankName}{account.sandbox ? " · Sandbox" : ""}</dd>
        </dl>
      ) : (
        <div className="pc-empty">
          <p>{user.kycComplete ? "Salary account status " + (data?.status || user.accountStatus || "unavailable").replaceAll("_"," ") : "Complete verification to access your salary account."}</p>
          {user.kycStatus !== "approved" && <Link to="/kyc" className="btn-primary" onClick={onClose}>Verify identity</Link>}
        </div>
      )}

      <div className="pc-actions">
        <button type="button" className="btn-outline" onClick={onSignOut}>Log Out</button>
        <button type="button" className="btn-primary" onClick={onViewProfile}>View Profile</button>
      </div>
    </div>
  );
}
