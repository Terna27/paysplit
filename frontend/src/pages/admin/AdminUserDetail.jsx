import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { naira, shortDate, typeLabel, ruleAmount, calendarDate } from "../../format";
import { walletColour } from "../../constants";
import ErrorBox from "../../components/ErrorBox";
import StatusPill from "../../components/StatusPill";
import PaySalaryModal from "../../components/PaySalaryModal";
import Avatar from "../../components/Avatar";

const TABS = [
  ["transactions", "Transactions"], ["split", "Split"], ["wallets", "Wallets"],
  ["beneficiaries", "Beneficiary"], ["profile", "Profile & Verification"],
];

// One user, read-only (Figma "Manage Users" detail with tabs)
export default function AdminUserDetail() {
  const { id } = useParams();
  const [tab, setTab] = useState("transactions");
  const [paying, setPaying] = useState(false);
  const { data: d, error, loading, reload } = useApi(`/api/admin/users/${id}`);

  if (loading && !d) return <p className="page-loading">Loading user…</p>;
  if (error && !d) return <ErrorBox error={error} onRetry={reload} />;
  const p = d.profile;
  const name = `${p.firstName} ${p.lastName}`;

  return (
    <div>
      <nav className="breadcrumb" aria-label="Breadcrumb"><Link to="/admin/users">Manage Users</Link> › <span>{name}</span></nav>
      <div className="page-head">
        <div className="person big-person">
          <Avatar person={p} size="lg" />
          <span>
            <h1>{name}</h1>
            <span className="muted">{p.email} · joined {shortDate(p.createdAt)}</span>
          </span>
        </div>
        <div className="page-actions">
          <StatusPill status={p.kycStatus} />
          <button type="button" className="btn-primary" disabled={!d.salaryAccount || d.salaryAccount.status !== "active"} onClick={() => setPaying(true)}>
            Pay salary
          </button>
        </div>
      </div>

      <div className="tab-bar" role="tablist" aria-label="User details">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>

      {tab === "transactions" && (
        <Table empty="No transactions yet." rows={d.transactions} head={["Date", "Description", "Type", "Amount"]}
          row={(t) => [shortDate(t.createdAt), t.description, typeLabel(t.type), naira(t.amountKobo)]} />
      )}
      {tab === "split" && (
        <>
          <Table empty="No split rules." rows={d.rules} head={["Priority", "Rule", "Amount", "Destination", "Status"]}
            row={(r) => [r.priority, r.name, ruleAmount(r), `${r.destinationName} (${r.destinationType})`, <StatusPill key="s" status={r.status} />]} />
          <h2 className="section-title">Split history</h2>
          <Table empty="No splits yet." rows={d.splits} head={["Date", "Trigger", "Salary", "Allocated", "Remaining", "Status"]}
            row={(s) => [shortDate(s.createdAt), s.trigger === "admin_test" ? "Test pay-in" : s.trigger, naira(s.salaryKobo),
              naira(s.allocatedKobo), naira(s.remainingKobo), <StatusPill key="s" status={s.status} />]} />
        </>
      )}
      {tab === "wallets" && (
        d.wallets.length === 0 ? <p className="card muted state-box">No wallets.</p> : (
          <div className="wallet-grid">
            {d.wallets.map((w) => (
              <div key={w.id} className="wallet-card static" style={{ "--accent": walletColour(w) }}>
                <span className="tag">{w.category}</span>
                <strong className="wallet-card-name">{w.name}</strong>
                <span className="wallet-card-balance">{naira(w.balanceKobo)}</span>
                <small>{w.targetKobo ? `Goal ${naira(w.targetKobo)}` : "No goal set"}</small>
              </div>
            ))}
          </div>
        )
      )}
      {tab === "beneficiaries" && (
        <Table empty="No beneficiaries." rows={d.beneficiaries} head={["Name", "Bank", "Account", "Category", "Total sent"]}
          row={(b) => [b.name, b.bankName, `${b.accountNumberMasked}${b.accountName ? ` · ${b.accountName}` : ""}`, b.category, naira(b.totalSentKobo)]} />
      )}
      {tab === "profile" && <ProfileTab d={d} />}

      {paying && (
        <PaySalaryModal
          user={{ name, email: p.email, accountNumber: d.salaryAccount.accountNumber, bankName: d.salaryAccount.bankName }}
          suggestedKobo={p.monthlySalaryKobo}
          onClose={() => setPaying(false)}
          onPaid={reload}
        />
      )}
    </div>
  );
}

// A simple read-only table: head = column titles, row(item) = the cells
function Table({ rows, head, row, empty }) {
  if (rows.length === 0) return <p className="card muted state-box">{empty}</p>;
  return (
    <article className="card table-wrap">
      <table>
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => <tr key={r.id || i}>{row(r).map((cell, j) => <td key={j}>{cell}</td>)}</tr>)}
        </tbody>
      </table>
    </article>
  );
}

// Profile & Verification: details + the KYC checklist
function ProfileTab({ d }) {
  const p = d.profile;
  // A step is done if its check passed (an approved user has passed both, possibly after an admin review)
  const passed = (step) => p.kycStatus === "approved" || d.kycChecks.some((c) => c.step === step && c.result === "passed");
  const checklist = [
    ["Email verified", true],
    ["Phone number added", Boolean(p.phone)],
    [`ID number checked (${p.kycMethod || "BVN/NIN"})`, passed("identity")],
    ["Selfie matched the ID photo", passed("selfie")],
    ["Salary account opened", d.salaryAccount?.status === "active"],
  ];

  return (
    <div className="grid-2">
      <article className="card">
        <h2>Profile</h2>
        <dl className="pc-details">
          <dt>Name</dt><dd>{p.firstName} {p.lastName}</dd>
          <dt>Email</dt><dd>{p.email}</dd>
          <dt>Phone</dt><dd>{p.phone || "–"}</dd>
          <dt>Country</dt><dd>{p.country || "–"}</dd>
          <dt>Employer</dt><dd>{p.employer || "–"}</dd>
          <dt>Monthly salary</dt><dd>{p.monthlySalaryKobo ? naira(p.monthlySalaryKobo) : "–"}</dd>
          <dt>Payday</dt><dd>{p.expectedSalaryDay ? `Day ${p.expectedSalaryDay}` : "–"}</dd>
          <dt>Salary account</dt>
          <dd>{d.salaryAccount ? `${d.salaryAccount.accountNumber} · ${d.salaryAccount.bankName}` : "–"}</dd>
          {d.salaryAccount && <><dt>Opened</dt><dd>{calendarDate(d.salaryAccount.createdAt.slice(0, 10))}</dd></>}
        </dl>
      </article>
      <article className="card">
        <h2 className="row-between">Verification <StatusPill status={p.kycStatus} /></h2>
        <ul className="kyc-checklist">
          {checklist.map(([label, ok]) => (
            <li key={label} className={ok ? "ok" : ""}><span aria-hidden="true">{ok ? "✓" : "○"}</span>{label}<span className="sr-only">{ok ? " (done)" : " (not done)"}</span></li>
          ))}
        </ul>
        {d.kycChecks.length > 0 && (
          <>
            <h3 className="section-title">Check history</h3>
            <ul className="admin-list">
              {d.kycChecks.map((c, i) => (
                <li key={i}>
                  <span><strong>{c.step}</strong> · {c.method} ****{c.idLast4}<small className="muted">{c.reason || ""}</small></span>
                  <StatusPill status={c.result === "passed" ? "success" : "failed"} />
                  <small className="muted">{shortDate(c.createdAt)}</small>
                </li>
              ))}
            </ul>
          </>
        )}
        {p.kycStatus === "in_review" && <p className="form-info small">This user is waiting for a name-mismatch review. Decide in <Link to="/admin/reviews">Reviews &amp; Tools</Link>.</p>}
      </article>
    </div>
  );
}
