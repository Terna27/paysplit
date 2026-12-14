import { useNavigate } from "react-router-dom";
import ProgressRing from "./ProgressRing";
import { CloseIcon } from "./Icons";

// "Complete your account setup" (Figma): progress ring + the 3 onboarding steps
export default function OnboardingPanel({ onboarding, onClose, onStartChecklist, onLogOut }) {
  const navigate = useNavigate();
  const { steps, percent } = onboarding;

  const rows = [
    { key: "signup", title: "Signup Account", text: "Create your Paysplit account", status: steps.signup },
    { key: "kyc", title: "Complete KYC", text: "Verify using a government-issued ID", status: steps.kyc,
      start: () => { onClose(); navigate("/kyc"); } },
    { key: "checklist", title: "Setup Checklist", text: "Add salary source and set your first rule", status: steps.checklist,
      start: () => { onClose(); onStartChecklist(); } },
  ];

  return (
    <div className="onboard-panel">
      <div className="pc-head">
        <strong>Complete Onboarding</strong>
        <button type="button" className="icon-close" onClick={onClose} aria-label="Close"><CloseIcon /></button>
      </div>
      <div className="onboard-top">
        <div>
          <h3>Complete your account setup</h3>
          <p className="muted small">Verify your account to unlock splitting and get a dedicated account number.</p>
        </div>
        <ProgressRing percent={percent} />
      </div>
      <ul className="onboard-steps">
        {rows.map((r) => (
          <li key={r.key}>
            <span>
              <strong>{r.title}</strong>
              <small className="muted">{r.text}</small>
            </span>
            {r.status === "done" && <span className="pill pill-success">✓ Done</span>}
            {r.status === "in_review" && <span className="pill pill-in_review">In review</span>}
            {r.status === "todo" && <button type="button" className="btn-primary btn-sm" onClick={r.start}>Start</button>}
          </li>
        ))}
      </ul>
      {onLogOut && (
        <div className="onboard-foot">
          <button type="button" className="link small" onClick={onLogOut}>Log out</button>
        </div>
      )}
    </div>
  );
}
