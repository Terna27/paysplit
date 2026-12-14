import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { naira, toKobo, koboToInput, ruleAmount } from "../format";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import ErrorBox from "./ErrorBox";

// Admin "Pay salary" (Figma + PRD FR-32), in three steps:
//   1. amount:  the user's salary account and ACTIVE split rules, in the order they run
//   2. confirm: what each rule is expected to get for this amount (same split engine as a real salary)
//   3. done:    the result; every run is listed under Salary Payments -> Admin pay-in runs
// The payment goes through the same signed webhook code as a real Monnify payment.
export default function PaySalaryModal({ user, suggestedKobo, onClose, onPaid }) {
  const email = encodeURIComponent(user.email);
  const { data: preview, error: previewError, reload } = useApi(`/api/admin/pay-in-preview?email=${email}`);
  const [amount, setAmount] = useState(koboToInput(suggestedKobo) || "");
  const [step, setStep] = useState("amount");   // amount -> confirm -> done
  const [estimate, setEstimate] = useState(null);
  const [result, setResult] = useState(null);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const amountKobo = toKobo(amount);

  // Step 1 -> 2: ask the server what this amount would do
  async function review(e) {
    e.preventDefault();
    if (!amountKobo) return setErrors(["Enter an amount, e.g. 450000"]);
    setErrors([]);
    setBusy(true);
    try {
      const p = await api(`/api/admin/pay-in-preview?email=${email}&amountKobo=${amountKobo}`);
      setEstimate(p.estimate);
      setStep("confirm");
    } catch (err) {
      setErrors(err.messages || ["Couldn't work out the split. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  // Step 2 -> 3: send the test payment
  async function pay() {
    setErrors([]);
    setBusy(true);
    try {
      setResult(await api("/api/admin/simulate-payment", { method: "POST", body: { email: user.email, amountKobo } }));
      setStep("done");
      onPaid();
    } catch (err) {
      setErrors(err.messages || ["The payment didn't go through."]);
      setStep("amount");
    } finally {
      setBusy(false);
    }
  }

  const rules = preview?.rules || [];
  const ruleById = Object.fromEntries(rules.map((r) => [r.id, r]));

  return (
    <Modal title="Pay salary" subtitle="Test payment (sandbox). No real money moves." onClose={onClose} showLogo={false} wide className="pay-salary">
      {step === "amount" && (
        <form onSubmit={review} noValidate>
          <dl className="pc-details">
            <dt>Employee</dt><dd>{user.name}</dd>
            <dt>Salary account</dt>
            <dd>{preview?.account ? `${preview.account.number} · ${preview.account.bank}` : `${user.accountNumber || "–"} · ${user.bankName || ""}`}</dd>
          </dl>

          <h3 className="section-title">Active split rules <small className="muted">(they run in this order)</small></h3>
          {previewError && <ErrorBox error={previewError} onRetry={reload} />}
          {!preview && !previewError && <p className="muted small">Loading rules…</p>}
          {preview && rules.length === 0 && (
            <p className="muted small state-box">This user has no active split rules, so the whole salary will stay in their salary account.</p>
          )}
          {rules.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead><tr><th scope="col">Priority</th><th scope="col">Rule</th><th scope="col">Amount</th><th scope="col">Destination</th></tr></thead>
                <tbody>
                  {rules.map((r) => (
                    <tr key={r.id}>
                      <td>{r.priority}</td><td>{r.name}</td><td>{ruleAmount(r)}</td>
                      <td>{r.destinationName}<br /><small className="muted">{r.destinationType === "wallet" ? "Wallet" : "Beneficiary"}</small></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {preview && !preview.eligible && <div className="form-errors" role="alert"><p>Can't pay this user: {preview.reason}</p></div>}

          <label className="field"><span>Amount (₦)</span>
            <input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="decimal" placeholder="e.g. 450000" />
          </label>
          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn-primary" disabled={busy || !preview?.eligible}>{busy ? "Checking…" : "Continue"}</button>
          </div>
        </form>
      )}

      {step === "confirm" && (
        <div>
          <p className="confirm-amount">{naira(amountKobo)}</p>
          <p className="center">to <strong>{user.name}</strong>'s salary account {preview?.account?.number}</p>
          {estimate && estimate.allocations.length > 0 ? (
            <>
              <h3 className="section-title">Expected split</h3>
              <div className="table-wrap">
                <table>
                  <thead><tr><th scope="col">Priority</th><th scope="col">Rule</th><th scope="col">Destination</th><th scope="col">Expected</th></tr></thead>
                  <tbody>
                    {estimate.allocations.map((a) => {
                      const r = ruleById[a.ruleId] || {};
                      return (
                        <tr key={a.ruleId}>
                          <td>{r.priority}</td><td>{r.name}</td><td>{r.destinationName}</td>
                          <td>{a.status === "allocated" ? naira(a.actualKobo) : <span className="muted small">Skipped: {a.reason}</span>}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <p className="small">Stays in the salary account: <strong>{naira(estimate.remainingKobo)}</strong></p>
            </>
          ) : (
            <p className="muted small center">No active rules: the whole amount stays in the salary account.</p>
          )}
          <p className="muted small center">The rules run straight away, exactly as for a real salary. The final result can differ if the user changes a rule first.</p>
          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" onClick={() => setStep("amount")} disabled={busy}>Back</button>
            <button type="button" className="btn-primary" onClick={pay} disabled={busy}>{busy ? "Paying…" : "Confirm payment"}</button>
          </div>
        </div>
      )}

      {step === "done" && result && (
        <div>
          <div className="approved-badge" aria-hidden="true">✓</div>
          <p className="center"><strong>{naira(result.amountKobo)}</strong> paid to {result.user}.</p>
          <p className="muted small center">
            {result.split?.status ? `Split: ${result.split.status.replace(/_/g, " ")}.` : "No split ran (the user has no active rules)."}
          </p>
          <p className="small center"><Link to="/admin/salary-payments?tab=runs" onClick={onClose}>See this run in Salary Payments ›</Link></p>
          <div className="modal-actions single">
            <button type="button" className="btn-primary" onClick={onClose}>Done</button>
          </div>
        </div>
      )}
    </Modal>
  );
}
