import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { naira, shortDate, ruleAmount, calendarDate } from "../format";
import { CATEGORY_COLOURS } from "../constants";
import StatusPill from "../components/StatusPill";
import ErrorBox from "../components/ErrorBox";
import TransferList from "../components/TransferList";
import RemoveConfirm from "../components/RemoveConfirm";
import { CopyIcon, EyeIcon, EyeOffIcon } from "../components/Icons";

// The account number: masked until "Show" is pressed (the server logs each reveal)
function AccountNumber({ beneficiary }) {
  const [full, setFull] = useState(null);
  const [copied, setCopied] = useState(false);
  const [problem, setProblem] = useState("");

  async function reveal() {
    if (full) return setFull(null);   // second press hides it again
    setProblem("");
    try {
      const r = await api(`/api/beneficiaries/${beneficiary.id}/account-number`);
      setFull(r.accountNumber);
    } catch (err) {
      setProblem(err.messages?.[0] || "Couldn't show the number.");
    }
  }

  async function copy() {
    try {
      const number = full || (await api(`/api/beneficiaries/${beneficiary.id}/account-number`)).accountNumber;
      await navigator.clipboard.writeText(number);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setProblem("Couldn't copy. Press Show and copy it by hand.");
    }
  }

  return (
    <>
      <span className="pc-number">
        <span className="mono">{full || beneficiary.accountNumberMasked}</span>
        <button type="button" className="copy-btn" onClick={reveal} aria-label={full ? "Hide account number" : "Show account number"}>
          {full ? <EyeOffIcon /> : <EyeIcon />}
        </button>
        <button type="button" className="copy-btn" onClick={copy} aria-label="Copy account number">
          {copied ? <small className="good">Copied</small> : <CopyIcon />}
        </button>
      </span>
      {problem && <small className="bad">{problem}</small>}
    </>
  );
}

function LinkedRule({ ruleId, beneficiaryId }) {
  const { data: rule, error, loading } = useApi(`/api/rules/${ruleId}`);
  if (loading) return <p className="muted">Loading rule…</p>;
  if (error) return <ErrorBox error={error} />;
  return (
    <div className="linked-rule">
      <div>
        <strong>{rule.name}</strong>
        <small className="muted">{ruleAmount(rule)} · priority {rule.priority}</small>
      </div>
      <StatusPill status={rule.status} />
      <Link to={`/rules/${rule.id}/edit?from=/beneficiaries/${beneficiaryId}`} className="btn-outline btn-sm">Reconfigure</Link>
    </div>
  );
}

export default function BeneficiaryDetail() {
  const { id } = useParams();
  const { data: b, error, loading, reload } = useApi(`/api/beneficiaries/${id}`);
  const [removing, setRemoving] = useState(false);
  const navigate = useNavigate();

  if (loading) return <p className="page-loading">Loading beneficiary…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  return (
    <div>
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/wallets?tab=beneficiaries">Beneficiaries</Link> › <span>{b.name}</span>
      </nav>
      <div className="page-head">
        <div className="person big-person">
          <span className="avatar lg" style={{ background: CATEGORY_COLOURS[b.category] }} aria-hidden="true">{b.name[0]?.toUpperCase()}</span>
          <span>
            <h1>{b.name}</h1>
            <span className="muted">{b.category} · added {shortDate(b.createdAt)}</span>
          </span>
        </div>
        <button type="button" className="btn-outline danger" onClick={() => setRemoving(true)}>Remove</button>
      </div>

      {removing && (
        <RemoveConfirm
          title={`Remove ${b.name}?`}
          text="They will disappear from your beneficiaries and won't receive any more money from your splits."
          onClose={() => setRemoving(false)}
          onConfirm={async () => {
            await api(`/api/beneficiaries/${b.id}`, { method: "DELETE" });
            navigate("/wallets?tab=beneficiaries");
          }}
        />
      )}

      <section className="cards three" aria-label="Summary">
        <article className="card">
          <h2>Total Sent</h2>
          <p className="big">{naira(b.totalSentKobo)}</p>
          <p className="muted small">{b.lastPaidAt ? `Last paid ${shortDate(b.lastPaidAt)}` : "Not paid yet"}</p>
        </article>
        <article className="card">
          <h2>Next Split</h2>
          <p className="big">{b.nextSplitDate ? calendarDate(b.nextSplitDate) : "–"}</p>
          <p className="muted small">{b.nextSplitDate ? "Estimated from your payday" : "Needs an active split rule"}</p>
        </article>
        <article className="card">
          <h2>Split Amount</h2>
          <p className="big">{b.rule ? ruleAmount(b.rule) : "–"}</p>
          <p className="muted small">{b.rule ? <StatusPill status={b.rule.status} /> : "No rule yet"}</p>
        </article>
      </section>

      <div className="grid-2">
        <article className="card">
          <h2>Payment details</h2>
          <dl className="pc-details">
            <dt>Account name</dt><dd>{b.accountName || "–"}</dd>
            <dt>Bank</dt><dd>{b.bankName}</dd>
            <dt>Account number</dt><dd><AccountNumber beneficiary={b} /></dd>
            <dt>Narration</dt><dd>{b.narration || "–"}</dd>
          </dl>
        </article>
        <article className="card">
          <h2>Linked Rule</h2>
          {b.ruleId ? (
            <LinkedRule ruleId={b.ruleId} beneficiaryId={b.id} />
          ) : (
            <div className="linked-rule">
              <p className="muted">No split rule pays {b.name} yet.</p>
              <Link to={`/rules/new?destinationType=beneficiary&destinationId=${b.id}`} className="btn-primary btn-sm">Create Rule</Link>
            </div>
          )}
        </article>
      </div>

      <TransferList beneficiaryId={b.id} title="Transfer history" empty={`No transfers to ${b.name} yet.`} />
    </div>
  );
}
