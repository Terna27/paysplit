// Coloured status label. The word is always shown, so colour is never the only signal (accessibility).
const LABELS = {
  completed: "Completed", success: "Success", successful: "Successful", pending: "Pending", failed: "Failed",
  retrying: "Retrying", skipped: "Skipped", partially_completed: "Partially completed",
  active: "Active", paused: "Paused", draft: "Draft",
  approved: "Verified", awaiting_otp: "Needs code", rejected: "Rejected", in_review: "In review", not_started: "Not started",
  confirmed: "Confirmed", paid: "Paid",
};

export default function StatusPill({ status }) {
  return <span className={`pill pill-${status}`}>{LABELS[status] || status}</span>;
}
