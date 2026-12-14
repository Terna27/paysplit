import { useState } from "react";
import { api } from "../../api";
import { useApi } from "../../hooks/useApi";
import { naira, shortDate, toKobo } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import ErrorList from "../../components/ErrorList";
import StatusPill from "../../components/StatusPill";

// TEST TOOL: pretend Monnify paid a salary into a user's account.
// The server signs it like Monnify and runs it through the real webhook code.
function SimulatePayment({ onDone }) {
  const [email, setEmail] = useState("");
  const [amount, setAmount] = useState("");
  const [errors, setErrors] = useState([]);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  async function send(e) {
    e.preventDefault();
    setErrors([]);
    setResult(null);
    const amountKobo = toKobo(amount);
    if (!amountKobo) return setErrors(["Enter an amount in naira, e.g. 250000"]);
    setBusy(true);
    try {
      setResult(await api("/api/admin/simulate-payment", { method: "POST", body: { email, amountKobo } }));
      onDone();
    } catch (err) {
      setErrors(err.messages);
    } finally {
      setBusy(false);
    }
  }

  const split = result?.split;
  return (
    <article className="card">
      <h2>Simulate a salary payment</h2>
      <p className="muted small">
        Sends a signed "salary received" message through the same webhook Monnify uses.
        Saved as a <strong>test</strong> payment, never as real money.
      </p>
      <form onSubmit={send} noValidate className="admin-form">
        <label className="field">
          User's email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="joywuese74+test2@gmail.com" />
        </label>
        <label className="field">
          Amount (₦)
          <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="250000" />
        </label>
        <button type="submit" className="btn-primary" disabled={busy || !email || !amount}>
          {busy ? "Sending…" : "Send payment"}
        </button>
      </form>
      <ErrorList errors={errors} />

      {result && (
        <div className="form-info" role="status">
          <p><strong>{naira(result.amountKobo)}</strong> received for {result.user}.</p>
          {split?.executionId ? (
            <p>
              Split <StatusPill status={split.status} />: {naira(split.totalAllocated)} allocated,{" "}
              {naira(split.remaining)} left in the salary account.
            </p>
          ) : (
            <p>Not split: {split?.status === "no_active_rules" ? "this user has no active split rules yet." : split?.status}</p>
          )}
        </div>
      )}
    </article>
  );
}

// Recent messages from Monnify (real and simulated)
function WebhookEvents({ events }) {
  const { data, error, loading, reload } = events;
  return (
    <article className="card">
      <div className="card-head">
        <h2>Recent Monnify webhooks</h2>
        <button type="button" className="btn-ghost" onClick={reload}>Refresh</button>
      </div>
      {loading && <p className="muted">Loading…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && data.length === 0 && <p className="muted state-box">No webhooks received yet.</p>}
      {data && data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Reference</th><th>Event</th><th className="num">Amount</th><th>Received</th><th>Processed</th></tr></thead>
            <tbody>
              {data.map((e) => (
                <tr key={e.eventId}>
                  <td className="ref">{e.eventId}</td>
                  <td>{e.eventType || "—"}</td>
                  <td className="num">{e.amountKobo !== null ? naira(e.amountKobo) : "—"}</td>
                  <td>{shortDate(e.receivedAt)}</td>
                  <td>{e.processedAt ? <StatusPill status="success" /> : <StatusPill status="pending" />}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </article>
  );
}

// Users whose ID name didn't match their PaySplit name
function KycReviews() {
  const { data, error, loading, reload } = useApi("/api/admin/kyc-reviews");
  const [errors, setErrors] = useState([]);
  const [busyId, setBusyId] = useState(null);

  async function decide(userId, decision) {
    setErrors([]);
    setBusyId(userId);
    try {
      await api(`/api/admin/kyc-reviews/${userId}`, { method: "POST", body: { decision } });
      reload();
    } catch (err) {
      setErrors(err.messages);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <article className="card">
      <h2>Identity reviews</h2>
      <p className="muted small">The name on these users' BVN/NIN didn't match their PaySplit name. Allow only if you're sure it's the same person (e.g. a maiden name).</p>
      {loading && <p className="muted">Loading…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && data.length === 0 && <p className="muted state-box">Nothing waiting for review.</p>}
      {data && data.length > 0 && (
        <ul className="review-list">
          {data.map((r) => (
            <li key={r.userId} className="review-line">
              <div>
                <strong>{r.name}</strong> <span className="muted small">{r.email}</span><br />
                <span className="muted small">{r.method} ending {r.idLast4} · {shortDate(r.submittedAt)}</span>
              </div>
              <div className="page-actions">
                <button type="button" className="btn-outline" disabled={busyId === r.userId} onClick={() => decide(r.userId, "reject")}>Reject</button>
                <button type="button" className="btn-primary" disabled={busyId === r.userId} onClick={() => decide(r.userId, "allow")}>Allow</button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <ErrorList errors={errors} />
    </article>
  );
}

// Monthly split summary emails (PRD FR-24). Each user gets at most one per month, so pressing twice is safe.
function MonthlySummaries() {
  const [month, setMonth] = useState("");   // empty = last month
  const [result, setResult] = useState(null);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function send(e) {
    e.preventDefault();
    setErrors([]);
    setResult(null);
    setBusy(true);
    try {
      setResult(await api("/api/admin/monthly-summaries", { method: "POST", body: month ? { month } : {} }));
    } catch (err) {
      setErrors(err.messages || ["Couldn't send the summaries."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card">
      <h2>Monthly split summaries</h2>
      <p className="muted small">
        Sends each user who received salary that month one summary (in-app and by email, if they have email updates on).
        Users who already got that month's summary are skipped.
      </p>
      <form onSubmit={send} className="inline-form">
        <label className="field"><span>Month (leave empty for last month)</span>
          <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
        </label>
        <button type="submit" className="btn-primary" disabled={busy}>{busy ? "Sending…" : "Send summaries"}</button>
      </form>
      {result && (
        <p className="form-info" role="status">
          {result.month}: {result.sent} summar{result.sent === 1 ? "y" : "ies"} sent
          {result.users > result.sent && ` (${result.users - result.sent} already had one)`}.
          {result.users === 0 && " Nobody received salary that month."}
        </p>
      )}
      <ErrorList errors={errors} />
    </article>
  );
}

// "Reviews & Tools": name-mismatch KYC reviews, the payment simulator and the webhook log
export default function AdminTools() {
  const events = useApi("/api/admin/webhook-events");
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Reviews &amp; Tools</h1>
          <p className="muted">Identity reviews, the salary simulator and the log of payment messages from Monnify.</p>
        </div>
      </div>
      <div className="grid-even">
        <KycReviews />
        <SimulatePayment onDone={events.reload} />
      </div>
      <MonthlySummaries />
      <WebhookEvents events={events} />
    </div>
  );
}
