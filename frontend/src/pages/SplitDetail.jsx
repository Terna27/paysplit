import { Link, useParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { naira, shortDate, ruleAmount } from "../format";
import StatusPill from "../components/StatusPill";
import ErrorBox from "../components/ErrorBox";

// One split's full breakdown (PRD FR-20). Uses the snapshots saved at the time,
// so it stays correct even if a rule was later edited or deleted.
export default function SplitDetail() {
  const { id } = useParams();
  const { data: s, error, loading, reload } = useApi(`/api/splits/${id}`);
  if (loading) return <p className="page-loading">Loading split…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  return (
    <div>
      <p><Link to="/rules" className="small">‹ Split rules</Link></p>
      <div className="page-head">
        <div>
          <h1>Split of {shortDate(s.createdAt)}</h1>
          <p className="muted">{s.trigger === "manual" ? "Run Now" : s.trigger === "auto" ? "Automatic" : "Test pay-in"}</p>
        </div>
        <StatusPill status={s.status} />
      </div>
      <div className="cards three">
        <article className="card"><h2>Salary</h2><p className="big">{naira(s.salaryKobo)}</p></article>
        <article className="card"><h2>Allocated</h2><p className="big">{naira(s.totalAllocatedKobo)}</p></article>
        <article className="card"><h2>Remaining in salary account</h2><p className="big">{naira(s.remainingKobo)}</p></article>
      </div>
      <article className="card">
        <h2>Breakdown by rule</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">Priority</th><th scope="col">Rule</th><th scope="col">Destination</th><th scope="col" className="num">Requested</th><th scope="col" className="num">Actual</th><th scope="col">Status</th></tr></thead>
            <tbody>
              {s.allocations.map((a, i) => (
                <tr key={i}>
                  <td>{a.priority}</td>
                  <td>{a.ruleName}<br /><small className="muted">{ruleAmount(a)}</small></td>
                  <td>{a.destinationName}<br /><small className="muted">{a.destinationType}</small></td>
                  <td className="num">{naira(a.requestedKobo)}</td>
                  <td className="num">{naira(a.actualKobo)}</td>
                  <td><StatusPill status={a.status} />{a.skipReason && <><br /><small className="muted">{a.skipReason}</small></>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </article>
    </div>
  );
}
