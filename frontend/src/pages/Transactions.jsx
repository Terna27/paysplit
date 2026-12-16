import { useState } from "react";
import { saveFile } from "../ledger";
import { statement } from "../api";
import { useApi } from "../hooks/useApi";
import { naira, shortDate, typeLabel } from "../format";
import { CATEGORY_COLOURS } from "../constants";
import StatusPill from "../components/StatusPill";
import ErrorBox from "../components/ErrorBox";
import TransactionDrawer from "../components/TransactionDrawer";
import { SearchIcon } from "../components/Icons";

const TYPES = [["", "All types"], ["salary_in", "Salary received"], ["wallet_allocation", "Wallet allocation"], ["beneficiary_transfer", "Beneficiary transfer"], ["bank_deposit", "Bank deposit"], ["wallet_funding", "Wallet funding"], ["wallet_to_salary", "Wallet to salary"], ["reversal", "Reversal"]];
const STATUSES = [["", "All statuses"], ["completed", "Completed"], ["confirmed", "Confirmed"], ["pending", "Pending"], ["reversed", "Reversed"], ["failed", "Failed"], ["retrying", "Retrying"]];
const EMPTY = { type: "", status: "", account: "", from: "", to: "", search: "" };   // account = "w:<wallet id>" or "b:<beneficiary id>"
const SIGN = { in: "+", out: "−", move: "" };

export default function Transactions() {
  const [filters, setFilters] = useState(EMPTY);     // what's typed in the boxes
  const [applied, setApplied] = useState(EMPTY);     // what the list is showing
  const [showFilters, setShowFilters] = useState(false);
  const [page, setPage] = useState(1);
  const [exporting, setExporting] = useState(false);
  const [open, setOpen] = useState(null);            // the transaction in the drawer

  const query = new URLSearchParams({ page: String(page), limit: "20" });
  Object.entries(applied).forEach(([k, v]) => v && k !== "account" && query.set(k, v));
  // One wallet or one beneficiary (PRD FR-22)
  if (applied.account.startsWith("w:")) query.set("walletId", applied.account.slice(2));
  if (applied.account.startsWith("b:")) query.set("beneficiaryId", applied.account.slice(2));
  const wallets = useApi("/api/wallets");
  const beneficiaries = useApi("/api/beneficiaries");
  const { data, error, loading, reload } = useApi(`/api/transactions?${query}`);
  const [downloadError,setDownloadError] = useState("");
  const today = new Intl.DateTimeFormat("sv-SE", {timeZone:"Africa/Lagos"}).format(new Date());
  const [start,setStart] = useState(today.slice(0,8)+"01");
  const [end,setEnd] = useState(today);
  const activeFilters = ["type", "status", "account", "from", "to"].filter((k) => applied[k]).length;

  const update = (field) => (e) => setFilters({ ...filters, [field]: e.target.value });
  const apply = (next) => { setPage(1); setApplied(next); };

  async function download(format) {
    setExporting(true);
    setDownloadError("");
    try {
      const file = await statement(start,end,format);
      saveFile(file, "paysplit-" + start + "-" + end + "." + format);
    } catch (err) {
      setDownloadError(err.messages?.join(" ") || "Could not download this statement.");
    } finally {
      setExporting(false);
    }
  }

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Transactions</h1>
          <p className="muted">Every movement of your salary, straight from the ledger. Select a row for details and available receipts.</p>
        </div>
      </div>
      <section className="card no-print">
        <h2>Account statement</h2>
        <p className="muted small">Includes all activity for the selected dates in Lagos time. The filters below apply only to the list.</p>
        <div className="page-actions" style={{flexWrap:"wrap"}}>
          <label className="field">From<input type="date" value={start} onChange={e=>setStart(e.target.value)} /></label>
          <label className="field">To<input type="date" value={end} onChange={e=>setEnd(e.target.value)} /></label>
          <button className="btn-outline" onClick={()=>download("csv")} disabled={exporting}>Export CSV</button>
          <button className="btn-primary" onClick={()=>download("pdf")} disabled={exporting}>Download PDF</button>
        </div>
        {downloadError && <p role="alert" className="bad">{downloadError}</p>}
      </section>

      <form className="toolbar no-print" onSubmit={(e) => { e.preventDefault(); apply(filters); }}>
        <label className="search-box">
          <SearchIcon />
          <span className="sr-only">Search</span>
          <input value={filters.search} onChange={update("search")} placeholder="Search description or reference, then press Enter" />
        </label>
        <button type="button" className="btn-outline" aria-expanded={showFilters} onClick={() => setShowFilters(!showFilters)}>
          Filters{activeFilters > 0 && <span className="count">{activeFilters}</span>}
        </button>
      </form>

      {showFilters && (
        <form className="card filters five no-print" onSubmit={(e) => { e.preventDefault(); apply(filters); setShowFilters(false); }}>
          <label className="field"><span>Type</span>
            <select value={filters.type} onChange={update("type")}>{TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </label>
          <label className="field"><span>Status</span>
            <select value={filters.status} onChange={update("status")}>{STATUSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </label>
          <label className="field"><span>Wallet or beneficiary</span>
            <select value={filters.account} onChange={update("account")}>
              <option value="">All</option>
              {wallets.data?.length > 0 && (
                <optgroup label="Wallets">{wallets.data.map((w) => <option key={w.id} value={`w:${w.id}`}>{w.name}</option>)}</optgroup>
              )}
              {beneficiaries.data?.length > 0 && (
                <optgroup label="Beneficiaries">{beneficiaries.data.map((b) => <option key={b.id} value={`b:${b.id}`}>{b.name}</option>)}</optgroup>
              )}
            </select>
          </label>
          <label className="field"><span>From</span><input type="date" value={filters.from} onChange={update("from")} /></label>
          <label className="field"><span>To</span><input type="date" value={filters.to} onChange={update("to")} /></label>
          <button type="button" className="btn-outline" onClick={() => { setFilters(EMPTY); apply(EMPTY); }}>Clear</button>
          <button type="submit" className="btn-primary">Apply</button>
        </form>
      )}

      <article className="card">
        {loading && <p className="muted">Loading transactions…</p>}
        {error && <ErrorBox error={error} onRetry={reload} />}
        {data && data.items.length === 0 && <p className="muted state-box">No transactions match these filters.</p>}
        {data && data.items.length > 0 && (
          <div className="table-wrap">
            <table className="clickable tx-table">
              <thead>
                <tr>
                  <th scope="col">Reference</th>
                  <th scope="col">Description</th>
                  <th scope="col">Category</th>
                  <th scope="col">Date</th>
                  <th scope="col">Status</th>
                  <th scope="col" className="num">Amount</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((t) => (
                  <tr key={t.id} onClick={() => setOpen(t)}>
                    <td className="c-sub">
                      {/* a real button, so keyboard users can open the details too */}
                      <button type="button" className="link-plain" onClick={(e) => { e.stopPropagation(); setOpen(t); }}>{t.displayRef}</button>
                    </td>
                    <td className="c-main">{t.description}<br /><small className="muted">{typeLabel(t.type)}</small></td>
                    <td className="c-hide"><span className="tag" style={{ "--tag": CATEGORY_COLOURS[t.category] || "#64748b" }}>{t.category}</span></td>
                    <td className="c-sub">{shortDate(t.createdAt)}</td>
                    <td className="c-status"><StatusPill status={t.status} /></td>
                    <td className={`num c-amount amount-${t.direction}`}>{SIGN[t.direction]}{naira(t.amountKobo)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && (data.items.length > 0 || page > 1) && (
          <div className="card-foot no-print">
            <small className="muted">Page {data.page} · {data.items.length} shown</small>
            <div className="pager">
              <button type="button" className="btn-ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>‹ Previous</button>
              <button type="button" className="btn-ghost" disabled={!data.hasNext} onClick={() => setPage(page + 1)}>Next ›</button>
            </div>
          </div>
        )}
      </article>
      <p className="muted tiny">Amounts: <span className="amount-in">green = money in</span> · <span className="amount-out">red = money out</span> · black = moved between your own accounts.</p>

      {open && <TransactionDrawer transaction={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
