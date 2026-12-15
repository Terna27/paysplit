import { Fragment, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { BarChart, CartesianGrid, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine, PieChart, Pie, Cell } from "recharts";
import { useAuth } from "../AuthContext";
import { useApi } from "../hooks/useApi";
import { naira, shortDate, calendarDate, greeting, longToday, maskAccount, typeLabel } from "../format";
import StatusPill from "../components/StatusPill";
import Popover from "../components/Popover";
import OnboardingPanel from "../components/OnboardingPanel";
import SetupChecklist from "../components/SetupChecklist";
import { EyeIcon, EyeOffIcon, ChevronRight, BellIcon, IdCardIcon } from "../components/Icons";
import { openPanel } from "../panels";
import PersonalMoney from "../components/PersonalMoney";

const CATEGORY_COLOURS = {
  Savings: "#16a34a", Emergency: "#ea580c", Rent: "#0b9cf5", Bills: "#9333ea",
  Education: "#0d9488", Travel: "#db2777", Investment: "#7c3aed", Other: "#64748b",
};

function ErrorBox({ error, onRetry }) {
  return (
    <div className="state-box" role="alert">
      <p>{error?.messages?.join(" ") || "Couldn't load this section."}</p>
      <button type="button" className="btn-outline" onClick={onRetry}>Try again</button>
    </div>
  );
}

// ---- The four cards across the top
function SummaryCards({ d, hidden, onToggleHidden, firstName }) {
  const money = (kobo) => (hidden ? "₦ ••••••" : naira(kobo));
  const percentOfSalary = d.salaryReceivedThisMonthKobo > 0
    ? Math.round((d.allocatedThisMonthKobo * 100) / d.salaryReceivedThisMonthKobo)
    : null;
  const account = d.salaryAccount?.status === "active" ? d.salaryAccount : null;

  return (
    <section className="summary-row" aria-label="Summary">
      <article className="balance-plain">
        <h2>Salary Account Balance</h2>
        <p className="big with-eye">
          {money(d.salaryBalanceKobo)}
          <button type="button" className="eye-btn" onClick={onToggleHidden} aria-pressed={hidden}
            aria-label={hidden ? "Show balances" : "Hide balances"}>
            {hidden ? <EyeOffIcon /> : <EyeIcon />}
          </button>
        </p>
        <p className="muted small">
          {account ? (
            <>{account.accountNumber ? maskAccount(account.accountNumber) : "Account details unavailable"} {account.accountName || firstName} ·{" "}
              <button type="button" className="link" onClick={() => openPanel("profile")}>View Account Details</button></>
          ) : (
            <>No salary account yet · <Link to="/kyc">Complete onboarding</Link></>
          )}
        </p>
      </article>

      <Link to="/rules" className="card card-link">
        <h2>Split Allocation <ChevronRight /></h2>
        <p className="big">{money(d.allocatedThisMonthKobo)}</p>
        <p className="muted small">
          {d.activeRules > 0 ? `${d.activeRules} split rule${d.activeRules === 1 ? "" : "s"} running` : "No set rule"}
          {percentOfSalary !== null && <> · <span className="good">↑ {percentOfSalary}% of Salary</span></>}
        </p>
        {d.pendingThisMonthKobo > 0 && <p className="muted small">{naira(d.pendingThisMonthKobo)} pending</p>}
      </Link>

      <Link to="/wallets" className="card card-link">
        <h2>Total in Wallets <ChevronRight /></h2>
        <p className="big">{money(d.walletsTotalKobo)}</p>
        <p className="muted small">
          {d.walletsCount > 0 ? `${d.walletsCount} active wallet${d.walletsCount === 1 ? "" : "s"}` : "No wallet created"}
        </p>
      </Link>

      <Link to="/rules" className="card card-link">
        <h2>Expected Next Split Run <ChevronRight /></h2>
        <p className="big">{calendarDate(d.nextSplitRunDate) || "-"}</p>
        <p className="muted small fund-status">
          Fund Status:{" "}
          <span className={`pill ${d.fundStatus === "ready" ? "pill-success" : "pill-failed"}`}>
            {d.fundStatus === "ready" ? "Ready" : "Unavailable"}
          </span>
        </p>
        <p className="muted tiny">
          {d.nextSplitRunDate
            ? "An estimate from your payday; splits only run after salary is confirmed."
            : "Set your payday and activate a rule to see this."}
        </p>
      </Link>
    </section>
  );
}

// ---- Bar chart: money to wallets (up) vs to beneficiaries (down), per month
function CashFlowChart({ d }) {
  const [months, setMonths] = useState("12");
  const { data, error, loading, reload } = useApi(`/api/dashboard/cashflow?months=${months}`);
  const rows = (data || []).map((r) => ({
    month: r.month,
    Wallets: r.walletsKobo / 100,
    Beneficiaries: -r.beneficiariesKobo / 100,
  }));
  const empty = rows.every((r) => r.Wallets === 0 && r.Beneficiaries === 0);

  return (
    <article className="card chart-card">
      <div className="card-head wrap">
        <div>
          <h2>Salary Allocation & Split Cash Flow</h2>
          <p className="big">{naira(d.salaryReceivedThisMonthKobo)}</p>
          <p className="muted small">
            received this month
            {d.changeFromLastMonthPercent !== null && (
              <span className={d.changeFromLastMonthPercent >= 0 ? "good" : "bad"}>
                {" "}{d.changeFromLastMonthPercent >= 0 ? "+" : ""}{d.changeFromLastMonthPercent}% from last month
              </span>
            )}
          </p>
        </div>
        <div className="chart-controls">
          <span className="legend-item"><span className="dot" style={{ background: "#0b9cf5" }} /> Wallets</span>
          <span className="legend-item"><span className="dot" style={{ background: "#0f172a" }} /> Beneficiaries</span>
          <label className="sr-only" htmlFor="cashflow-months">Period</label>
          <select id="cashflow-months" className="period-select" value={months} onChange={(e) => setMonths(e.target.value)}>
            <option value="12">Last 12 months</option>
            <option value="6">Last 6 months</option>
          </select>
        </div>
      </div>
      {loading && !data && <p className="muted">Loading chart…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <div className="chart" role="img"
          aria-label={empty ? "No money has been split yet" : "Monthly money sent to wallets and to beneficiaries"}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={rows} stackOffset="sign">
              <CartesianGrid vertical={false} stroke="#eef2f6" />
              <XAxis dataKey="month" tickLine={false} axisLine={false} interval={0} tick={{ fontSize: 11 }} />
              {/* with no data yet, show an empty ₦0–₦100K scale so the chart still looks like a chart (Figma) */}
              <YAxis tickFormatter={(v) => naira(v * 100, { compact: true })} tickLine={false} axisLine={false} width={70}
                domain={empty ? [0, 100000] : ["auto", "auto"]} />
              {!empty && <Tooltip formatter={(v, name) => [naira(Math.abs(v) * 100), name]} />}
              <ReferenceLine y={0} stroke="#94a3b8" strokeDasharray="4 4" />
              <Bar dataKey="Wallets" stackId="a" fill="#0b9cf5" radius={[6, 6, 0, 0]} />
              <Bar dataKey="Beneficiaries" stackId="a" fill="#0f172a" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  );
}

// ---- Donut: this month's salary split into remaining / wallets / beneficiaries
function SalaryPartition({ d }) {
  const remaining = Math.max(0, d.salaryReceivedThisMonthKobo - d.toWalletsThisMonthKobo - d.toBeneficiariesThisMonthKobo);
  const parts = [
    { name: "Remaining", value: remaining, colour: "#e2e8f0" },
    { name: "Wallets", value: d.toWalletsThisMonthKobo, colour: "#0b9cf5" },
    { name: "Beneficiaries", value: d.toBeneficiariesThisMonthKobo, colour: "#0f172a" },
  ];
  const leftPercent = d.salaryReceivedThisMonthKobo > 0 ? Math.round((remaining * 100) / d.salaryReceivedThisMonthKobo) : 0;

  return (
    <article className="card">
      <div className="card-head">
        <h2>Salary Partition</h2>
        <Link to="/rules" className="small">See rules ›</Link>
      </div>
      {/* With no salary yet, the ring is all grey and shows ₦0 (Figma) */}
      <div className="donut" role="img" aria-label={`Salary remaining ${naira(remaining)}, ${leftPercent}% left`}>
        <ResponsiveContainer width="100%" height={200}>
          <PieChart>
            <Pie data={d.salaryReceivedThisMonthKobo === 0 ? [{ name: "Nothing yet", value: 1, colour: "#e2e8f0" }] : parts}
              dataKey="value" innerRadius={62} outerRadius={82} startAngle={90} endAngle={-270} stroke="none" isAnimationActive={false}>
              {(d.salaryReceivedThisMonthKobo === 0 ? [{ name: "Nothing yet", colour: "#e2e8f0" }] : parts).map((p) => <Cell key={p.name} fill={p.colour} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-center">
          <small>Salary Remaining</small>
          <strong>{naira(remaining)}</strong>
          <small className={d.salaryReceivedThisMonthKobo === 0 ? "muted" : "good"}>
            {d.salaryReceivedThisMonthKobo === 0 ? "No salary yet this month" : `${leftPercent}% left`}
          </small>
        </div>
      </div>
      <div className="partition-legend">
        <div><span className="dot" style={{ background: "#0b9cf5" }} /> {naira(d.toWalletsThisMonthKobo)} <small>Wallets</small></div>
        <div><span className="dot" style={{ background: "#0f172a" }} /> {naira(d.toBeneficiariesThisMonthKobo)} <small>Beneficiaries</small></div>
      </div>
    </article>
  );
}

// ---- Recent activity table with tabs and search
function RecentActivity() {
  const [tab, setTab] = useState("all");
  const [searchText, setSearchText] = useState("");
  const [search, setSearch] = useState("");

  const params = new URLSearchParams({ limit: "5" });
  if (tab === "wallets") params.set("type", "wallet_allocation");
  if (tab === "beneficiaries") params.set("type", "beneficiary_transfer");
  if (search) params.set("search", search);
  const { data, error, loading, reload } = useApi(`/api/recent?${params}`);

  return (
    <article className="card activity">
      <div className="card-head wrap">
        <h2>Recent Activity & Splits</h2>
        <form className="search" role="search" onSubmit={(e) => { e.preventDefault(); setSearch(searchText.trim()); }}>
          <label className="sr-only" htmlFor="activity-search">Search activity</label>
          <input id="activity-search" placeholder="Search" value={searchText} onChange={(e) => setSearchText(e.target.value)} />
        </form>
        <div className="segmented" role="group" aria-label="Filter activity">
          {[["all", "All Transactions"], ["wallets", "Wallets"], ["beneficiaries", "Beneficiaries"]].map(([key, label]) => (
            <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}>{label}</button>
          ))}
        </div>
      </div>

      {loading && <p className="muted">Loading activity…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {!loading && !error && (
        <div className="table-wrap">
          <table className="tx-table">
            <thead>
              <tr><th scope="col">Destination / Rule</th><th scope="col">Category</th><th scope="col">Date</th><th scope="col">Status</th><th scope="col" className="num">Amount</th></tr>
            </thead>
            <tbody>
              {data.items.length === 0 && (
                <tr>
                  <td colSpan={5} className="empty-row">
                    <strong>No activity yet</strong>
                    <small className="muted">{search || tab !== "all" ? "Nothing matches this filter." : "Activities will be displayed here."}</small>
                  </td>
                </tr>
              )}
              {data.items.map((t) => (
                <tr key={t.id}>
                  <td className="c-main">{t.description}<br /><small className="muted">{t.from} → {t.to}</small></td>
                  <td className="c-hide">{typeLabel(t.type)}</td>
                  <td className="c-sub">{shortDate(t.createdAt)}</td>
                  <td className="c-status"><StatusPill status={t.status} /></td>
                  <td className={`num c-amount ${t.type === "salary_in" ? "good" : ""}`}>{t.type === "salary_in" ? "+" : "−"}{naira(t.amountKobo)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="card-foot">
        {data && <small className="muted">Showing {data.items.length} recent entries</small>}
        <Link to="/transactions" className="small">View Full Ledger ›</Link>
      </div>
    </article>
  );
}

// ---- Wallets panel
function WalletsPanel() {
  const { data, error, loading, reload } = useApi("/api/wallets");
  return (
    <article className="card">
      <div className="card-head">
        <h2>Wallets</h2>
        <Link to="/wallets" className="small">All ›</Link>
      </div>
      {loading && <p className="muted">Loading wallets…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {!loading && !error && data.length === 0 && (
        <div className="empty-panel">
          <strong>No wallet yet</strong>
          <p className="muted small">You have no wallet to display yet.<br />Create a wallet.</p>
          <Link to="/wallets?new=1" className="btn-primary btn-sm">Create Wallet</Link>
        </div>
      )}
      {!loading && !error && data.length > 0 && (
        <ul className="wallet-list">
          {data.map((w) => (
            <li key={w.id} style={{ "--accent": CATEGORY_COLOURS[w.category] || "#64748b" }}>
              <span className="wallet-icon" aria-hidden="true">{w.name[0]}</span>
              <span><strong>{w.name}</strong><br /><small className="muted">{w.category}</small></span>
              <span className="num">{naira(w.balanceKobo)}</span>
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}

// ---- Dark banner across the top (Figma): greeting, date, notification card, Export + Create Wallet
function Hero({ firstName, kycApproved, showAlerts, onExport, onCreateWallet }) {
  const { data } = useApi("/api/notifications");
  const [index, setIndex] = useState(0);
  const items = (data?.items || []).slice(0, 3);
  // A new user with no notifications yet gets the welcome message from the design
  const cards = items.length > 0 ? items : [{
    id: "welcome",
    title: "Welcome to Paysplit",
    body: kycApproved
      ? "You can review your wallets and split rules here."
      : "Your next step is to complete onboarding so we can open your salary account.",
  }];
  const current = cards[Math.min(index, cards.length - 1)];

  return (
    <section className="hero-banner">
      <div className="hero-text">
        <h1>{greeting()}, {firstName}!</h1>
        <p>{longToday()}</p>
      </div>

      {showAlerts ? (
      <div className="notif-card" aria-live="polite">
        <div className="notif-card-head">
          <span><BellIcon width={14} height={14} /> Notification</span>
          <button type="button" className="link-light" onClick={() => openPanel("notifications")}>View ›</button>
        </div>
        <p className="notif-card-text"><strong>{current.title}.</strong> {current.body}</p>
        {cards.length > 1 && (
          <div className="notif-dots" role="group" aria-label="Choose notification">
            {cards.map((c, i) => (
              <button key={c.id} type="button" aria-label={`Notification ${i + 1}`} aria-pressed={i === index} onClick={() => setIndex(i)} />
            ))}
          </div>
        )}
      </div>
      ) : <div />}

      <div className="hero-actions">
        <button type="button" className="btn-glass" onClick={onExport}>Export</button>
        <button type="button" className="btn-primary" onClick={onCreateWallet}>+ Create Wallet</button>
      </div>
    </section>
  );
}

// ---- "Complete Onboarding" banner (Figma), shown until all 3 onboarding steps are done
function OnboardingBanner({ onboarding, onOpen }) {
  if (onboarding.complete) return null;
  return (
    <section className="onboard-banner" aria-label="Complete onboarding">
      <span className="onboard-icon" aria-hidden="true"><IdCardIcon /></span>
      <div>
        <strong>Complete <span className="blue">Onboarding</span></strong>
        <p className="muted small">Verify your account to unlock splitting and get a dedicated account number.</p>
      </div>
      <button type="button" className="btn-primary" onClick={onOpen}>Complete Onboarding →</button>
    </section>
  );
}

// PRD FR-21: when salary has arrived but hasn't been split yet, offer Run Now right here.
// The review and the confirm button are on the Split Rules page (nothing moves without a review).
function RunNowBanner() {
  const { data } = useApi("/api/splits/run-now");
  if (!data?.available) return null;
  return (
    <section className="card run-now-banner" role="status">
      <div>
        <strong>{naira(data.preview.salaryKobo)} salary is waiting to be split</strong>
        <small className="muted">Received {shortDate(data.receivedAt)}. Review where it would go, then confirm.</small>
      </div>
      <Link to="/rules#run-now" className="btn-primary">Review &amp; Run Now</Link>
    </section>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [hidden, setHidden] = useState(false);
  const [onboardingOpen, setOnboardingOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);   // changing it reloads every panel below
  // "/dashboard?setup=1" (from the KYC page) opens the Setup Checklist straight away
  const [params, setParams] = useSearchParams();
  const checklistOpen = params.get("setup") === "1";
  const openChecklist = () => setParams({ setup: "1" });
  const closeChecklist = () => setParams({});
  const { data: d, error, loading, reload } = useApi("/api/dashboard");

  return (
    <div className="dashboard">
      <Hero
        firstName={user.firstName}
        kycApproved={user.kycStatus === "approved"}
        showAlerts={user.notifyInApp !== false}
        onExport={() => navigate("/transactions")}
        onCreateWallet={() => navigate("/wallets?new=1")}
      />

      {user.onboarding && <OnboardingBanner onboarding={user.onboarding} onOpen={() => setOnboardingOpen(true)} />}

      {loading && <p className="page-loading">Loading your dashboard…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}

      {d && (
        <Fragment key={refreshKey}>
          <RunNowBanner />
          <SummaryCards d={d} hidden={hidden} onToggleHidden={() => setHidden(!hidden)} firstName={user.firstName} />
          <PersonalMoney hidden={hidden} onRefresh={() => { reload(); setRefreshKey(k => k + 1); }} />

          <div className="grid-2">
            <CashFlowChart d={d} />
            <SalaryPartition d={d} />
          </div>

          <div className="grid-2">
            <RecentActivity />
            <WalletsPanel />
          </div>
        </Fragment>
      )}

      {onboardingOpen && (
        <Popover label="Complete onboarding" onClose={() => setOnboardingOpen(false)}>
          <OnboardingPanel
            onboarding={user.onboarding}
            onClose={() => setOnboardingOpen(false)}
            onStartChecklist={openChecklist}
          />
        </Popover>
      )}

      {checklistOpen && (
        <SetupChecklist onClose={closeChecklist} onDone={() => { closeChecklist(); reload(); setRefreshKey(refreshKey + 1); }} />
      )}
    </div>
  );
}
