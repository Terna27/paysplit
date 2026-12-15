import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { BENEFICIARY_CATEGORIES } from "../constants";

// Add a beneficiary. The server checks the account format. Saving never sends money.
export default function BeneficiaryForm({ onClose, onSaved }) {
  const [form, setForm] = useState({ name: "", category: "Family", bankCode: "", accountNumber: "", narration: "" });
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const banks = useApi("/api/beneficiaries/banks");
  const sandbox = banks.data?.find(b => b.code === form.bankCode)?.sandboxTest;
  const ready = form.name.trim() && form.bankCode && /^[0-9]{10}$/.test(form.accountNumber);

  async function save(createRule) {
    setErrors([]);
    if (!ready || busy) return;
    setBusy(true);
    try {
      const saved = await api("/api/beneficiaries", {
        method: "POST",
        body: {
          name: form.name.trim(), category: form.category, bankCode: form.bankCode,
          accountNumber: form.accountNumber, narration: form.narration || null,
        },
      });
      onSaved(saved, { createRule });
    } catch (err) {
      setErrors(err.messages || ["Couldn't save the beneficiary."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Add a beneficiary" subtitle="Someone you pay regularly. Saving does not send any money." onClose={onClose} showLogo={false}>
      <form onSubmit={(e) => { e.preventDefault(); save(false); }} noValidate>
        <div className="field-row">
          <label className="field"><span>Bank</span>
            <select value={form.bankCode} onChange={update("bankCode")}>
              <option value="">Choose a bank</option>
              {(banks.data || []).map((b) => <option key={b.code} value={b.code}>{b.name}</option>)}
            </select>
          </label>
          <label className="field"><span>Account number</span>
            <input value={form.accountNumber} inputMode="numeric" maxLength={10} placeholder="10 digits"
              onChange={(e) => setForm({ ...form, accountNumber: e.target.value.replace(/\D/g, "") })} />
          </label>
        </div>
        <p className="name-check" aria-live="polite">
          {banks.error ? <button type="button" onClick={banks.reload}>Retry loading banks</button> :
            sandbox ? "Kora test mode. Enter 0000000000 for a simulated " + (form.bankCode==="033" ? "successful UBA transfer." : "failed Wema transfer.") :
            "Saving checks the account format. Payments require separate bank verification."}
        </p>
        <div className="field-row">
          <label className="field"><span>Nickname</span>
            <input value={form.name} onChange={update("name")} placeholder="e.g. Mum" />
          </label>
          <label className="field"><span>Category</span>
            <select value={form.category} onChange={update("category")}>
              {BENEFICIARY_CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
        </div>
        <label className="field"><span>Narration (optional)</span>
          <input value={form.narration} onChange={update("narration")} placeholder="e.g. Monthly support" />
        </label>
        <ErrorList errors={errors} />
        <div className="modal-actions">
          <button type="submit" className="btn-outline" disabled={busy || !ready}>Save Beneficiary</button>
          <button type="button" className="btn-primary" disabled={busy || !ready} onClick={() => save(true)}>Save &amp; Create Rule</button>
        </div>
      </form>
    </Modal>
  );
}
