import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { naira, ruleAmount } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import StatusPill from "../../components/StatusPill";
import Modal from "../../components/Modal";
import { SearchIcon } from "../../components/Icons";

// Salary Payments (PRD FR-31 and FR-32), two tabs:
//   All payments:        every salary payment on PaySplit, with search and filters
//   Admin pay-in runs:   every test pay-in an admin sent (who, when, amount, reference, result)
// Opening a payment shows its Monnify reference, the salary account and the split it triggered.
const STATUSES = [["", "All statuses"], ["confirmed", "Confirmed"], ["pending", "Pending"], ["failed", "Failed"]];
const EMPTY = { search: "", status: "", from: "", to: "" };

// "13 Dec 2026, 5:46 am" in Lagos time
const dateTime = (iso) => new Intl.DateTimeFormat("en-NG", {
  timeZone: "Africa/Lagos", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit",
}).format(new Date(iso));

export default function AdminSalaryPayments() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "runs" ? "runs" : "all";
  const [openId, setOpenId] = useState(null);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Salary Payments</h1>
          <p className="muted">Every salary paid into PaySplit salary accounts, newest first. Open one to see its details and split.</p>
        </div>
      </div>

      <div className="tab-bar" role="tablist" aria-label="Salary payments">
        <button type="button" role="tab" aria-selected={tab === "all"} onClick={() => setParams({})}>All payments</button>
        <button type="button" role="tab" aria-selected={tab === "runs"} onClick={() => setParams({ tab: "runs" })}>Admin pay-in runs</button>
      </div>

      {tab === "all" ? <AllPayments onOpen={setOpenId} /> : <PayInRuns onOpen={setOpenId} />}
      {openId && <PaymentDetail id={openId} onClose={() => setOpenId(null)} />}
    </div>
  );
}

function AllPayments({ onOpen }) {
  const [filters, setFilters] = useState(EMPTY);    // what is typed in the boxes
  const [applied, setApplied] = useState(EMPTY);    // what the list is showing
  const query = new URLSearchParams(applied).toString();
  const { data, error, loading, reload } = useApi(`/api/admin/salary-payments?${query}`);
  const update = (field) => (e) => setFilters({ ...filters, [field]: e.target.value });
  const total = data ? data.filter((p) => p.status === "confirmed").reduce((sum, p) => sum + p.amountKobo, 0) : 0;

  return (
    <>
      <form className="card filters" onSubmit={(e) => { e.preventDefault(); setApplied({ ...filters, search: filters.search.trim() }); }}>
        <label className="field"><span>Search</span>
          <span className="search-box">
            <SearchIcon />
            <input value={filters.search} onChange={update("search")} placeholder="Name, email or reference" />
          </span>
        </label>
        <label className="field"><span>Status</span>
          <select value={filters.status} onChange={update("status")}>{STATUSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        </label>
        <label className="field"><span>From</span><input type="date" value={filters.from} onChange={update("from")} /></label>
        <label className="field"><span>To</span><input type="date" value={filters.to} onChange={update("to")} /></label>
        <button type="button" className="btn-outline" onClick={() => { setFilters(EMPTY); setApplied(EMPTY); }}>Clear</button>
        <button type="submit" className="btn-primary">Apply</button>
      </form>

      <article className="card">
        {loading && <p className="muted">Loading salary payments…</p>}
        {error && <ErrorBox error={error} onRetry={reload} />}
        {data && data.length === 0 && <p className="muted state-box">No salary payments match these filters.</p>}
        {data && data.length > 0 && (
          <>
            <p className="muted small">
              {data.length} payment{data.length === 1 ? "" : "s"} · {naira(total)} confirmed
              {data.length === 200 && " · showing the newest 200, use the filters to narrow down"}
            </p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">User</th>
                    <th scope="col">Amount</th>
                    <th scope="col">Date</th>
                    <th scope="col">Status</th>
                    <th scope="col">Split</th>
                    <th scope="col">Type</th>
                    <th scope="col"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((p) => (
                    <tr key={p.id}>
                      <td><Link to={`/admin/users/${p.userId}`} className="person-link"><strong>{p.userName}</strong><small className="muted">{p.email}</small></Link></td>
                      <td className="amount-in">+{naira(p.amountKobo)}</td>
                      <td className="small">{dateTime(p.paidAt)}</td>
                      <td><StatusPill status={p.status} /></td>
                      <td>{p.splitStatus ? <StatusPill status={p.splitStatus} /> : <span className="muted small">Not split</span>}</td>
                      <td className="small">{p.source === "admin_test" ? "Test" : "Live"}</td>
                      <td className="row-actions">
                        <button type="button" className="btn-outline btn-sm" onClick={() => onOpen(p.id)}>View</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </article>
    </>
  );
}

// Every test pay-in sent by an admin (from the audit log), newest first
function PayInRuns({ onOpen }) {
  const { data, error, loading, reload } = useApi("/api/admin/pay-in-runs");
  return (
    <article className="card">
      <p className="muted small">Test salary payments sent with "Pay salary" (Manage Users) or the simulator (Reviews &amp; Tools).</p>
      {loading && <p className="muted">Loading runs…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && data.length === 0 && <p className="muted state-box">No admin test runs yet. Send one with "Pay salary" on Manage Users.</p>}
      {data && data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Sent by</th>
                <th scope="col">Paid to</th>
                <th scope="col">Amount</th>
                <th scope="col">Reference</th>
                <th scope="col">Payment</th>
                <th scope="col">Split</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {data.map((r) => (
                <tr key={r.reference}>
                  <td className="small">{dateTime(r.runAt)}</td>
                  <td>{r.adminName}</td>
                  <td><Link to={`/admin/users/${r.userId}`} className="person-link"><strong>{r.userName}</strong><small className="muted">{r.email}</small></Link></td>
                  <td>{naira(r.amountKobo)}</td>
                  <td className="small"><code>{r.reference}</code></td>
                  <td>{r.paymentStatus ? <StatusPill status={r.paymentStatus} /> : <span className="muted small">Not recorded</span>}</td>
                  <td>{r.splitStatus ? <StatusPill status={r.splitStatus} /> : <span className="muted small">Not split</span>}</td>
                  <td className="row-actions">
                    <button type="button" className="btn-outline btn-sm" disabled={!r.paymentId} onClick={() => onOpen(r.paymentId)}>View</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </article>
  );
}

// One payment: reference, salary account and the split it triggered
function PaymentDetail({ id, onClose }) {
  const { data: p, error, loading, reload } = useApi(`/api/admin/salary-payments/${id}`);

  return (
    <Modal title="Salary payment" onClose={onClose} wide showLogo={false} className="payment-detail">
      {loading && <p className="muted">Loading…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {p && (
        <>
          <p className="big amount-in">+{naira(p.amountKobo)}</p>
          <dl className="pc-details">
            <dt>Status</dt><dd><StatusPill status={p.status} /></dd>
            <dt>Date</dt><dd>{dateTime(p.paidAt)}</dd>
            <dt>Type</dt><dd>{p.source === "admin_test" ? `Test payment${p.sentBy ? ` sent by ${p.sentBy}` : " (sent by an admin)"}` : "Live payment"}</dd>
            <dt>{p.provider === "monnify" ? "Monnify reference" : "Provider reference"}</dt><dd><code>{p.providerReference}</code></dd>
            <dt>User</dt>
            <dd>
              {p.user.isCustomer ? <Link to={`/admin/users/${p.user.id}`} onClick={onClose}>{p.user.name}</Link> : p.user.name}
              <br /><small className="muted">{p.user.email}</small>
            </dd>
            <dt>Salary account</dt>
            <dd>{p.account ? <>{p.account.number} · {p.account.bank}<br /><small className="muted">{p.account.name}</small></> : <span className="muted">–</span>}</dd>
          </dl>

          <h3 className="section-title">Split</h3>
          {!p.split ? (
            <p className="muted small">This salary was not split (the user had no active split rules), so it all stayed in the salary account.</p>
          ) : (
            <>
              <p className="small">
                <StatusPill status={p.split.status} /> · {p.split.trigger === "auto" ? "Automatic" : p.split.trigger === "manual" ? "Run Now" : "Admin"} ·
                {" "}allocated <strong>{naira(p.split.allocatedKobo)}</strong>, remaining in salary account <strong>{naira(p.split.remainingKobo)}</strong>
              </p>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th scope="col">Priority</th><th scope="col">Rule</th><th scope="col">Destination</th><th scope="col">Requested</th><th scope="col">Allocated</th><th scope="col">Status</th></tr>
                  </thead>
                  <tbody>
                    {p.split.allocations.map((a, i) => (
                      <tr key={i}>
                        <td>{a.priority}</td>
                        <td>{a.ruleName}<br /><small className="muted">{ruleAmount(a)}</small></td>
                        <td>{a.destinationName}<br /><small className="muted">{a.destinationType === "wallet" ? "Wallet" : "Beneficiary"}</small></td>
                        <td>{naira(a.requestedKobo)}</td>
                        <td>{naira(a.actualKobo)}</td>
                        <td><StatusPill status={a.status} />{a.skipReason && <><br /><small className="muted">{a.skipReason}</small></>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </Modal>
  );
}
