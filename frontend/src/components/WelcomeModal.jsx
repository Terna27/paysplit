import Modal from "./Modal";

function StarIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9L12 2.5z" />
    </svg>
  );
}

// The big tick in a dark-blue circle, with soft light rays behind it (Figma)
function SuccessBadge() {
  return (
    <div className="welcome-badge" aria-hidden="true">
      <div className="welcome-rays" />
      <div className="welcome-tick">
        <svg viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 12.5l4.5 4.5L19 7.5" />
        </svg>
      </div>
    </div>
  );
}

// Shown right after someone confirms their email (Figma "Welcome to PaySplit, Paul")
export default function WelcomeModal({ firstName, onDashboard, onKyc }) {
  return (
    <Modal
      title={`Welcome to PaySplit, ${firstName}`}
      subtitle="Your account and security credentials are confirmed. Let's personalise your profile and set up your salary partitions in under 3 minutes."
      onClose={onDashboard}
      showLogo={false}
      showClose={false}
      className="welcome-modal"
      top={<SuccessBadge />}
    >
      <div className="steps">
        <div className="step-card">
          <span className="step-tag"><StarIcon /> Step 1</span>
          <strong>Profile &amp; Identity Verification</strong>
          <small>Biometric liveness</small>
        </div>
        <div className="step-card">
          <span className="step-tag"><StarIcon /> Step 2</span>
          <strong>Setup Checklist</strong>
          <small>Income, wallets &amp; rules</small>
        </div>
      </div>
      <div className="modal-actions welcome-actions">
        <button type="button" className="btn-outline" onClick={onDashboard}>Go to Dashboard</button>
        <button type="button" className="btn-primary" onClick={onKyc}>Continue to KYC</button>
      </div>
    </Modal>
  );
}
