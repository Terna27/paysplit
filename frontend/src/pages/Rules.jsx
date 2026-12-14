import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams, useMatch } from "react-router-dom";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { naira, shortDate, ruleAmount, calendarDate } from "../format";
import RuleModal from "../components/RuleModal";
import StatusPill from "../components/StatusPill";
import ErrorBox from "../components/ErrorBox";
import ErrorList from "../components/ErrorList";

// ---- Run Now: review what would happen, then confirm (PRD FR-18)
function RunNow({ onDone }) {
  const { data, error, loading, reload } = useApi("/api/splits/run-now");
  const [result, setResult] = useState(null);
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function confirm() {
    setErrors([]);
    setBusy(true);
    try {
      setResult(await api("/api/splits/run-now", { method: "POST", body:{preview:data.preview,confirmed:true} }));
      reload();
      onDone();
    } catch (err) {
      setErrors(err.messages || ["Couldn't run the split."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card" id="run-now">
      <h2>Run Now</h2>
      {loading && <p className="muted">Checking for unsplit salary…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {result && (
        <div className="form-info" role="status">
          Split done: {naira(result.totalAllocated)} allocated, {naira(result.remaining)} stays in your salary account.{" "}
          <Link to={`/splits/${result.executionId}`}>See breakdown</Link>
        </div>
      )}
      {data && !data.available && !result && <p className="muted">{data.message}</p>}
      {data && data.available && !loading && (
        <>
          <p>Salary of <strong>{naira(data.preview.salaryKobo)}</strong> has {naira(data.preview.availableKobo)} available for splitting. Review before confirming:</p>
          {data.preview.status === "no_active_rules" ? (
            <p className="muted">You have no active rules, so nothing would be allocated. <Link to="/rules/new">Create a rule</Link></p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th scope="col">Rule</th><th scope="col">Destination</th><th scope="col">Result</th><th scope="col" className="num">Amount</th></tr></thead>
                <tbody>
                  {data.preview.allocations.map((a) => (
                    <tr key={a.ruleId}>
                      <td>{a.ruleName}</td>
                      <td>{a.destinationName}</td>
                      <td>{a.status === "allocated" ? <StatusPill status="success" /> : <><StatusPill status="skipped" /><br /><small className="muted">{a.reason}</small></>}</td>
                      <td className="num">{naira(a.actual)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="muted small">{naira(data.preview.remaining)} would stay in your salary account.</p>
          <ErrorList errors={errors} />
          <button type="button" className="btn-primary" onClick={confirm} disabled={busy || !data.preview.canExecute }>
            {busy ? "Splitting…" : "Confirm and split now"}
          </button>
        </>
      )}
    </article>
  );
}

// ---- Past splits (PRD FR-20)
function SplitHistory({ version }) {
  const { data, error, loading, reload } = useApi(`/api/splits?limit=10&v=${version}`);
  return (
    <article className="card">
      <h2>Split history</h2>
      {loading && <p className="muted">Loading…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && data.items.length === 0 && <p className="muted state-box">No splits yet. They appear here after your salary arrives.</p>}
      {data && data.items.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">Date</th><th scope="col" className="num">Salary</th><th scope="col" className="num">To wallets</th><th scope="col" className="num">To beneficiaries</th><th scope="col" className="num">Remaining</th><th scope="col">Status</th></tr></thead>
            <tbody>
              {data.items.map((s) => (
                <tr key={s.id}>
                  <td><Link to={`/splits/${s.id}`}>{shortDate(s.createdAt)}</Link><br /><small className="muted">{s.trigger === "manual" ? "Run Now" : s.trigger === "auto" ? "Automatic" : "Test pay-in"}</small></td>
                  <td className="num">{naira(s.salaryKobo)}</td>
                  <td className="num">{naira(s.toWalletsKobo)}</td>
                  <td className="num">{naira(s.toBeneficiariesKobo)}{s.pendingKobo > 0 && <><br /><small className="muted">+{naira(s.pendingKobo)} pending</small></>}</td>
                  <td className="num">{naira(s.remainingKobo)}</td>
                  <td><StatusPill status={s.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </article>
  );
}

// Colours for the allocation bar (rule 1, rule 2, ...); grey = stays in the salary account
const RULE_COLOURS = ["#0b9cf5", "#9333ea", "#16a34a", "#ea580c", "#db2777", "#0d9488", "#ca8a04", "#2563eb", "#e11d48", "#7c3aed"];

// ---- Baseline card (Figma): how the usual salary would be shared out by the ACTIVE rules
function Baseline({ version, colourOf }) {
  const dashboard = useApi(`/api/dashboard?v=${version}`);
  const [example, setExample] = useState("");
  const salary = example ? Math.round(Number(example)*100) : dashboard.data?.salaryReceivedThisMonthKobo;
  const preview = useApi(salary ? "/api/rules/preview?salaryKobo=" + salary + "&v=" + version : null);
  const allocations = salary ? (preview.data?.allocations || []).filter((a) => a.status === "allocated") : [];
  const remaining = salary && preview.data ? preview.data.remaining : 0;

  return (
    <section className="card baseline">
      <div className="baseline-figures">
        <div>
          <h2>Salary simulation</h2>
          <p className="big">{salary ? naira(salary) : "Not set"}</p>
          <form onSubmit={e=>{e.preventDefault(); setExample(e.currentTarget.elements.amount.value);}}>
            <label className="field">Example salary (₦)<input name="amount" type="number" min="0.01" step="0.01" placeholder="Use this month’s deposits" /></label>
            <button className="btn-outline" type="submit">Preview only</button>
          </form>
          {preview.error && <ErrorBox error={preview.error} onRetry={preview.reload}/>}
        </div>
        <div>
          <h2>Allocated This Month</h2>
          <p className="big">{naira(dashboard.data?.allocatedThisMonthKobo || 0)}</p>
          <p className="muted small">From salary actually received this month</p>
        </div>
        <div>
          <h2>Stays in salary account</h2>
          <p className="big">{salary && preview.data ? naira(remaining) : "–"}</p>
          <p className="muted small">After all active rules</p>
        </div>
      </div>

      {salary > 0 && preview.data && (
        <>
          <div className="alloc-bar" role="img"
            aria-label={allocations.map((a) => `${a.ruleName} ${naira(a.actual)}`).join(", ") + `, remaining ${naira(remaining)}`}>
            {allocations.map((a) => (
              <span key={a.ruleId} style={{ width: `${(a.actual * 100) / salary}%`, background: colourOf(a.ruleId) }} />
            ))}
            <span style={{ width: `${(remaining * 100) / salary}%` }} className="rest" />
          </div>
          <ul className="alloc-legend">
            {allocations.map((a) => (
              <li key={a.ruleId}><span className="dot" style={{ background: colourOf(a.ruleId) }} />{a.ruleName} · {naira(a.actual)}</li>
            ))}
            <li><span className="dot rest" />Remaining · {naira(remaining)}</li>
          </ul>
          {preview.data?.allocations.some((a) => a.status !== "allocated") && (
            <p className="form-info small">Some rules would be skipped on this salary because there isn't enough left after higher-priority rules.</p>
          )}
        </>
      )}
    </section>
  );
}

// ---- Next expected salary and split dates (PRD FR-08). Estimates from the payday the user set;
// a split only ever runs after salary is actually confirmed, never just because the date arrives.
function NextDates({ version }) {
  const { data: d } = useApi(`/api/dashboard?v=${version}`);
  if (!d) return null;
  if (!d.expectedSalaryDay) {
    return (
      <p className="card next-dates muted small">
        Set your payday to see when your next salary and split are expected. <Link to="/profile">Set payday</Link>
      </p>
    );
  }
  return (
    <section className="card next-dates" aria-label="Next expected dates">
      <div>
        <small className="muted">Next expected salary</small>
        <strong>{calendarDate(d.nextExpectedSalaryDate)}</strong>
        <small className="muted">Estimate, from your payday (day {d.expectedSalaryDay})</small>
      </div>
      <div>
        <small className="muted">Next expected split</small>
        <strong>{d.nextSplitRunDate ? calendarDate(d.nextSplitRunDate) : "–"}</strong>
        <small className="muted">{d.nextSplitRunDate ? "Runs only after salary is confirmed" : "Activate a rule to schedule splits"}</small>
      </div>
      <div>
        <small className="muted">This month's salary</small>
        <strong>{d.salaryStatusThisMonth === "received" ? <span className="pill pill-success">Received</span> : <span className="pill pill-pending">Still awaited</span>}</strong>
        <small className="muted">{d.salaryStatusThisMonth === "received" ? "Confirmed in your salary account" : "No split has run for it yet"}</small>
      </div>
    </section>
  );
}

export default function Rules() {
  const navigate = useNavigate();
  const location = useLocation();
  // Coming from the dashboard's "Review & Run Now": scroll to the Run Now card
  useEffect(() => {
    if (location.hash === "#run-now") document.getElementById("run-now")?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [location.hash]);
  const { id: editId } = useParams();
  const [params] = useSearchParams();
  const creating = Boolean(useMatch("/rules/new"));
  const [filter, setFilter] = useState("all");
  const [version, setVersion] = useState(0);
  const [errors, setErrors] = useState([]);
  const path = filter === "all" ? "/api/rules" : `/api/rules?status=${filter}`;
  const { data, error, loading, reload } = useApi(`${path}${path.includes("?") ? "&" : "?"}v=${version}`);
  const all = useApi(`/api/rules?status=active&v=${version}`);

  // Each ACTIVE rule keeps the same colour in the bar and in the list
  const activeIds = (all.data || []).map((r) => r.id);
  const colourOf = (ruleId) => {
    const i = activeIds.indexOf(ruleId);
    return i === -1 ? "#cbd5e1" : RULE_COLOURS[i % RULE_COLOURS.length];
  };

  // The pop-up lives at /rules/new and /rules/:id/edit, so other pages can link straight to it.
  // "?from=" says where to go back to afterwards (e.g. the wallet page).
  function closeModal() {
    setVersion((v) => v + 1);
    navigate(params.get("from") || "/rules");
  }

  async function act(rule, action) {
    setErrors([]);
    if (action === "activate" && !window.confirm("Activate " + rule.name + " for " + rule.destinationName + " at " + ruleAmount(rule) + " with priority " + rule.priority + "?")) return;
    if (action === "delete" && !window.confirm(`Delete the rule "${rule.name}"? Past splits keep their records.`)) return;
    try {
      if (action === "delete") await api(`/api/rules/${rule.id}`, { method: "DELETE" });
      else await api(`/api/rules/${rule.id}/${action}`, { method: "POST", body: rule });
      setVersion((v) => v + 1);
    } catch (err) {
      setErrors(err.messages || ["That didn't work. Please try again."]);
    }
  }

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Split Rules</h1>
          <p className="muted">Rules run in priority order (1 first) when your salary is confirmed.</p>
        </div>
        <div className="page-actions">
          <Link to="/rules/new" className="btn-primary">+ Create Rule</Link>
        </div>
      </div>

      <NextDates version={version} />

      <Baseline version={version} colourOf={colourOf} />

      <div className="grid-2">
        <article className="card">
          <div className="card-head wrap">
            <h2>Your rules</h2>
            <div className="segmented" role="group" aria-label="Filter rules">
              {["all", "active", "paused"].map((f) => (
                <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}>
                  {f[0].toUpperCase() + f.slice(1)}
                </button>
              ))}
            </div>
          </div>
          <ErrorList errors={errors} />
          {loading && <p className="muted">Loading rules…</p>}
          {error && <ErrorBox error={error} onRetry={reload} />}
          {data && data.length === 0 && (
            <p className="muted state-box">No {filter === "all" ? "" : filter} rules. <Link to="/rules/new">Create a rule</Link></p>
          )}
          {data && data.length > 0 && (
            <ul className="rule-list">
              {data.map((r) => (
                <li key={r.id} style={{ "--rule": colourOf(r.id) }}>
                  <span className="priority" aria-label={`Priority ${r.priority}`}>{r.priority}</span>
                  <div className="rule-main">
                    <strong>{r.name}</strong>{r.blockedReason && <small>{r.blockedReason}</small>}
                    <span className="muted small">{ruleAmount(r)} → {r.destinationName} ({r.destinationType})</span>
                  </div>
                  <StatusPill status={r.status} />
                  <div className="rule-actions">
                    {r.status !== "active" && <button type="button" className="btn-ghost" disabled={Boolean(r.blockedReason)} title={r.blockedReason || ""} onClick={() => act(r, "activate")}>Activate</button>}
                    {r.status === "active" && <button type="button" className="btn-ghost" onClick={() => act(r, "pause")}>Pause</button>}
                    <Link to={`/rules/${r.id}/edit`} className="btn-ghost">Edit</Link>
                    <button type="button" className="btn-ghost danger" onClick={() => act(r, "delete")}>Delete</button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </article>
        <RunNow onDone={() => setVersion((v) => v + 1)} />
      </div>

      <SplitHistory version={version} />

      {(creating || editId) && <RuleModal key={editId || "new"} ruleId={editId} onDone={closeModal} />}
    </div>
  );
}
