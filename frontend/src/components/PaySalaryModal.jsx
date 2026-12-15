import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { naira, toKobo } from "../format";
import Modal from "./Modal";
import ErrorList from "./ErrorList";

export default function PaySalaryModal({user, activeRules, onClose, provider="monnify"}) {
  const kora=provider==="kora";
  const navigate=useNavigate();
  const [amount,setAmount]=useState("");
  const [estimate,setEstimate]=useState(null);
  const [busy,setBusy]=useState(false);
  const [errors,setErrors]=useState([]);
  const lock=useRef(false);
  const step=estimate?"confirm":"amount";
  const amountKobo=toKobo(amount);
  const path="/api/admin/users/"+user.id+"/salary-";
  const rules=(estimate?.rules || activeRules).map(r=>({...r,destinationName:r.destination,
    destinationType:r.wallet_id?"wallet":"beneficiary"}));
  const preview={account:{number:user.account,bank:user.bank},eligible:rules.length>0 &&
    rules.every(r=>(r.wallet_id || (kora && r.beneficiary_id)) && !r.blocked_reason),reason:"Check active split destinations."};

  async function review(e) {
    e.preventDefault();
    if (busy) return;
    if (!amountKobo || (kora && amountKobo<10000) || amountKobo%100 || amountKobo>100000000)
      return setErrors([kora ? "Enter whole naira between 100 and 1,000,000." : "Enter whole naira between 1 and 1,000,000."]);
    setBusy(true);
    setErrors([]);
    try {
      const d=await api(path+"review",{method:"POST",body:{amount_kobo:amountKobo}});
      if ((d.provider || "monnify")!==provider)
        return setErrors(["Payment provider changed. Reload the profile."]);
      setEstimate({...d,key:crypto.randomUUID(),remainingKobo:d.remaining,
        allocations:d.rules.map(r=>({ruleId:r.id,actualKobo:r.planned,
          status:r.planned?"allocated":"skipped",reason:"No allocation"}))});
    } catch(err) { setErrors(err.messages || ["Unable to review salary."]); }
    finally { setBusy(false); }
  }

  async function pay() {
    if (lock.current) return;
    lock.current=true;
    setBusy(true);
    setErrors([]);
    try {
      const result=await api(path+"checkout",{method:"POST",body:{
        provider,amount_kobo:estimate.amount,review:estimate.review,confirmed:true,request_id:estimate.key
      }});
      if (kora) {
        if (result.provider!=="kora" || result.status!=="submitted") throw new Error();
        navigate("/admin/salary-payments?uid="+user.id+"&submitted=kora");
        return;
      }
      const url=new URL(result.url);
      if (url.origin!=="https://sandbox.sdk.monnify.com" || !url.pathname.startsWith("/checkout/"))
        throw new Error("Invalid checkout");
      window.location.assign(url.href);
    } catch(err) {
      setErrors(err.messages || [kora ? "Check Kora Pay-ins before retrying." : "Check Monnify before retrying."]);
      setBusy(false);
      lock.current=false;
    }
  }

  const ruleById = Object.fromEntries(rules.map((r) => [r.id, r]));

  return (
    <Modal title="Pay salary" subtitle={kora ? "Kora sandbox · Simulated bank deposit. No real money moves." : "Monnify sandbox · Use test cards only. This credits the demo ledger."} onClose={()=>{if(!busy)onClose();}} showLogo={false} wide className="pay-salary">
      {step === "amount" && (
        <form onSubmit={review} noValidate>
          <dl className="pc-details">
            <dt>Employee</dt><dd>{user.name}</dd>
            <dt>Salary account</dt>
            <dd>{preview?.account ? `${preview.account.number} · ${preview.account.bank}` : `${user.accountNumber || "–"} · ${user.bankName || ""}`}</dd>
          </dl>

          <h3 className="section-title">Active split rules <small className="muted">(they run in this order)</small></h3>
          {preview && rules.length === 0 && (
            <p className="muted small state-box">Activate a split rule before testing.</p>
          )}
          {rules.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead><tr><th scope="col">Priority</th><th scope="col">Rule</th><th scope="col">Amount</th><th scope="col">Destination</th></tr></thead>
                <tbody>
                  {rules.map((r) => (
                    <tr key={r.id}>
                      <td>{r.priority}</td><td>{r.name}</td><td>{r.fixed_kobo!=null ? naira(r.fixed_kobo) : (r.basis_points/100)+"%"}</td>
                      <td>{r.destinationName}<br /><small className="muted">{r.destinationType === "wallet" ? "Wallet" : "Beneficiary"}</small></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {preview && !preview.eligible && <div className="form-errors" role="alert"><p>Can't pay this user: {preview.reason}</p></div>}

          <label className="field"><span>Amount (₦)</span>
            <input value={amount} disabled={busy} onChange={(e) => setAmount(e.target.value)} inputMode="decimal" placeholder="e.g. 450000" />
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
          <p className="muted small center">Only verified deposits are credited. {kora && "Beneficiary transfers may remain pending during verification."} Active rules at confirmation time apply.</p>
          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" onClick={() => setEstimate(null)} disabled={busy}>Back</button>
            <button type="button" className="btn-primary" onClick={pay} disabled={busy}>{busy ? "Submitting…" : kora ? "Simulate salary deposit" : "Open test checkout"}</button>
          </div>
        </div>
      )}

    </Modal>
  );
}
