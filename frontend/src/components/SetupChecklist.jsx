import { useEffect, useState } from "react";
import { useAccountLookup } from "../hooks/useAccountLookup";
import Modal from "./Modal";
import Stepper from "./Stepper";
import ErrorList from "./ErrorList";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import { naira, toKobo, koboToInput, percentToBp } from "../format";
import { BANKS, BENEFICIARY_CATEGORIES, WALLET_CATEGORIES, WALLET_COLOURS as COLOURS } from "../constants";

const STEPS = [
  { title: "Income", text: "Who pays you and when" },
  { title: "Wallet", text: "Somewhere to put money aside" },
  { title: "Recipient", text: "Someone you pay (optional)" },
  { title: "Rule", text: "How your salary is split" },
];

// "Configure your Salary Partitions" (Figma Setup Checklist): 4 short steps.
// Each step saves straight away, so closing half-way never loses what was done.
export default function SetupChecklist({ onClose, onDone }) {
  const { user, reloadUser } = useAuth();
  const [step, setStep] = useState(0);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState({ walletId: null, beneficiaryId: null });

  // Runs one save; shows the server's messages if it fails
  async function run(work) {
    setErrors([]);
    setBusy(true);
    try {
      await work();
    } catch (err) {
      setErrors(err.messages || ["Something went wrong. Please try again."]);
    } finally {
      setBusy(false);
    }
  }

  function next() {
    setErrors([]);
    setStep(step + 1);
  }

  const props = { user, busy, run, next, errors, created, setCreated, reloadUser };

  return (
    <Modal title="Configure your Salary Partitions" subtitle="Set up how your salary is shared out each payday. It takes about 2 minutes."
      onClose={onClose} showLogo={false} wide>
      <div className="wizard">
        <Stepper steps={STEPS} current={step} label="Setup steps" />
        <div className="wizard-body">
          {step === 0 && <IncomeStep {...props} />}
          {step === 1 && <WalletStep {...props} />}
          {step === 2 && <RecipientStep {...props} />}
          {step === 3 && <RuleStep {...props} onDone={onDone} />}
          {step > 0 && (
            <button type="button" className="link small back-link" onClick={() => { setErrors([]); setStep(step - 1); }}>← Back</button>
          )}
        </div>
      </div>
    </Modal>
  );
}

// ---- Step 1: Income
function IncomeStep({ user, busy, run, next, errors, reloadUser }) {
  const [form, setForm] = useState({
    employer: user.employer || "",
    salary: koboToInput(user.monthlySalaryKobo),
    payday: user.expectedSalaryDay ? String(user.expectedSalaryDay) : "",
  });
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  function save(e) {
    e.preventDefault();
    run(async () => {
      await api("/api/me/income", {
        method: "PUT",
        body: { employer: form.employer, monthlySalaryKobo: toKobo(form.salary) || 0, expectedSalaryDay: Number(form.payday) || 0 },
      });
      await reloadUser();   // so the rule step can show "about ₦X of your salary"
      next();
    });
  }

  return (
    <form onSubmit={save} noValidate>
      <h3>Your income</h3>
      <p className="muted small">We use this to plan your splits and remind you around payday. Your real split always uses the salary that actually arrives.</p>
      <label className="field"><span>Employer</span>
        <input value={form.employer} onChange={update("employer")} placeholder="e.g. Talent Nation" />
      </label>
      <div className="field-row">
        <label className="field"><span>Monthly salary (₦)</span>
          <input value={form.salary} onChange={update("salary")} inputMode="decimal" placeholder="e.g. 450000" />
        </label>
        <label className="field"><span>Payday (day of month)</span>
          <input value={form.payday} onChange={update("payday")} inputMode="numeric" maxLength={2} placeholder="e.g. 25" />
        </label>
      </div>
      <ErrorList errors={errors} />
      <div className="modal-actions">
        <button type="submit" className="btn-primary" disabled={busy}>{busy ? "Saving…" : "Save & Continue"}</button>
      </div>
    </form>
  );
}

// ---- Step 2: Wallet
function WalletStep({ user, busy, run, next, errors, setCreated, created }) {
  const [form, setForm] = useState({ name: "", category: "Savings", target: "", noTarget: false, colour: COLOURS[0] });
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  function save(e) {
    e.preventDefault();
    run(async () => {
      const targetKobo = form.noTarget || form.target.trim() === "" ? null : toKobo(form.target);
      if (!form.noTarget && form.target.trim() !== "" && !targetKobo) throw { messages: ["Target must be a positive amount, e.g. 500000"] };
      const wallet = await api("/api/wallets", {
        method: "POST",
        body: { name: form.name, category: form.category, targetKobo, accentColor: form.colour },
      });
      setCreated({ ...created, walletId: wallet.id });
      next();
    });
  }

  return (
    <form onSubmit={save} noValidate>
      <h3>Create a wallet</h3>
      <p className="muted small">A wallet holds money for one purpose, like rent or savings. Your split rules fill it every payday.</p>
      <label className="field"><span>Wallet name</span>
        <input value={form.name} onChange={update("name")} placeholder="e.g. Rent" />
      </label>
      <label className="field"><span>Category</span>
        <select value={form.category} onChange={update("category")}>
          {WALLET_CATEGORIES.map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
      <label className="field"><span>Target amount (₦)</span>
        <input value={form.noTarget ? "" : form.target} onChange={update("target")} inputMode="decimal"
          placeholder="e.g. 500000" disabled={form.noTarget} />
      </label>
      <label className="checkbox">
        <input type="checkbox" checked={form.noTarget} onChange={(e) => setForm({ ...form, noTarget: e.target.checked })} />
        No target (the target only tracks progress; it never locks your money)
      </label>
      <fieldset className="field">
        <legend>Card colour</legend>
        <div className="swatches">
          {COLOURS.map((c) => (
            <button key={c} type="button" className="swatch" style={{ background: c }} aria-label={`Colour ${c}`}
              aria-pressed={form.colour === c} onClick={() => setForm({ ...form, colour: c })} />
          ))}
        </div>
      </fieldset>
      <ErrorList errors={errors} />
      <div className="modal-actions">
        {user.onboarding?.checklist.wallet && (
          <button type="button" className="btn-outline" onClick={next} disabled={busy}>Skip, I have wallets</button>
        )}
        <button type="submit" className="btn-primary" disabled={busy}>{busy ? "Saving…" : "Save & Continue"}</button>
      </div>
    </form>
  );
}

// ---- Step 3: Recipient (optional)
function RecipientStep({ busy, run, next, errors, setCreated, created }) {
  const [form, setForm] = useState({ bankCode: "058", accountNumber: "", name: "", category: "Family", narration: "" });
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const bank = BANKS.find((b) => b.code === form.bankCode);
  // Ask the bank whose account this is, as soon as there are 10 digits
  const { name: found, checking, problem } = useAccountLookup(form.bankCode, bank.name, form.accountNumber);

  function save(e) {
    e.preventDefault();
    run(async () => {
      if (!found) throw { messages: ["Enter a 10-digit account number and wait for the account name to appear."] };
      const saved = await api("/api/beneficiaries", {
        method: "POST",
        body: {
          name: form.name || found, category: form.category, bankCode: form.bankCode, bankName: bank.name,
          accountNumber: form.accountNumber, accountName: found, narration: form.narration || null,
        },
      });
      setCreated({ ...created, beneficiaryId: saved.id });
      next();
    });
  }

  return (
    <form onSubmit={save} noValidate>
      <h3>Add a recipient <span className="muted small">(optional)</span></h3>
      <p className="muted small">Someone you pay every month, like your landlord or family. Saving does not send any money.</p>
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
          <input value={form.name} onChange={update("name")} placeholder={found || "e.g. Landlord"} />
        </label>
        <label className="field"><span>Category</span>
          <select value={form.category} onChange={update("category")}>
            {BENEFICIARY_CATEGORIES.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
      </div>
      <label className="field"><span>Narration (optional)</span>
        <input value={form.narration} onChange={update("narration")} placeholder="e.g. Monthly rent" />
      </label>
      <ErrorList errors={errors} />
      <div className="modal-actions">
        <button type="button" className="btn-outline" onClick={next} disabled={busy}>Skip for now</button>
        <button type="submit" className="btn-primary" disabled={busy || !found}>{busy ? "Saving…" : "Save & Continue"}</button>
      </div>
    </form>
  );
}

// ---- Step 4: the first split rule
function RuleStep({ user, busy, run, errors, created, reloadUser, onDone }) {
  const [lists, setLists] = useState({ wallets: [], beneficiaries: [] });
  const [form, setForm] = useState({
    name: "", priority: "1",
    type: created.beneficiaryId && !created.walletId ? "beneficiary" : "wallet",
    destinationId: created.walletId || created.beneficiaryId || "",
    method: "percent", value: "",
  });
  const [draftNote, setDraftNote] = useState("");
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  // Load the wallets and recipients to choose from
  useEffect(() => {
    Promise.all([api("/api/wallets"), api("/api/beneficiaries")])
      .then(([wallets, beneficiaries]) => {
        setLists({ wallets, beneficiaries });
        setForm((f) => (f.destinationId ? f : { ...f, destinationId: wallets[0]?.id || "" }));
      })
      .catch(() => {});
  }, []);

  const options = form.type === "wallet" ? lists.wallets : lists.beneficiaries;
  const value = form.method === "fixed" ? toKobo(form.value) : percentToBp(form.value);
  const salary = user.monthlySalaryKobo;
  const preview = value && salary
    ? (form.method === "fixed" ? value : Math.floor((salary * value) / 10000))
    : null;

  async function finish() {
    await reloadUser();
    onDone();
  }

  function save(e) {
    e.preventDefault();
    run(async () => {
      if (!value) throw { messages: [form.method === "fixed" ? "Enter an amount, e.g. 50000" : "Enter a percentage, e.g. 20"] };
      const rule = await api("/api/rules", {
        method: "POST",
        body: { name: form.name, destinationType: form.type, destinationId: form.destinationId, method: form.method, value, priority: Number(form.priority) },
      });
      // Only verified users can switch a rule on; otherwise it waits as a draft
      if (user.kycStatus !== "approved") {
        return setDraftNote("Your rule is saved as a draft. It will switch on once your identity is verified.");
      }
      try {
        await api(`/api/rules/${rule.id}/activate`, { method: "POST" });
        await finish();
      } catch (err) {
        // e.g. all rules together would take more than 100% of salary
        setDraftNote(`Your rule is saved as a draft but couldn't be switched on: ${(err.messages || []).join(" ")} You can adjust it on the Split Rules page.`);
      }
    });
  }

  if (draftNote) {
    return (
      <div>
        <h3>Almost there</h3>
        <p className="form-info">{draftNote}</p>
        <button type="button" className="btn-primary" onClick={finish}>Go to Dashboard</button>
      </div>
    );
  }

  return (
    <form onSubmit={save} noValidate>
      <h3>Create your first split rule</h3>
      <p className="muted small">Each payday, this rule moves part of your salary to the destination you choose.</p>
      <div className="field-row">
        <label className="field"><span>Rule name</span>
          <input value={form.name} onChange={update("name")} placeholder="e.g. Rent 30%" />
        </label>
        <label className="field"><span>Priority (1 runs first)</span>
          <select value={form.priority} onChange={update("priority")}>
            {Array.from({ length: 10 }, (_, i) => <option key={i + 1}>{i + 1}</option>)}
          </select>
        </label>
      </div>
      <fieldset className="field">
        <legend>Send to</legend>
        <div className="segmented" role="group">
          {["wallet", "beneficiary"].map((t) => (
            <button key={t} type="button" aria-pressed={form.type === t}
              disabled={t === "beneficiary" && lists.beneficiaries.length === 0}
              onClick={() => {
                const list = t === "wallet" ? lists.wallets : lists.beneficiaries;
                const preferred = t === "wallet" ? created.walletId : created.beneficiaryId;
                setForm({ ...form, type: t, destinationId: preferred || list[0]?.id || "" });
              }}>
              {t === "wallet" ? "A wallet" : "A recipient"}
            </button>
          ))}
        </div>
      </fieldset>
      <label className="field"><span>{form.type === "wallet" ? "Wallet" : "Recipient"}</span>
        <select value={form.destinationId} onChange={update("destinationId")}>
          {options.length === 0 && <option value="">Nothing to choose yet</option>}
          {options.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      </label>
      <div className="field-row">
        <fieldset className="field">
          <legend>Amount type</legend>
          <div className="segmented" role="group">
            <button type="button" aria-pressed={form.method === "percent"} onClick={() => setForm({ ...form, method: "percent" })}>Percentage</button>
            <button type="button" aria-pressed={form.method === "fixed"} onClick={() => setForm({ ...form, method: "fixed" })}>Fixed amount</button>
          </div>
        </fieldset>
        <label className="field"><span>{form.method === "percent" ? "Percentage (%)" : "Amount (₦)"}</span>
          <input value={form.value} onChange={update("value")} inputMode="decimal" placeholder={form.method === "percent" ? "e.g. 30" : "e.g. 100000"} />
        </label>
      </div>
      {preview !== null && (
        <p className="form-info">About <strong>{naira(preview)}</strong> of your {naira(salary)} monthly salary.</p>
      )}
      <ErrorList errors={errors} />
      <div className="modal-actions">
        {user.onboarding?.checklist.rule && (
          <button type="button" className="btn-outline" onClick={finish} disabled={busy}>Skip, I have rules</button>
        )}
        <button type="submit" className="btn-primary" disabled={busy || !form.destinationId}>
          {busy ? "Saving…" : "Complete Setup & Launch Dashboard"}
        </button>
      </div>
    </form>
  );
}
