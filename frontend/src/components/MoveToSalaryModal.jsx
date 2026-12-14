import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import { api } from "../api";
import { naira, toKobo, koboToInput } from "../format";

// "Move to salary account" (PRD FR-11), in two steps:
//   1. amount   2. confirm: from, to, amount, fee, balance after   (then a short "done")
// The money stays inside PaySplit, so it's instant and free.
export default function MoveToSalaryModal({ wallet, onClose, onMoved }) {
  const [amount, setAmount] = useState("");
  const [step, setStep] = useState("amount");
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [requestId, setRequestId] = useState(null);   // made on the confirm step: one move per confirmation

  const amountKobo = toKobo(amount);
  const [preview,setPreview] = useState(null);
  const accountLabel = preview ? preview.bank_name + " " + preview.account_number : "Your salary account";
  async function next(e) {
    e.preventDefault();
    if (!amountKobo) return setErrors(["Enter an amount in naira, e.g. 20000"]);
    if (amountKobo > wallet.balanceKobo) return setErrors([`That's more than ${wallet.name} holds (${naira(wallet.balanceKobo)})`]);
    setErrors([]);
    setBusy(true);
    try {
      const review = await api("/api/wallets/" + wallet.id + "/review", {method:"POST",body:{amountKobo}});
      setPreview(review);
      setRequestId(crypto.randomUUID());
      setStep("confirm");
    } catch (err) { setErrors(err.messages || ["Could not load preview."]); }
    finally { setBusy(false); }
  }

  async function confirm() {
    setErrors([]);
    setBusy(true);
    try {
      setResult(await api(`/api/wallets/${wallet.id}/move`, { method: "POST", body: { amountKobo, requestId, preview, confirmed:true } }));
      setStep("done");
      onMoved();
    } catch (err) {
      setErrors(err.messages);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Move to salary account" subtitle={`From ${wallet.name} · Available: ${naira(wallet.balanceKobo)}`} onClose={onClose} showLogo={false}>
      {step === "amount" && (
        <form onSubmit={next} noValidate>
          <label className="field">
            <span>Amount (₦)</span>
            <input inputMode="decimal" disabled={busy} value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="20000" />
          </label>
          <button type="button" className="link" disabled={busy} onClick={() => setAmount(koboToInput(wallet.balanceKobo))}>
            Move everything ({naira(wallet.balanceKobo)})
          </button>
          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" onClick={onClose}>Cancel</button>
            <button type="submit" disabled={busy} className="btn-primary">Continue</button>
          </div>
        </form>
      )}

      {step === "confirm" && (
        <div>
          <dl className="details">
            <dt>From</dt><dd>{wallet.name}</dd>
            <dt>To</dt><dd>{accountLabel}</dd>
            <dt>Amount</dt><dd><strong>{naira(amountKobo)}</strong></dd>
            <dt>Fee</dt><dd>₦0.00 (moves inside PaySplit are free)</dd>
            <dt>{wallet.name} after</dt><dd>{naira(preview.available_kobo - amountKobo)}</dd>
          </dl>
          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" disabled={busy} onClick={() => setStep("amount")}>Back</button>
            <button type="button" className="btn-primary" disabled={busy} onClick={confirm}>
              {busy ? "Moving…" : `Move ${naira(amountKobo)}`}
            </button>
          </div>
        </div>
      )}

      {step === "done" && result && (
        <div className="send-result">
          <span className="pill pill-success">Moved</span>
          <p><strong>{naira(result.amountKobo)}</strong> is now in your salary account.</p>
          <p>Reference {result.transactionId}</p>
          <div className="modal-actions single">
            <button type="button" className="btn-primary" onClick={onClose}>Done</button>
          </div>
        </div>
      )}
    </Modal>
  );
}
