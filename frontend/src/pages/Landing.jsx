import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../AuthContext";
import Logo from "../components/Logo";
import { greeting } from "../format";
import SignupModal from "../components/SignupModal";
import VerifyModal from "../components/VerifyModal";
import LoginModal from "../components/LoginModal";
import ForgotPasswordModal from "../components/ForgotPasswordModal";
import WelcomeModal from "../components/WelcomeModal";

const PENDING_KEY = "paysplit_pending_email";
const SWAP_EVERY_SECONDS = 15;   // the top design swaps every 15 seconds
const THEME_KEY = "paysplit_landing_theme";

function Arrow() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function SunIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
    </svg>
  );
}

function WavesIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true" className="lp-waves">
      <path d="M8.5 8.5a5 5 0 0 1 0 7M12 6a8.5 8.5 0 0 1 0 12M15.5 3.5a12 12 0 0 1 0 17" />
    </svg>
  );
}

// The light/dark choice is remembered on this browser (localStorage can be blocked, so it's wrapped)
function savedTheme() {
  try {
    return localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

// The three cards along the bottom of the first screen (positions measured from the Figma).
// They show what PaySplit really gives you: a salary ACCOUNT and wallets (no bank card number).
function HeroCards() {
  return (
    <div className="lp-cards" aria-hidden="true">
      <div className="lp-card side left">
        <div className="lp-card-top"><Logo color="#fff" /><span>Paysplit</span></div>
        <div className="lp-card-body"><small>Savings wallet</small><strong>₦90,000</strong></div>
      </div>
      <div className="lp-card side right">
        <div className="lp-card-top"><span className="spacer" /><WavesIcon /></div>
        <div className="lp-card-body"><small>Rent wallet</small><strong>₦135,000</strong></div>
      </div>
      <div className="lp-card main">
        <div className="lp-card-top"><Logo color="#0b0f19" /><span>Paysplit</span><WavesIcon /></div>
        <div className="lp-card-body">
          <small>Salary Account Number</small>
          <strong className="lp-card-number">4006 8176 19</strong>
        </div>
      </div>
    </div>
  );
}

const STEPS = [
  ["Get verified", "Confirm your identity with your BVN or NIN and a quick selfie. You get a dedicated salary account in minutes."],
  ["Set your rules", "Decide where your salary goes: fixed amounts or percentages to wallets and the people you pay, in priority order."],
  ["Get paid, split automatically", "The moment your salary is confirmed, PaySplit shares it out by your rules and records every naira."],
];

const FEATURES = [
  ["Dedicated salary account", "Give your employer one account number. Everything that lands there is split for you."],
  ["Rules with priorities", "Rent first, then savings, then family. If money runs short, lower priorities wait; nothing is half-paid."],
  ["Wallets with goals", "Put money aside for rent, emergencies or travel, and watch each goal fill up every payday."],
  ["Pay the people you support", "Send to any Nigerian bank account. The bank confirms the name before anything is saved."],
  ["Every naira accounted for", "A double-entry ledger means every movement balances, with a receipt for each transfer."],
  ["Always in control", "Pause a rule, move money back to your salary account or send from a wallet whenever you need."],
];

const GUIDES = [
  ["Pay yourself first", "Put savings at priority 2, right after rent, so it's never the thing that gets skipped at month end."],
  ["Percentages or fixed amounts?", "Use fixed amounts for bills that never change, and percentages for savings that should grow with your pay."],
  ["Build an emergency wallet", "Aim for three months of expenses. A small percentage every payday gets you there without feeling it."],
];

// The top bar's right side: theme switch + Login + Get Started (shared by both themes)
function NavActions({ user, theme, toggleTheme, getStarted, openLogin, design }) {
  return (
    <div className="lp-actions">
      <button type="button" className="lp-theme" onClick={toggleTheme}
        aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}>
        {theme === "dark" ? <SunIcon /> : <MoonIcon />}
      </button>
      {!user && design === "laptop" && <button type="button" className="lpd-login" onClick={openLogin}>Login <Arrow /></button>}
      <button type="button" className={design === "laptop" ? "lpd-btn" : "lp-btn"} onClick={getStarted}>{user ? "Dashboard" : "Get Started"} <Arrow /></button>
    </div>
  );
}

// CARDS design: the Figma "Landing Page" frame with the three cards (light or dark colours, from the theme).
// Everything inside .lp-stage is placed in % of the stage, which keeps the Figma frame's shape.
function CardsScreen(props) {
  const { user, getStarted, openLogin } = props;
  return (
    <div className="lp-first">
      <div className="lp-stage">
        <div className="lp-glow blue" aria-hidden="true" />
        <div className="lp-glow dark" aria-hidden="true" />
        <div className="lp-glow sheen" aria-hidden="true" />

        <header className="lp-nav">
          <a href="/" className="lp-brand"><Logo /> <span>Paysplit</span></a>
          <nav aria-label="Main" className="lp-links">
            <a href="/" aria-current="page">Home</a>
            <a href="#how">How it works</a>
            <a href="#features">Features</a>
            <a href="#security">Security</a>
          </nav>
          <NavActions {...props} design="cards" />
        </header>

        <section className="lp-hero">
          <h1>Manage Your Finances<br />Easier Than Ever</h1>
          <p>Get a dedicated salary account. The moment your salary lands, PaySplit shares it into your wallets and bills automatically, by your rules.</p>
          <div className="lp-hero-actions">
            <button type="button" className="lp-btn" onClick={getStarted}>{user ? "Go to Dashboard" : "Get Started"} <Arrow /></button>
            {!user && <button type="button" className="lp-link" onClick={openLogin}>Login <Arrow /></button>}
          </div>
        </section>

        <HeroCards />
      </div>
    </div>
  );
}

// The laptop shows Joy's real PaySplit dashboard, in 3 versions so the greeting matches the time of day
// (same rule as the real dashboard: before 12 = morning, before 17 = afternoon, then evening).
const LAPTOP_PICTURE = { "Good Morning": "/laptop-morning.webp", "Good Afternoon": "/laptop-afternoon.webp", "Good Evening": "/laptop-evening.webp" };

// LAPTOP design: the Figma dark frame with the laptop (dark colours as in the Figma, or a light version).
// One change from the Figma: Get Started / Login buttons instead of App Store / Google Play
// badges, because PaySplit is a web app (there is no mobile app).
function LaptopScreen(props) {
  const { user, getStarted, openLogin } = props;
  return (
    <div className="lp-first lpd">
      <div className="lp-stage">
        <div className="lpd-glow" aria-hidden="true" />
        <img className="lpd-laptop" src={LAPTOP_PICTURE[greeting()]} alt={`The PaySplit dashboard open on a laptop: "${greeting()}, Joy!"`} />

        <header className="lp-nav lpd-nav">
          <a href="/" className="lp-brand"><Logo /> <span>Paysplit</span></a>
          <nav aria-label="Main" className="lp-links">
            <a href="#about">About PaySplit</a>
            <a href="#blog">Blog</a>
            <a href="#contact">Contact</a>
          </nav>
          <NavActions {...props} design="laptop" />
        </header>

        <section className="lpd-hero">
          <h1>We automate<br />salary partitions<br />that ignite<br />financial clarity.</h1>
          <div className="lpd-hero-actions">
            <button type="button" className="lpd-btn" onClick={getStarted}>{user ? "Go to Dashboard" : "Get Started"} <Arrow /></button>
            {!user && <button type="button" className="lpd-chip" onClick={openLogin}>Login <Arrow /></button>}
          </div>
        </section>
      </div>
    </div>
  );
}

export default function Landing() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const mode = params.get("auth");   // signup | verify | login | forgot | welcome | null
  const [pendingEmail, setPendingEmail] = useState(() => sessionStorage.getItem(PENDING_KEY) || "");
  const [forgotEmail, setForgotEmail] = useState("");   // carried from the login pop-up to "Forgot password"
  const [theme, setTheme] = useState(savedTheme);

  const open = (m) => setParams(m ? { auth: m } : {});
  const close = () => open(null);
  const rememberEmail = (email) => {
    sessionStorage.setItem(PENDING_KEY, email);
    setPendingEmail(email);
  };

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    try { localStorage.setItem(THEME_KEY, next); } catch { /* not saved; still switches for now */ }
  }

  const getStarted = () => (user ? navigate("/dashboard") : open("signup"));
  const firstProps = { user, theme, toggleTheme, getStarted, openLogin: () => open("login") };

  // The two top designs take turns every 15 seconds: the new one slides in from the right and
  // pushes the old one out to the left. We count only the seconds the page is actually on screen:
  // the count waits while a pop-up (sign up, login…) is open or the tab is in the background.
  const [design, setDesign] = useState("cards");
  const [moved, setMoved] = useState(false);   // no slide animation on the very first view
  const paused = Boolean(mode);
  function swapTo(next) {
    setMoved(true);
    setDesign(next);
  }
  useEffect(() => {
    if (paused) return;
    let seconds = 0;
    const timer = setInterval(() => {
      if (document.hidden) return;   // not being looked at, so don't count this second
      seconds += 1;
      if (seconds >= SWAP_EVERY_SECONDS) swapTo(design === "cards" ? "laptop" : "cards");
    }, 1000);
    return () => clearInterval(timer);   // a new design (or a pop-up) starts the count again
  }, [design, paused]);

  return (
    <div className="lp" data-theme={theme}>
      {/* FIRST SCREEN: the two Figma designs on the two designs take turns, sliding in from the right every 15 seconds.
          The theme (light/dark) is the visitor's choice and colours both sides. */}
      <div className={`lp-flip show-${design}${moved ? " moved" : ""}`}>
        <div className="lp-flip-inner">
          <div className={`lp-face ${design === "cards" ? "in" : "out"}`} inert={design !== "cards"}><CardsScreen {...firstProps} /></div>
          <div className={`lp-face ${design === "laptop" ? "in" : "out"}`} inert={design !== "laptop"}><LaptopScreen {...firstProps} /></div>
        </div>
        <div className="lp-flip-dots" role="group" aria-label="Choose the top design">
          {["cards", "laptop"].map((d) => (
            <button key={d} type="button" aria-pressed={design === d} onClick={() => { if (d !== design) swapTo(d); }}
              aria-label={d === "cards" ? "Show the cards design" : "Show the laptop design"} />
          ))}
        </div>
      </div>

      <main>
        <section id="how" className="lp-section">
          <p className="lp-eyebrow">How it works</p>
          <h2>Three steps to a calmer payday</h2>
          <ol className="lp-steps">
            {STEPS.map(([title, text], i) => (
              <li key={title}>
                <span className="lp-step-num">{i + 1}</span>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section id="features" className="lp-section">
          <p className="lp-eyebrow">Features</p>
          <h2>Everything your salary needs</h2>
          <ul className="lp-features">
            {FEATURES.map(([title, text]) => (
              <li key={title}><h3>{title}</h3><p>{text}</p></li>
            ))}
          </ul>
        </section>

        <section id="security" className="lp-section lp-security">
          <div>
            <p className="lp-eyebrow">Security</p>
            <h2>Built with care for your money</h2>
            <p>PaySplit runs on regulated partners for identity checks and payments. This build uses their sandbox, so no real money moves.</p>
          </div>
          <ul className="lp-checks">
            <li>We keep only the last 4 digits of your BVN or NIN</li>
            <li>Payment messages are checked with a digital signature before we act on them</li>
            <li>Account numbers are masked unless you choose to show them</li>
            <li>Every action on your money is written to an audit log</li>
          </ul>
        </section>

        <section id="about" className="lp-section lp-about">
          <p className="lp-eyebrow">About PaySplit</p>
          <h2>For salary earners who want payday to run itself</h2>
          <p>PaySplit gives you a dedicated salary account and splits every salary the moment it arrives: rent and bills first, then savings, then the people you support. You set the rules once; PaySplit follows them every month and keeps a record of every naira.</p>
        </section>

        <section id="blog" className="lp-section">
          <p className="lp-eyebrow">Blog</p>
          <h2>Short guides to splitting your salary</h2>
          <ul className="lp-features">
            {GUIDES.map(([title, text]) => (
              <li key={title}><h3>{title}</h3><p>{text}</p></li>
            ))}
          </ul>
        </section>

        <section id="contact" className="lp-section lp-about">
          <p className="lp-eyebrow">Contact</p>
          <h2>Questions about this build?</h2>
          <p>PaySplit was built for the Talent Nation Build Practical and runs in sandbox mode. The code, setup guide and design decisions are on{" "}
            <a href="https://github.com/joywuese74-web/Paysplit-for-TalentNation" target="_blank" rel="noreferrer">GitHub</a>.</p>
        </section>

        <section className="lp-cta">
          <h2>Ready for your next payday?</h2>
          <button type="button" className="lp-btn" onClick={getStarted}>{user ? "Go to Dashboard" : "Create your account"} <Arrow /></button>
        </section>
      </main>

      <footer className="lp-footer">
        <a href="/" className="lp-brand small"><Logo size={20} /> <span>Paysplit</span></a>
        <p>© {new Date().getFullYear()} PaySplit · Built for the Talent Nation Build Practical · Sandbox only: no real money moves.</p>
      </footer>

      {mode === "signup" && (
        <SignupModal
          onClose={close}
          onSwitchToLogin={() => open("login")}
          onDone={(email) => { rememberEmail(email); open("verify"); }}
        />
      )}
      {mode === "verify" && pendingEmail && (
        <VerifyModal email={pendingEmail} onClose={close} onVerified={() => { sessionStorage.removeItem(PENDING_KEY); open("welcome"); }} />
      )}
      {mode === "login" && (
        <LoginModal
          onClose={close}
          onSwitchToSignup={() => open("signup")}
          onLoggedIn={() => navigate("/dashboard")}
          onNeedsVerification={(email) => { rememberEmail(email); open("verify"); }}
          onForgotPassword={(email) => { setForgotEmail(email); open("forgot"); }}
        />
      )}
      {mode === "forgot" && (
        <ForgotPasswordModal
          initialEmail={forgotEmail}
          onClose={close}
          onBackToLogin={() => open("login")}
          onDone={() => navigate("/dashboard")}
        />
      )}
      {mode === "welcome" && user && (
        <WelcomeModal firstName={user.firstName} onDashboard={() => navigate("/dashboard")} onKyc={() => navigate("/kyc")} />
      )}
    </div>
  );
}
