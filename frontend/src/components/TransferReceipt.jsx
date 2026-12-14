import Modal from "./Modal";
import StatusPill from "./StatusPill";
import { naira } from "../format";

// A receipt for one transfer out of PaySplit, with a Print / Save as PDF button
export default function TransferReceipt({ transfer: t, onClose }) {
  const when = new Date(t.updatedAt || t.createdAt).toLocaleString("en-NG", { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Lagos" });
  return (
    <Modal title="Transfer receipt" onClose={onClose} showLogo>
      <div className="receipt" id="receipt">
        <p className="receipt-amount">{naira(t.amountKobo)}</p>
        <p className="center"><StatusPill status={t.status} /></p>
        <dl className="pc-details">
          <dt>To</dt><dd>{t.beneficiary.name}</dd>
          <dt>Bank</dt><dd>{t.beneficiary.bankName}</dd>
          <dt>Account</dt><dd>{t.beneficiary.accountNumberMasked}</dd>
          <dt>Source</dt><dd>{t.source === "wallet" ? `Wallet: ${t.walletName}` : `Salary split (${t.ruleName})`}</dd>
          {t.narration && <><dt>Narration</dt><dd>{t.narration}</dd></>}
          <dt>Date</dt><dd>{when}</dd>
          <dt>Reference</dt><dd className="break small">{t.reference}</dd>
          {t.status === "failed" && <><dt>Reason</dt><dd>{t.failureReason}</dd></>}
        </dl>
      </div>
      <div className="modal-actions">
        <button type="button" className="btn-outline" onClick={onClose}>Close</button>
        <button type="button" className="btn-primary" onClick={() => window.print()}>Print / Save PDF</button>
      </div>
    </Modal>
  );
}
