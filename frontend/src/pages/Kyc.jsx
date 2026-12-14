import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../AuthContext";
import ErrorBox from "../components/ErrorBox";
import ErrorList from "../components/ErrorList";
import SelfieCamera from "../components/SelfieCamera";
import Stepper from "../components/Stepper";
import Modal from "../components/Modal";

const TEST_NUMBERS = { BVN: "22222222222", NIN: "70123456789" };

const STEPS = [
  { title: "Profile Basics", text: "Country and phone number" },
  { title: "Region & ID", text: "Your BVN or NIN" },
  { title: "Liveness Check", text: "A quick selfie" },
];

// Page title + "Dashboard › Complete KYC" (Figma)
function KycHeader({ children }) {
  return (
    <div className="page-head">
      <div>
        <nav className="breadcrumb" aria-label="Breadcrumb"><Link to="/dashboard">Dashboard</Link> › <span>Complete KYC</span></nav>
        <h1>Complete KYC</h1>
        <p className="muted">Required by law before we can receive and split your salary. It takes about 2 minutes.</p>
      </div>
      {children}
    </div>
  );
}

// "Identity Approved" pop-up shown right after a successful check
function ApprovedModal({ account, onContinue, onClose }) {
  return (
    <Modal title="Identity Approved" subtitle="You're verified. Your dedicated salary account is ready." onClose={onClose} showLogo={false}>
      <div className="approved-badge" aria-hidden="true">✓</div>
      {account?.status === "active" ? (
        <dl className="pc-details">
          <dt>Account Number</dt><dd>{account.accountNumber}</dd>
          <dt>Account Name</dt><dd>{account.accountName}</dd>
          <dt>Bank</dt><dd>{account.bankName}</dd>
        </dl>
      ) : (
        <p className="muted">Your salary account is being set up. You'll see it on this page shortly.</p>
      )}
      <p className="muted small">Next, tell us how you'd like your salary shared out.</p>
      <div className="modal-actions">
        <button type="button" className="btn-primary btn-block" onClick={onContinue}>Continue to Setup Checklist</button>
      </div>
    </Modal>
  );
}

// STEP 1: country + phone (saved to the profile). Can be skipped.
function ProfileBasics({ user, onNext }) {
  const { reloadUser } = useAuth();
  const [country, setCountry] = useState(user.country || "NG");
  const [phone, setPhone] = useState(user.phone || "");
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function save(e) {
    e.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      await api("/api/me/profile", { method: "PUT", body: { country, phone, expectedSalaryDay: user.expectedSalaryDay } });
      await reloadUser();
      onNext();
    } catch (err) {
      setErrors(err.messages);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card" onSubmit={save} noValidate>
      <h2 className="step-title">Profile Basics</h2>
      <div className="field-row">
        <label className="field"><span>Name</span><input value={`${user.firstName} ${user.lastName}`} disabled /></label>
        <label className="field"><span>Email</span><input value={user.email} disabled /></label>
      </div>
      <div className="field-row">
        <label className="field"><span>Country</span>
          <select value={country} onChange={(e) => setCountry(e.target.value)}>
            <option value="NG">Nigeria</option>
          </select>
        </label>
        <label className="field"><span>Phone number</span>
          <div className="phone-input">
            <span>+234</span>
            <input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" placeholder="08012345678" />
          </div>
        </label>
      </div>
      <ErrorList errors={errors} />
      <div className="modal-actions">
        <button type="button" className="btn-outline" onClick={onNext}>Skip step</button>
        <button type="submit" className="btn-primary" disabled={busy}>{busy ? "Saving…" : "Continue"}</button>
      </div>
    </form>
  );
}

// Shown once the user is verified: their salary account (or "try again" if opening it failed)
function SalaryAccountCard({ account, method, onChange }) {
  const [idNumber, setIdNumber] = useState("");
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function retry(e) {
    e.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      await api("/api/kyc/salary-account", { method: "POST", body: { idNumber } });
      onChange();
    } catch (err) {
      setErrors(err.messages);
    } finally {
      setBusy(false);
    }
  }

  if (account?.status === "active") {
    return (
      <article className="card">
        <h2>Your salary account</h2>
        <p className="muted small">Give these details to your employer. Salary paid here is split automatically by your rules.</p>
        <dl className="details">
          <dt>Account number</dt><dd><strong className="big">{account.accountNumber}</strong></dd>
          <dt>Bank</dt><dd>{account.bankName}</dd>
          <dt>Account name</dt><dd>{account.accountName}</dd>
        </dl>
      </article>
    );
  }

  return (
    <article className="card">
      <h2>Your salary account</h2>
      {account?.status === "failed" ? (
        <form onSubmit={retry} noValidate>
          <p>We couldn't open your salary account just now. Enter your {method} again to retry. (We never store the full number.)</p>
          <label className="field">
            {method}
            <input inputMode="numeric" maxLength={11} value={idNumber}
              onChange={(e) => setIdNumber(e.target.value.replace(/\D/g, ""))} />
          </label>
          <ErrorList errors={errors} />
          <button type="submit" className="btn-primary" disabled={busy || idNumber.length !== 11}>
            {busy ? "Trying…" : "Try again"}
          </button>
        </form>
      ) : (
        <p className="muted">Your salary account is being set up.</p>
      )}
    </article>
  );
}

export default function Kyc() {
  const { user, reloadUser } = useAuth();
  const navigate = useNavigate();
  const { data: kyc, error, loading, reload } = useApi("/api/kyc");

  const [step, setStep] = useState(0);   // 0 profile basics, 1 region & ID, 2 liveness
  const [showApproved, setShowApproved] = useState(false);
  const [method, setMethod] = useState("BVN");
  const [idNumber, setIdNumber] = useState("");
  const [consent, setConsent] = useState(false);
  const [foundName, setFoundName] = useState("");
  const [photo, setPhoto] = useState(null);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  if (loading) return <p className="page-loading">Loading…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  async function done() {
    await reloadUser();   // so the rest of the app knows KYC is approved
    reload();
  }

  const toChecklist = () => navigate("/dashboard?setup=1");

  // STEP 1: send the BVN/NIN
  async function submitIdentity(e) {
    e.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      const result = await api("/api/kyc/identity", { method: "POST", body: { method, idNumber } });
      if (result.status === "in_review") {   // name didn't match: a person will check it
        await done();
        return;
      }
      setFoundName(result.foundName);
      setStep(2);
    } catch (err) {
      setErrors(err.messages);
      if (err.status === 422) reload();   // a rejection changes the status
    } finally {
      setBusy(false);
    }
  }

  // STEP 2: send the selfie
  async function submitSelfie() {
    setErrors([]);
    setBusy(true);
    try {
      const result = await api("/api/kyc/selfie", { method: "POST", body: { method, idNumber, selfieImage: photo } });
      await done();
      if (result.status !== "in_review") setShowApproved(true);
    } catch (err) {
      setErrors(err.messages);
      if (err.status === 422 || err.status === 409) {   // rejected or out of order: start again
        setStep(1);
        setPhoto(null);
        reload();
      }
    } finally {
      setBusy(false);
    }
  }

  // ---- Already verified
  if (kyc.status === "approved") {
    return (
      <div className="narrow">
        <KycHeader><span className="pill pill-success">Verified with your {kyc.method}</span></KycHeader>
        <SalaryAccountCard account={kyc.salaryAccount} method={kyc.method} onChange={reload} />
        {!user.onboarding?.complete && (
          <p><button type="button" className="btn-primary" onClick={toChecklist}>Continue to Setup Checklist</button></p>
        )}
        {showApproved && (
          <ApprovedModal account={kyc.salaryAccount} onContinue={toChecklist} onClose={() => setShowApproved(false)} />
        )}
      </div>
    );
  }

  // ---- Name didn't match: waiting for our team
  if (kyc.status === "in_review") {
    return (
      <div className="narrow">
        <KycHeader><span className="pill pill-in_review">In review</span></KycHeader>
        <article className="card">
          <h2>We're reviewing your details</h2>
          <p>
            The name on your {kyc.method} doesn't exactly match the name on your PaySplit account. This often happens with
            middle names, maiden names or spelling differences, so our team checks it by hand.
          </p>
          <p className="muted">This usually takes 1 working day. We'll notify you when it's done; you don't need to do anything now.</p>
        </article>
        <p><Link to="/dashboard" className="btn-outline">Back to dashboard</Link></p>
      </div>
    );
  }

  // ---- Not verified yet: the 3 steps
  return (
    <div className="kyc-page">
      <KycHeader />
      <div className="kyc-layout">
        <aside className="card kyc-side">
          <Stepper steps={STEPS} current={step} />
        </aside>

        <div>
          {kyc.reviewNote && step === 1 && <p className="form-info">{kyc.reviewNote}</p>}
          {kyc.status === "rejected" && step === 1 && (
            <p className="form-errors">
              Your last attempt wasn't successful{kyc.lastReason ? `: ${kyc.lastReason}` : "."} You can try again below.
            </p>
          )}

          {step === 0 && <ProfileBasics user={user} onNext={() => setStep(1)} />}

          {step === 1 && (
            <form className="card" onSubmit={submitIdentity} noValidate>
              <h2 className="step-title">Region &amp; ID</h2>
              <fieldset className="field">
                <legend>Where do you live?</legend>
                <div className="choice-row">
                  <label className="choice selected">
                    <input type="radio" name="region" checked readOnly />
                    <strong>🇳🇬 Nigeria</strong>
                    <span className="muted small">Verify with your BVN or NIN</span>
                  </label>
                  <label className="choice disabled" aria-disabled="true">
                    <input type="radio" name="region" disabled />
                    <strong>🌍 International</strong>
                    <span className="muted small">Coming soon</span>
                  </label>
                </div>
              </fieldset>

              <fieldset className="field">
                <legend>Verify with</legend>
                <div className="segmented" role="group">
                  {["BVN", "NIN"].map((m) => (
                    <button key={m} type="button" aria-pressed={method === m}
                      onClick={() => { setMethod(m); setIdNumber(""); }}>{m}</button>
                  ))}
                </div>
                <span className="muted small">
                  {method === "BVN" ? "Bank Verification Number. Dial *565*0# to get it." : "National Identification Number, on your NIN slip or card."}
                </span>
              </fieldset>

              <label className="field">
                Your {method} (11 digits)
                <input inputMode="numeric" autoComplete="off" maxLength={11} value={idNumber}
                  onChange={(e) => setIdNumber(e.target.value.replace(/\D/g, ""))} />
              </label>

              {kyc.sandbox && (
                <p className="form-info">
                  Test mode: use the test {method} <strong>{TEST_NUMBERS[method]}</strong>.{" "}
                  <button type="button" className="link" onClick={() => setIdNumber(TEST_NUMBERS[method])}>Fill it in</button>
                </p>
              )}

              <label className="checkbox consent">
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                I agree that PaySplit may check my {method} and selfie with its verification partner. We keep only the last 4 digits.
              </label>

              <ErrorList errors={errors} />
              <div className="modal-actions">
                <button type="button" className="btn-outline" onClick={() => { setErrors([]); setStep(0); }}>Back</button>
                <button type="submit" className="btn-primary" disabled={busy || idNumber.length !== 11 || !consent}>
                  {busy ? "Checking…" : "Continue"}
                </button>
              </div>
            </form>
          )}

          {step === 2 && (
            <div className="card">
              <h2 className="step-title">Liveness Check</h2>
              <p className="form-info">
                We found this {method} record: <strong>{foundName}</strong>
                {kyc.sandbox && " (Test mode: this is a made-up test person.)"}
              </p>
              <p className="muted small">Place your face inside the oval. We compare it with the photo on your {method} record to make sure it's really you.</p>
              <div className="oval-camera">
                <SelfieCamera photo={photo} onPhoto={setPhoto} />
              </div>
              <ErrorList errors={errors} />
              <div className="modal-actions">
                <button type="button" className="btn-outline" onClick={() => { setStep(1); setPhoto(null); setErrors([]); }}>Back</button>
                <button type="button" className="btn-primary" disabled={busy || !photo} onClick={submitSelfie}>
                  {busy ? "Verifying…" : "Verify me"}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
