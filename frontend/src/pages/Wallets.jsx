import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { naira, calendarDate, ruleAmount, shortDate } from "../format";
import { CATEGORY_COLOURS, walletColour } from "../constants";
import WalletForm from "../components/WalletForm";
import BeneficiaryForm from "../components/BeneficiaryForm";
import ErrorBox from "../components/ErrorBox";
import StatusPill from "../components/StatusPill";
import TransferList from "../components/TransferList";

// "My Wallet" (Figma Destinations): everywhere salary can go, as two tabs.
//   /wallets                    -> Wallets tab
//   /wallets?tab=beneficiaries  -> Beneficiaries tab
//   &new=1                      -> opens the create pop-up for that tab
export default function Wallets() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "beneficiaries" ? "beneficiaries" : "wallets";
  const creating = params.get("new") === "1";
  const wallets = useApi("/api/wallets");
  const beneficiaries = useApi("/api/beneficiaries");

  const totalInWallets = (wallets.data || []).reduce((sum, w) => sum + w.balanceKobo, 0);
  const show = (next) => setParams(next === "beneficiaries" ? { tab: next } : {});
  const openCreate = () => setParams(tab === "beneficiaries" ? { tab, new: "1" } : { new: "1" });
  const closeCreate = () => show(tab);

  function handleSaved(type, item, { createRule }) {
    closeCreate();
    if (createRule) navigate(`/rules/new?destinationType=${type}&destinationId=${item.id}`);
    else (type === "wallet" ? wallets : beneficiaries).reload();
  }

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>My Wallet</h1>
          <p className="muted">Wallets hold money for a purpose; beneficiaries are people you pay. Split rules fill both on payday.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn-primary" onClick={openCreate}>
            {tab === "wallets" ? "+ Create Wallet" : "+ Add Beneficiary"}
          </button>
        </div>
      </div>

      <section className="cards three" aria-label="Summary">
        <article className="card">
          <h2>Total in wallets</h2>
          <p className="big">{naira(totalInWallets)}</p>
          <p className="muted small">Calculated from the ledger</p>
        </article>
        <article className="card">
          <h2>Wallets</h2>
          <p className="big">{wallets.data?.length ?? "–"}</p>
          <p className="muted small">{(wallets.data || []).filter((w) => w.ruleId).length} with a split rule</p>
        </article>
        <article className="card">
          <h2>Beneficiaries</h2>
          <p className="big">{beneficiaries.data?.length ?? "–"}</p>
          <p className="muted small">{(beneficiaries.data || []).filter((b) => b.rule?.status === "active").length} paid automatically on payday</p>
        </article>
      </section>

      <div className="tab-bar" role="tablist" aria-label="Destinations">
        <button type="button" role="tab" aria-selected={tab === "wallets"} onClick={() => show("wallets")}>
          Wallets {wallets.data && <span className="count">{wallets.data.length}</span>}
        </button>
        <button type="button" role="tab" aria-selected={tab === "beneficiaries"} onClick={() => show("beneficiaries")}>
          Beneficiaries {beneficiaries.data && <span className="count">{beneficiaries.data.length}</span>}
        </button>
      </div>

      {tab === "wallets" ? (
        <WalletsTab state={wallets} onCreate={openCreate} />
      ) : (
        <BeneficiariesTab state={beneficiaries} onCreate={openCreate} />
      )}

      {creating && tab === "wallets" && (
        <WalletForm onClose={closeCreate} onSaved={(w, opts) => handleSaved("wallet", w, opts)} />
      )}
      {creating && tab === "beneficiaries" && (
        <BeneficiaryForm onClose={closeCreate} onSaved={(b, opts) => handleSaved("beneficiary", b, opts)} />
      )}
    </div>
  );
}

// ---- Wallets: coloured cards
function WalletsTab({ state, onCreate }) {
  const { data, error, loading, reload } = state;
  if (loading) return <p className="page-loading">Loading wallets…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  return (
    <div className="wallet-grid">
      {data.map((w) => (
        <Link key={w.id} to={`/wallets/${w.id}`} className="wallet-card" style={{ "--accent": walletColour(w) }}>
          <div className="wallet-card-top">
            <span className="tag">{w.category}</span>
            <span className="wallet-rule">{w.ruleId ? "✓ Split rule" : "No rule yet"}</span>
          </div>
          <strong className="wallet-card-name">{w.name}</strong>
          <span className="wallet-card-balance">{naira(w.balanceKobo)}</span>
          {w.targetKobo ? (
            <>
              <div className="progress light" role="progressbar" aria-valuenow={w.progressPercent} aria-valuemin={0} aria-valuemax={100}
                aria-label={`${w.progressPercent}% of target`}>
                <span style={{ width: `${w.progressPercent}%` }} />
              </div>
              <small>{w.progressPercent}% of {naira(w.targetKobo)} goal</small>
            </>
          ) : (
            <small>No goal set</small>
          )}
        </Link>
      ))}
      <button type="button" className="wallet-card add" onClick={onCreate}>
        <span aria-hidden="true">+</span>
        {data.length === 0 ? "Create your first wallet" : "Create Wallet"}
      </button>
    </div>
  );
}

// ---- Beneficiaries: a table
function BeneficiariesTab({ state, onCreate }) {
  const { data, error, loading, reload } = state;
  if (loading && !data) return <p className="page-loading">Loading beneficiaries…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload} />;

  if (data.length === 0) {
    return (
      <div className="card state-box">
        <h2>No beneficiaries saved</h2>
        <p className="muted">Add family, your landlord or anyone you pay regularly.</p>
        <button type="button" className="btn-primary" onClick={onCreate}>Add your first beneficiary</button>
      </div>
    );
  }

  return (
    <>
      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Beneficiary</th>
              <th scope="col">Bank details</th>
              <th scope="col">Category</th>
              <th scope="col">Split rule</th>
              <th scope="col">Next split</th>
              <th scope="col" className="num">Total sent</th>
              <th scope="col"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {data.map((b) => (
              <tr key={b.id}>
                <td>
                  <div className="person">
                    <span className="avatar sm" style={{ background: CATEGORY_COLOURS[b.category] }} aria-hidden="true">{b.name[0]?.toUpperCase()}</span>
                    <span><strong>{b.name}</strong><small className="muted">{b.accountName || "Unverified"}</small></span>
                  </div>
                </td>
                <td>{b.bankName}<br /><small className="muted">{b.accountNumberMasked}</small></td>
                <td><span className="tag">{b.category}</span></td>
                <td>
                  {b.rule ? (
                    <span className="stack">{ruleAmount(b.rule)}<StatusPill status={b.rule.status} /></span>
                  ) : <span className="muted">No rule</span>}
                </td>
                <td>{b.nextSplitDate ? calendarDate(b.nextSplitDate) : <span className="muted">–</span>}</td>
                <td className="num">
                  {b.totalSentKobo == null ? "—" : naira(b.totalSentKobo)}
                  {b.lastPaidAt && <><br /><small className="muted">last {shortDate(b.lastPaidAt)}</small></>}
                </td>
                <td className="row-actions">
                  <Link to={`/beneficiaries/${b.id}`} className="btn-outline btn-sm">View</Link>
                  {!b.rule && (
                    <Link to={`/rules/new?destinationType=beneficiary&destinationId=${b.id}`} className="btn-primary btn-sm">Create Rule</Link>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <TransferList beneficiaries={data} onRefresh={reload} />
    </>
  );
}
