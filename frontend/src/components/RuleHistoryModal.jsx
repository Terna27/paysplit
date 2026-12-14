import { Link } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { naira, shortDate, ruleAmount } from "../format";
import Modal from "./Modal";
import ErrorBox from "./ErrorBox";
import StatusPill from "./StatusPill";

// "History" for one split rule (PRD FR-17): its full set-up, and every split it took part in.
export default function RuleHistoryModal({ rule, onClose }) {
  const { data, error, loading, reload } = useApi(`/api/rules/${rule.id}/history`);

  return (
    <Modal title={rule.name} subtitle="This rule's set-up and every split it has run in." onClose={onClose} showLogo={false} wide className="rule-history">
      <dl className="pc-details">
        <dt>Destination</dt><dd>{rule.destinationName} ({rule.destinationType === "wallet" ? "wallet" : "beneficiary"})</dd>
        <dt>Amount</dt><dd>{ruleAmount(rule)}</dd>
        <dt>Priority</dt><dd>{rule.priority}</dd>
        <dt>Status</dt><dd><StatusPill status={rule.status} /></dd>
      </dl>

      <h3 className="section-title">Execution history</h3>
      {loading && <p className="muted">Loading…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && data.length === 0 && <p className="muted small state-box">This rule hasn't run yet. It runs when your next salary is confirmed.</p>}
      {data && data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th scope="col">Date</th><th scope="col">Salary</th><th scope="col">Requested</th><th scope="col">Allocated</th><th scope="col">Status</th><th scope="col"><span className="sr-only">Split</span></th></tr>
            </thead>
            <tbody>
              {data.map((h) => (
                <tr key={h.executionId}>
                  <td>{shortDate(h.runAt)}<br /><small className="muted">{h.trigger === "manual" ? "Run Now" : h.trigger === "admin" ? "Admin" : "Automatic"}</small></td>
                  <td>{naira(h.salaryKobo)}</td>
                  <td>{naira(h.requestedKobo)}</td>
                  <td>{naira(h.actualKobo)}</td>
                  <td><StatusPill status={h.status} />{h.skipReason && <><br /><small className="muted">{h.skipReason}</small></>}</td>
                  <td><Link to={`/splits/${h.executionId}`} onClick={onClose} className="small">Breakdown ›</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Modal>
  );
}
