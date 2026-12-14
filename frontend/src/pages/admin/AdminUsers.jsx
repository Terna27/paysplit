import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { shortDate } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import StatusPill from "../../components/StatusPill";
import PaySalaryModal from "../../components/PaySalaryModal";
import { SearchIcon } from "../../components/Icons";
import Avatar from "../../components/Avatar";

// Manage Users (Figma): every user, with a "Pay salary" test button for verified ones
export default function AdminUsers() {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [paying, setPaying] = useState(null);
  const { data, error, loading, reload } = useApi(`/api/admin/users?search=${encodeURIComponent(search)}`);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Manage Users</h1>
          <p className="muted">View each user's setup and send test salary payments. User data here is read-only.</p>
        </div>
      </div>

      <form className="toolbar" onSubmit={(e) => { e.preventDefault(); setSearch(typed.trim()); }}>
        <label className="search-box">
          <SearchIcon />
          <span className="sr-only">Search users</span>
          <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Search by name or email, then press Enter" />
        </label>
      </form>

      <article className="card">
        {loading && <p className="muted">Loading users…</p>}
        {error && <ErrorBox error={error} onRetry={reload} />}
        {data && data.length === 0 && <p className="muted state-box">No users found.</p>}
        {data && data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">User</th>
                  <th scope="col">Verification</th>
                  <th scope="col">Salary account</th>
                  <th scope="col">Setup</th>
                  <th scope="col">Last salary</th>
                  <th scope="col"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {data.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <span className="person">
                        <Avatar person={{ firstName: u.name.split(" ")[0], lastName: u.name.split(" ")[1], avatarUrl: u.avatarUrl }} size="sm" />
                        <Link to={`/admin/users/${u.id}`} className="person-link"><strong>{u.name}</strong><small className="muted">{u.email}</small></Link>
                      </span>
                    </td>
                    <td><StatusPill status={u.kycStatus} /></td>
                    <td>{u.accountNumber ? <>{u.accountNumber}<br /><small className="muted">{u.bankName}</small></> : <span className="muted">–</span>}</td>
                    <td className="small">{u.walletsCount} wallet{u.walletsCount === 1 ? "" : "s"} · {u.activeRules} active rule{u.activeRules === 1 ? "" : "s"}</td>
                    <td className="small">{u.lastSalaryAt ? shortDate(u.lastSalaryAt) : <span className="muted">Never</span>}</td>
                    <td className="row-actions">
                      <Link to={`/admin/users/${u.id}`} className="btn-outline btn-sm">View</Link>
                      {u.paidThisMonth ? (
                        <span className="pill pill-paid" title="Already paid this month; you can still send another test">Paid</span>
                      ) : null}
                      <button type="button" className="btn-primary btn-sm" disabled={!u.accountNumber}
                        title={u.accountNumber ? undefined : "The user must finish identity verification first"}
                        onClick={() => setPaying(u)}>Pay salary</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>

      {paying && <PaySalaryModal user={paying} onClose={() => setPaying(null)} onPaid={reload} />}
    </div>
  );
}
