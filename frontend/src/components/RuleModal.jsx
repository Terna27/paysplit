import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../AuthContext";
import { toKobo, koboToInput, percentToBp, ruleAmount, naira } from "../format";
import Modal from "./Modal";
import ErrorBox from "./ErrorBox";
import ErrorList from "./ErrorList";

// Create (ruleId empty) or reconfigure (ruleId given) a split rule, in a pop-up.
// onDone() is called when it's saved or closed.
export default function RuleModal({ ruleId, onDone }) {
  const existing = useApi(ruleId ? `/api/rules/${ruleId}` : null);
  const wallets = useApi("/api/wallets");
  const beneficiaries = useApi("/api/beneficiaries");

  const loading = (ruleId && existing.loading) || wallets.loading || beneficiaries.loading;
  const error = existing.error || wallets.error || beneficiaries.error;

  return (
    <Modal title={ruleId ? "Reconfigure rule" : "Create split rule"} subtitle="Rules run in priority order (1 first) each time your salary is confirmed."
      onClose={onDone} showLogo={false}>
      {loading && <p className="muted">Loading…</p>}
      {error && <ErrorBox error={error} />}
      {!loading && !error && (
        <RuleForm existing={ruleId ? existing.data : null} wallets={wallets.data} beneficiaries={beneficiaries.data} onDone={onDone} />
      )}
    </Modal>
  );
}

function RuleForm({ existing, wallets, beneficiaries, onDone }) {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const editing = Boolean(existing);
  const requirement = !user.kycComplete
    ? "Complete identity and liveness verification to activate this rule."
    : user.accountStatus !== "active"
      ? "Your identity is verified. You need an active salary account to activate this rule."
      : "";

  const [form, setForm] = useState({
    name: existing?.name || "",
    destinationType: existing?.destinationType || params.get("destinationType") || "wallet",
    destinationId: existing?.destinationId || params.get("destinationId") || "",
    method: existing?.method || "percent",
    value: existing ? (existing.method === "fixed" ? koboToInput(existing.value) : String(existing.value / 100)) : "",
    priority: existing?.priority || 1,
  });
  const [step, setStep] = useState("edit");   // edit -> review
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  const options = form.destinationType === "wallet" ? wallets : beneficiaries;
  const destination = [...wallets, ...beneficiaries].find((d) => d.id === form.destinationId);
  const value = form.method === "fixed" ? toKobo(form.value) : percentToBp(form.value);
  const salary = user.monthlySalaryKobo;
  const estimate = value && salary ? (form.method === "fixed" ? value : Math.floor((salary * value) / 10000)) : null;

  function review(e) {
    e.preventDefault();
    const problems = [];
    if (!form.name.trim()) problems.push("Give the rule a name");
    if (form.method === "percent" && value > 10000) problems.push("Percentage cannot exceed 100");
    if (!form.destinationId) problems.push("Choose a destination");
    if (!value || value <= 0) problems.push(form.method === "fixed" ? "Enter an amount, e.g. 80000" : "Enter a percentage between 0 and 100");
    setErrors(problems);
    if (problems.length === 0) setStep("review");
  }

  // activate = false -> "Save paused"; true -> "Save & Activate"
  async function save(activate) {
    setErrors([]);
    setBusy(true);
    try {
      const rule = editing
        ? await api(`/api/rules/${existing.id}`, {
          method: "PUT", body: { destinationType: form.destinationType, destinationId: form.destinationId, name: form.name, method: form.method, value, priority: Number(form.priority) },
        })
        : await api("/api/rules", {
          method: "POST",
          body: { name: form.name, destinationType: form.destinationType, destinationId: form.destinationId,
                  method: form.method, value, priority: Number(form.priority) },
        });
      if (activate && rule.status !== "active") {
        try {
          await api(`/api/rules/${rule.id}/activate`, { method: "POST", body: rule });
        } catch (err) {
          // Saved, but couldn't switch on (e.g. rules would take more than 100%)
          setStep("edit");
          setErrors([`Saved as a paused rule, but it couldn't be activated: ${(err.messages || []).join(" ")}`]);
          return;
        }
      }
      onDone();
    } catch (err) {
      setStep("edit");
      setErrors(err.messages || ["Couldn't save the rule."]);
    } finally {
      setBusy(false);
    }
  }

  if (step === "review") {
    return (
      <div>
        <h3 className="step-heading">Review your rule</h3>
        <dl className="pc-details">
          <dt>Name</dt><dd>{form.name}</dd>
          <dt>Destination</dt><dd>{destination?.name} ({form.destinationType})</dd>
          <dt>Amount</dt><dd>{ruleAmount({ method: form.method, value })}</dd>
          {estimate !== null && <><dt>On your usual salary</dt><dd>about {naira(estimate)}</dd></>}
          <dt>Priority</dt><dd>{form.priority} {Number(form.priority) === 1 ? "(runs first)" : ""}</dd>
        </dl>
        <p className="muted small">Saving pauses this rule unless you choose Save & Activate. Unverified beneficiaries cannot be activated. Rules only run when a salary is confirmed. If there isn't enough left for this rule's full amount, it is skipped, never partly paid.</p>
        {requirement && <p className="form-info" role="status">
          {requirement} You can save this rule as paused.{" "}
          <Link to="/kyc" target="_blank" rel="noopener noreferrer">
            {user.kycComplete ? "Check salary account" : "Check verification"} (opens in a new tab)
          </Link> After setup, refresh this page and reopen the saved rule.
        </p>}
        <ErrorList errors={errors} />
        <div className="modal-actions three">
          <button type="button" className="btn-ghost" onClick={() => setStep("edit")}>Back</button>
          <button type="button" className="btn-outline" onClick={() => save(false)} disabled={busy}>Save paused</button>
          {(            <button type="button" className="btn-primary" onClick={() => save(true)} disabled={busy || Boolean(requirement) || destination?.paymentEligible === false}
              title={requirement || undefined}>{busy ? "Saving…" : "Save & Activate"}</button>
          )}
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={review} noValidate>
      <div className="field-row">
        <label className="field"><span>Rule name</span>
          <input value={form.name} onChange={update("name")} placeholder="e.g. Monthly rent" />
        </label>
        <label className="field"><span>Priority (1 runs first)</span>
          <select value={form.priority} onChange={update("priority")}>
            {Array.from({ length: 10 }, (_, i) => i + 1).map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </label>
      </div>

      <fieldset className="field" disabled={editing}>
        <legend>Destination type</legend>
        <div className="segmented wide">
          {["wallet", "beneficiary"].map((t) => (
            <button key={t} type="button" aria-pressed={form.destinationType === t}
              onClick={() => setForm({ ...form, destinationType: t, destinationId: "" })}>
              {t === "wallet" ? "Wallet" : "Beneficiary"}
            </button>
          ))}
        </div>
      </fieldset>

      <label className="field"><span>{form.destinationType === "wallet" ? "Wallet" : "Beneficiary"}</span>
        <select value={form.destinationId} onChange={update("destinationId")} disabled={editing}>
          <option value="">Choose…</option>
          {options.map((d) => (
            <option key={d.id} value={d.id} disabled={!editing && Boolean(d.ruleId)}>
              {d.name}{!editing && d.ruleId ? " (already has a rule)" : ""}
            </option>
          ))}
        </select>
      </label>
      {options.length === 0 && (
        <p className="field-hint">
          No {form.destinationType === "wallet" ? "wallets" : "beneficiaries"} yet.{" "}
          <Link to={form.destinationType === "wallet" ? "/wallets?new=1" : "/wallets?tab=beneficiaries&new=1"}>Create one first</Link>
        </p>
      )}

      <div className="field-row">
        <fieldset className="field">
          <legend>How much</legend>
          <div className="segmented wide">
            {[["percent", "Percentage"], ["fixed", "Fixed amount"]].map(([m, label]) => (
              <button key={m} type="button" aria-pressed={form.method === m} onClick={() => setForm({ ...form, method: m, value: "" })}>{label}</button>
            ))}
          </div>
        </fieldset>
        <label className="field"><span>{form.method === "fixed" ? "Amount (₦)" : "Percentage of salary (%)"}</span>
          <input value={form.value} onChange={update("value")} inputMode="decimal" placeholder={form.method === "fixed" ? "e.g. 80000" : "e.g. 20"} />
        </label>
      </div>
      {estimate !== null && <p className="form-info">About <strong>{naira(estimate)}</strong> of your {naira(salary)} monthly salary.</p>}
      {form.method === "percent" && <p className="field-hint">Percentages are always taken from the full salary, not from what's left.</p>}

      <ErrorList errors={errors} />
      <div className="modal-actions">
        <button type="button" className="btn-outline" onClick={onDone}>Cancel</button>
        <button type="submit" className="btn-primary">Review</button>
      </div>
    </form>
  );
}
