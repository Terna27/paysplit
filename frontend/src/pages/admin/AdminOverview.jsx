import { Link } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { useAuth } from "../../AuthContext";
import { naira, shortDate, greeting } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import StatusPill from "../../components/StatusPill";

// Admin Overview (Figma): 4 numbers, recent users and recent salary payments
export default function AdminOverview() {
  const { user } = useAuth();
  const { data: d, error, loading, reload } = useApi("/api/admin/overview");

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>{greeting()}, {user.firstName}</h1>
          <p className="muted">Here's what's happening on PaySplit.</p>
        </div>
      </div>
      {loading && <p className="page-loading">Loading…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {d && (
        <>
          <section className="cards" aria-label="Totals">
            <Link to="/admin/users" className="card card-link">
              <h2>Total Users</h2><p className="big">{d.totalUsers}</p>
              <p className="muted small">People with a PaySplit account</p>
            </Link>
            <Link to="/admin/users" className="card card-link">
              <h2>Verified</h2><p className="big">{d.verifiedUsers}</p>
              <p className="muted small">{d.totalUsers ? Math.round((d.verifiedUsers * 100) / d.totalUsers) : 0}% passed identity checks</p>
            </Link>
            <Link to="/admin/reviews" className="card card-link">
              <h2>Pending Verification</h2><p className="big">{d.pendingVerification}</p>
              <p className="muted small">{d.inReview > 0 ? <span className="bad">{d.inReview} waiting for your review ›</span> : "Nothing needs your review"}</p>
            </Link>
            <article className="card">
              <h2>Total Salary Paid</h2><p className="big">{naira(d.totalSalaryPaidKobo)}</p>
              <p className="muted small">{d.salaryPayments} confirmed payment{d.salaryPayments === 1 ? "" : "s"} (sandbox)</p>
            </article>
          </section>

          <div className="grid-2">
            <article className="card">
              <div className="card-head"><h2>Recent Users</h2><Link to="/admin/users" className="small">See all ›</Link></div>
              {d.recentUsers.length === 0 ? <p className="muted state-box">No users yet.</p> : (
                <ul className="admin-list">
                  {d.recentUsers.map((u) => (
                    <li key={u.id}>
                      <Link to={`/admin/users/${u.id}`}><strong>{u.name}</strong><small className="muted">{u.email}</small></Link>
                      <StatusPill status={u.kycStatus} />
                      <small className="muted">{shortDate(u.createdAt)}</small>
                    </li>
                  ))}
                </ul>
              )}
            </article>
            <article className="card">
              <div className="card-head"><h2>Recent Salary Payments</h2><Link to="/admin/salary-payments" className="small">See all ›</Link></div>
              {d.recentSalaries.length === 0 ? <p className="muted state-box">No salary payments yet.</p> : (
                <ul className="admin-list">
                  {d.recentSalaries.map((s) => (
                    <li key={s.id}>
                      <Link to={`/admin/users/${s.userId}`}><strong>{s.userName}</strong>
                        <small className="muted">{s.source === "admin_test" ? "Test payment" : "Live payment"} · {shortDate(s.receivedAt)}</small></Link>
                      <StatusPill status={s.status} />
                      <span className="amount-in">+{naira(s.amountKobo)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          </div>
        </>
      )}
    </div>
  );
}
