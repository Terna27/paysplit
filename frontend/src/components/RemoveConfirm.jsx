import { useState } from "react";
import Modal from "./Modal";
import ErrorList from "./ErrorList";

// "Remove this wallet / beneficiary?" pop-up (PRD FR-09, FR-12).
// blockedReason: shown instead of the Remove button when removing isn't allowed yet (e.g. money still in the wallet).
// onConfirm: does the removal; if it throws, its error messages are shown here.
export default function RemoveConfirm({ title, text, blockedReason, onConfirm, onClose }) {
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  async function remove() {
    setErrors([]);
    setBusy(true);
    try {
      await onConfirm();
    } catch (err) {
      setErrors(err.messages || ["Couldn't remove it. Please try again."]);
      setBusy(false);
    }
  }

  return (
    <Modal title={title} onClose={onClose} showLogo={false}>
      {blockedReason ? (
        <>
          <div className="form-errors" role="alert"><p>{blockedReason}</p></div>
          <div className="modal-actions single">
            <button type="button" className="btn-primary" onClick={onClose}>OK</button>
          </div>
        </>
      ) : (
        <>
          <p className="muted small">{text}</p>
          <ul className="muted small remove-points">
            <li>Its split rule is deleted, so no future salary goes to it.</li>
            <li>Your past transactions and split history stay as they are.</li>
            <li>This can't be undone, but you can create a new one at any time.</li>
          </ul>
          <ErrorList errors={errors} />
          <div className="modal-actions">
            <button type="button" className="btn-outline" onClick={onClose} disabled={busy}>Cancel</button>
            <button type="button" className="btn-primary danger-fill" onClick={remove} disabled={busy}>{busy ? "Removing…" : "Remove"}</button>
          </div>
        </>
      )}
    </Modal>
  );
}
