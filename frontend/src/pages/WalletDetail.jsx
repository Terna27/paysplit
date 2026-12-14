import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { naira, shortDate, ruleAmount } from "../format";
import { walletColour } from "../constants";
import StatusPill from "../components/StatusPill";
import ErrorBox from "../components/ErrorBox";
import WalletForm from "../components/WalletForm";
import MoveToSalaryModal from "../components/MoveToSalaryModal";

// The split rule that fills this wallet
function LinkedRule({ ruleId, walletId }) {
  const { data: rule, error, loading } = useApi(`/api/rules/${ruleId}`);
  if (loading) return <p className="muted">Loading rule…</p>;
  if (error) return <ErrorBox error={error} />;
  return (
    <div className="linked-rule">
      <div>
        <strong>{rule.name}</strong>
        <small className="muted">{ruleAmount(rule)} · priority {rule.priority}</small>
      </div>
      <StatusPill status={rule.status} />
      <Link to={`/rules/${rule.id}/edit?from=/wallets/${walletId}`} className="btn-outline btn-sm">Reconfigure</Link>
    </div>
  );
}

const HISTORY_TABS = [
  { key: "all", label: "All activity" },
  { key: "in", label: "Money in" },
  { key: "out", label: "Money out" },
];

export default function WalletDetail() {
  const { id } = useParams();
  const [editing, setEditing] = useState(false);
  const [moving, setMoving] = useState(false);
  const [history, setHistory] = useState("all");
  const [sentCount, setSentCount] = useState(0);   // bumps after a send, so the lists reload
  const { data: w, error, loading, reload } = useApi(`/api/wallets/${id}`);
  const activity = useApi(`/api/transactions?walletId=${id}&limit=50&r=${sentCount}`);

  if (loading && !w) return <p className="page-loading">Loading wallet…</p>;   // keep the page (and any pop-up) while refreshing
  if (error && !w) return <ErrorBox error={error} onRetry={reload} />;

  const items = (activity.data?.items || []).filter((t) => {
    const out = t.type === "wallet_return";
    return history === "all" || (history === "in" && !out) || (history === "out" && out);
  });
  const refresh = () => { setSentCount((n) => n + 1); reload(); };

  return (
    <div>
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/wallets">My Wallet</Link> › <span>{w.name}</span>
      </nav>

      {/* Coloured header card, like the wallet card on the list */}
      <section className="wallet-hero" style={{ "--accent": walletColour(w) }}>
        <div>
          <span className="tag">{w.category}</span>
          <h1>{w.name}</h1>
          {w.description && <p>{w.description}</p>}
        </div>
        <div className="wallet-hero-actions">
          <button type="button" className="btn-glass" onClick={() => setEditing(true)}>Edit</button>
          <button type="button" className="btn-glass" disabled={w.balanceKobo <= 0} onClick={() => setMoving(true)}>Move to salary account</button>
        </div>
      </section>

      <section className="cards" aria-label="Wallet totals">
        <article className="card">
          <h2>Available Balance</h2>
          <p className="big">{naira(w.balanceKobo)}</p>
          <p className="muted small">Calculated from the ledger</p>
        </article>
        <article className="card">
          <h2>Total Allocated</h2>
          <p className="big">{naira(w.totalAllocatedKobo)}</p>
          <p className="muted small">Received from salary splits</p>
        </article>
        <article className="card">
          <h2>Total Moved Back</h2>
          <p className="big">{naira(w.totalMovedBackKobo)}</p>
          <p className="muted small">
            To your salary account{w.totalSentKobo > 0 && <> · {naira(w.totalSentKobo)} sent out</>}
          </p>
        </article>
        <article className="card">
          <h2>Goal</h2>
          {w.targetKobo ? (
            <>
              <p className="big">{w.progressPercent}%</p>
              <div className="progress" aria-hidden="true"><span style={{ width: `${w.progressPercent}%`, background: walletColour(w) }} /></div>
              <p className="muted small">of {naira(w.targetKobo)}. Goals never lock your money.</p>
            </>
          ) : (
            <p className="muted">No goal set. <button type="button" className="link" onClick={() => setEditing(true)}>Add one</button></p>
          )}
        </article>
      </section>

      <article className="card">
        <h2>Linked Rule</h2>
        {w.ruleId ? (
          <LinkedRule ruleId={w.ruleId} walletId={w.id} />
        ) : (
          <div className="linked-rule">
            <p className="muted">No split rule fills this wallet yet.</p>
            <Link to={`/rules/new?destinationType=wallet&destinationId=${w.id}`} className="btn-primary btn-sm">Create Rule</Link>
          </div>
        )}
      </article>

      <div className="tab-bar" role="tablist" aria-label="Wallet history">
        {HISTORY_TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={history === t.key} onClick={() => setHistory(t.key)}>{t.label}</button>
        ))}
      </div>

        <article className="card">
          {activity.loading && <p className="muted">Loading…</p>}
          {activity.error && <ErrorBox error={activity.error} onRetry={activity.reload} />}
          {activity.data && items.length === 0 && <p className="muted state-box">No activity here yet.</p>}
          {items.length > 0 && (
            <div className="table-wrap">
              <table className="tx-table">
                <thead><tr><th scope="col">Description</th><th scope="col">Date</th><th scope="col">Status</th><th scope="col" className="num">Amount</th></tr></thead>
                <tbody>
                  {items.map((t) => (
                    <tr key={t.id}>
                      <td className="c-main">{t.description}</td>
                      <td className="c-sub">{shortDate(t.createdAt)}</td>
                      <td className="c-status"><StatusPill status={t.status} /></td>
                      {t.type === "wallet_return"
                        ? <td className="num c-amount bad">−{naira(t.amountKobo)}</td>
                        : <td className="num c-amount good">+{naira(t.amountKobo)}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </article>
      {moving && <MoveToSalaryModal wallet={w} onClose={() => setMoving(false)} onMoved={refresh} />}
      {editing && <WalletForm wallet={w} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); }} />}
    </div>
  );
}
