import PaySalaryModal from "../../components/PaySalaryModal";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { naira, shortDate } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import StatusPill from "../../components/StatusPill";
import Avatar from "../../components/Avatar";
const TABS = ["Profile & Verification","Wallets","Beneficiaries","Rules","Splits"];

function Run({id,run}) {
  const {data,error,loading,reload}=useApi("/api/admin/users/"+id+"/splits/"+run);
  if (loading) return <p>Loading split…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload}/>;
  return <article className="card"><h2>Allocation details</h2>
    {data.allocations.map(a=><p key={a.id}>{a.rule_name} · {naira(a.allocated_kobo)} <StatusPill status={a.status}/></p>)}
    <p>Remaining in salary account · {naira(data.remaining_kobo)}</p>
  </article>;
}

export default function AdminUserDetail() {
  const {id}=useParams();
  const [paying,setPaying]=useState(null);
  const [tab,setTab]=useState(0);
  const [run,setRun]=useState(null);
  const {data:d,error,loading,reload}=useApi("/api/admin/users/"+id);
  if (loading) return <p className="page-loading">Loading profile…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload}/>;
  const p=d.profile;
  const rows=[[],d.wallets,d.beneficiaries,d.rules,d.splits][tab];
  return <div>
    <nav className="breadcrumb"><Link to="/admin/users">Users</Link> › Profile</nav>
    <div className="page-head">
      <div className="person big-person">
        <Avatar person={{firstName:p.name || p.email}} size="lg"/>
        <div><h1>{p.name || "Profile incomplete"}</h1><span className="muted">{p.email} · joined {shortDate(p.created_at)}</span></div>
      </div>
      <StatusPill status={p.setup.kyc_status}/>
    </div>
    {tab===0 && d.checkout_enabled && !p.blocked_reason && <div className="modal-actions">
      <button className="btn-primary" onClick={()=>setPaying(id)}>Pay salary · {d.checkout_provider==="kora" ? "Kora sandbox" : "Monnify sandbox"}</button>
      {paying===id && <PaySalaryModal provider={d.checkout_provider} user={p} activeRules={d.rules.filter(r=>r.active)} onClose={()=>setPaying(null)}/>}
    </div>}
    <div className="tab-bar" role="tablist" aria-label="User details">
      {TABS.map((name,i)=><button key={name} role="tab" aria-selected={tab===i} onClick={()=>{setTab(i);setRun(null);}}>{name}</button>)}
    </div>
    {tab===0 ? <div className="grid-2">
      <article className="card"><h2>Verification</h2>
        <p>Profile · {p.active?"Active":"Inactive"}</p>
        <p>Liveness · {p.setup.liveness_verified?"Verified":"Incomplete"}</p>
        <p>{p.blocked_reason || "Setup complete"}</p>
      </article>
      <article className="card"><h2>Salary account</h2>
        <p>{p.setup.salary_account_status.replaceAll("_"," ")}</p>
        <p>{p.bank} {p.account}</p>
        <Link className="btn-outline" to={"/admin/salary-payments?uid="+p.id}>View salary payments</Link>
      </article>
    </div> : <article className="card">
      <h2>{tab===4?"Latest 25 splits":TABS[tab]}</h2>
      {rows.length===0 && <p className="muted state-box">No entries yet.</p>}
      <ul className="admin-list">{rows.map(r=><li key={r.id}>
        <strong>{tab===4?shortDate(r.executed_at):r.name}</strong>
        {tab===1 && <><span>{r.category}</span><span>{naira(r.balance_kobo)}</span></>}
        {tab===2 && <><span>{r.bank_name} {r.account_number}</span><span>{r.payment_eligible?"Eligible":"Unavailable"}</span></>}
        {tab===3 && <><span>{r.destination} · {r.fixed_kobo!=null?naira(r.fixed_kobo):r.basis_points/100+"%"}</span><StatusPill status={r.active?"active":"paused"}/></>}
        {tab===4 && <><span>{naira(r.salary_kobo)} · {r.status}</span><button className="link" onClick={()=>setRun(r.id)}>Breakdown</button></>}
      </li>)}</ul>
    </article>}
    {tab===4 && run && <Run id={id} run={run}/>}
  </div>;
}
