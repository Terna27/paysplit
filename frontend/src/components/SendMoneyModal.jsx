import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import StatusPill from "./StatusPill";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { BANKS } from "../constants";
import { naira, toKobo } from "../format";
import OtpForm from "./OtpForm";

// "Send money" from a wallet to a saved beneficiary or a new bank account.
// Steps: 1 fill in -> 2 review -> 3 result (success / failed / needs code / processing)
export default function SendMoneyModal({ wallet, onClose, onSent }) {
  const beneficiaries = useApi("/api/beneficiaries");
  const [to, setTo] = useState("saved");                    // "saved" or "new"
  const [beneficiaryId, setBeneficiaryId] = useState("");
  const [bankCode, setBankCode] = useState("058");
  const [accountNumber, setAccountNumber] = useState("");
  const [checkedName, setCheckedName] = useState("");       // name the bank gave back
  const [amount, setAmount] = useState("");
  const [narration, setNarration] = useState("");
  const [step, setStep] = useState("form");
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  // One id per "Send" press, made once: if the request is sent twice, the server creates ONE transfer
  const [requestId] = useState(() => crypto.randomUUID());

  const list = beneficiaries.data || [];
  const chosen = list.find((b) => b.id === beneficiaryId);
  const bank = BANKS.find((b) => b.code === bankCode);
  const amountKobo = toKobo(amount);

  async function checkAccount() {
    setErrors([]);
    setCheckedName("");
    setBusy(true);
    try {
      const found = await api("/api/transfers/check-account", {
        method: "POST", body: { bankCode, bankName: bank.name, accountNumber },
      });
      setCheckedName(found.accountName);
    } catch (err) {
      setErrors(err.messages);
    } finally {
      setBusy(false);
    }
  }

  function review(e) {
    e.preventDefault();
    const problems = [];
    if (to === "saved" && !chosen) problems.push("Choose who to send to");
    if (to === "new" && !checkedName) problems.push("Check the account first, so you know whose it is");
    if (!amountKobo) problems.push("Enter an amount in naira, e.g. 20000");
    else if (amountKobo > wallet.balanceKobo) problems.push(`That's more than ${wallet.name} holds (${naira(wallet.balanceKobo)})`);
    setErrors(problems);
    if (problems.length === 0) setStep("review");
  }

  async function send() {
    setErrors([]);
    setBusy(true);
    try {
      const body = { walletId: wallet.id, amountKobo, requestId, narration: narration.trim() || undefined };
      if (to === "saved") body.beneficiaryId = beneficiaryId;
      else body.newAccount = { bankCode, bankName: bank.name, accountNumber };
      setResult(await api("/api/transfers", { method: "POST", body }));
      setStep("result");
      onSent();
    } catch (err) {
      setErrors(err.messages);
      setStep("form");
    } finally {
      setBusy(false);
    }
  }

  const recipient = to === "saved"
    ? (chosen ? `${chosen.name} · ${chosen.bankName} ${chosen.accountNumberMasked}` : "")
    : `${checkedName} · ${bank?.name} ******${accountNumber.slice(-4)}`;

  return (
    <Modal title={`Send money from ${wallet.name}`} subtitle={`Available: ${naira(wallet.balanceKobo)}`} onClose={onClose} showLogo={false} wide>
      {step === "form" && (
        <form onSubmit={review} noValidate>
          <div className="segmented" role="group" aria-label="Send to">
            <button type="button" aria-pressed={to === "saved"} onClick={() => setTo("saved")}>Saved beneficiary</button>
            <button type="button" aria-pressed={to === "new"} onClick={() => setTo("new")}>New account</button>
          </div>

          {to === "saved" ? (
            <label className="field send-gap">
              <span>Send to</span>
              <select value={beneficiaryId} onChange={(e) => setBeneficiaryId(e.target.value)}>
                <option value="">{beneficiaries.loading ? "Loading…" : list.length ? "Choose a beneficiary" : "No beneficiaries yet: use New account"}</option>
                {list.map((b) => <option key={b.id} value={b.id}>{b.name} · {b.bankName} {b.accountNumberMasked}</option>)}
              </select>
            </label>
          ) : (
            <div className="send-gap">
              <div className="field-row">
                <label className="field">
                  <span>Bank</span>
                  <select value={bankCode} onChange={(e) => { setBankCode(e.target.value); setCheckedName(""); }}>
                    {BANKS.map((b) => <option key={b.code} value={b.code}>{b.name}</option>)}
                  </select>
                </label>
                <label className="field">
                  <span>Account number</span>
                  <input inputMode="numeric" maxLength={10} value={accountNumber}
                    onChange={(e) => { setAccountNumber(e.target.value.replace(/\D/g, "")); setCheckedName(""); }} />
                </label>
              </div>
              {checkedName ? (
                <p className="form-info">✓ This account belongs to <strong>{checkedName}</strong>. It will be saved to your beneficiaries.</p>
              ) : (
                <button type="button" className="btn-outline" disabled={busy || accountNumber.length !== 10} onClick={checkAccount}>
                  {busy ? "Checking…" : "Check account"}
                </button>
              )}
            </div>
          )}

          <div className="field-row send-gap">
            <label className="field">
              <span>Amount (₦)</span>
              <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="20000" />
            </label>
            <label className="field">
              <span>Note (optional)</span>
              <input maxLength={60} value={narration} onChange={(e) => setNarration(e.target.value)} placeholder="e.g. Upkeep" />
            </label>
          </div>

          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn-primary">Review</button>
          </div>
        </form>
      )}

      {step === "review" && (
        <div>
          <dl className="details">
            <dt>From</dt><dd>{wallet.name}</dd>
            <dt>To</dt><dd>{recipient}</dd>
            <dt>Amount</dt><dd><strong>{naira(amountKobo)}</strong></dd>
            {narration.trim() && (<><dt>Note</dt><dd>{narration.trim()}</dd></>)}
          </dl>
          <p className="muted small">The money leaves {wallet.name} straight away. If the bank can't complete the transfer, it comes back automatically.</p>
          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" onClick={() => setStep("form")}>Back</button>
            <button type="button" className="btn-primary" disabled={busy} onClick={send}>{busy ? "Sending…" : `Send ${naira(amountKobo)}`}</button>
          </div>
        </div>
      )}

      {step === "result" && result && (
        <div className="send-result">
          <StatusPill status={result.status} />
          {result.status === "success" && <p><strong>{naira(result.amountKobo)}</strong> sent to {result.beneficiary.name}.</p>}
          {result.status === "failed" && (
            <p>The transfer didn't go through ({result.failureReason}). <strong>{naira(result.amountKobo)}</strong> is back in {wallet.name}.</p>
          )}
          {(result.status === "pending" || result.status === "retrying") && (
            <p>The bank is still processing this transfer. We'll update it automatically; you can also press "Check status" under Outgoing transfers.</p>
          )}
          {result.status === "awaiting_otp" && (
            <OtpForm transferId={result.id} onDone={(t) => { setResult(t); onSent(); }} />
          )}
          <div className="modal-actions single">
            <button type="button" className="btn-primary" onClick={onClose}>Done</button>
          </div>
        </div>
      )}
    </Modal>
  );
}
