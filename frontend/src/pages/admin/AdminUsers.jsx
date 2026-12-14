import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { shortDate } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import StatusPill from "../../components/StatusPill";
import { SearchIcon } from "../../components/Icons";
import Avatar from "../../components/Avatar";

export default function AdminUsers() {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [offset,setOffset] = useState(0);
  const { data, error, loading, reload } = useApi(`/api/admin/users?search=${encodeURIComponent(search)}&offset=${offset}`);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Users</h1>
          <p className="muted">Review profiles, verification and salary account status.</p>
        </div>
      </div>

      <form className="toolbar" onSubmit={(e) => { e.preventDefault(); setOffset(0); setSearch(typed.trim()); }}>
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
                  <th scope="col">Joined</th>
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
                    <td>{u.blocked_reason || "Ready"}</td>
                    <td>{shortDate(u.createdAt)}</td>
                    <td className="row-actions">
                      <Link to={`/admin/users/${u.id}`} className="btn-outline btn-sm">View</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="card-foot">
          <button className="btn-ghost" disabled={!offset} onClick={()=>setOffset(offset-25)}>Previous</button>
          <small>Page {offset/25+1}</small>
          <button className="btn-ghost" disabled={data?.length!==25} onClick={()=>setOffset(offset+25)}>Next</button>
        </div>
      </article>

    </div>
  );
}
