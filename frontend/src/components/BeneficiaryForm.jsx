import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";
import { api } from "../api";
import { useAccountLookup } from "../hooks/useAccountLookup";
import { BANKS, BENEFICIARY_CATEGORIES } from "../constants";

// Add a beneficiary. The bank confirms the account name first. Saving never sends money.
export default function BeneficiaryForm({ onClose, onSaved }) {
  const [form, setForm] = useState({ name: "", category: "Family", bankCode: "058", accountNumber: "", narration: "" });
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const bank = BANKS.find((b) => b.code === form.bankCode);
  const { name: found, checking, problem } = useAccountLookup(form.bankCode, bank.name, form.accountNumber);

  async function save(createRule) {
    setErrors([]);
    if (!found) return setErrors(["Enter a 10-digit account number and wait for the account name to appear."]);
    setBusy(true);
    try {
      const saved = await api("/api/beneficiaries", {
        method: "POST",
        body: {
          name: form.name || found, category: form.category, bankCode: form.bankCode, bankName: bank.name,
          accountNumber: form.accountNumber, accountName: found, narration: form.narration || null,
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
              {BANKS.map((b) => <option key={b.code} value={b.code}>{b.name}</option>)}
            </select>
          </label>
          <label className="field"><span>Account number</span>
            <input value={form.accountNumber} inputMode="numeric" maxLength={10} placeholder="10 digits"
              onChange={(e) => setForm({ ...form, accountNumber: e.target.value.replace(/\D/g, "") })} />
          </label>
        </div>
        <p className="name-check" aria-live="polite">
          {checking && <span className="muted">Checking account…</span>}
          {found && <span className="good">✓ {found}</span>}
          {problem && <span className="bad">{problem}</span>}
        </p>
        <div className="field-row">
          <label className="field"><span>Nickname</span>
            <input value={form.name} onChange={update("name")} placeholder={found || "e.g. Mum"} />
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
          <button type="submit" className="btn-outline" disabled={busy || !found}>Save Beneficiary</button>
          <button type="button" className="btn-primary" disabled={busy || !found} onClick={() => save(true)}>Save &amp; Create Rule</button>
        </div>
      </form>
    </Modal>
  );
}
