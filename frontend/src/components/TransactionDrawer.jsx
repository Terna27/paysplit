import { useEffect } from "react";
import StatusPill from "./StatusPill";
import { CloseIcon } from "./Icons";
import { naira, typeLabel } from "../format";

const SIGN = { in: "+", out: "−", move: "" };

// Slides in from the right with everything about one transaction, plus a printable receipt
export default function TransactionDrawer({ transaction: t, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const when = new Date(t.createdAt).toLocaleString("en-NG", { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Lagos" });

  return (
    <div className="drawer-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Transaction details">
        <div className="pc-head">
          <strong>Transaction details</strong>
          <button type="button" className="icon-close" onClick={onClose} aria-label="Close"><CloseIcon /></button>
        </div>

        <div id="receipt">
          <p className="receipt-label muted small center">PaySplit receipt</p>
          <p className={`receipt-amount amount-${t.direction}`}>{SIGN[t.direction]}{naira(t.amountKobo)}</p>
          <p className="center"><StatusPill status={t.status} /></p>
          <dl className="pc-details">
            <dt>Reference</dt><dd>{t.displayRef}</dd>
            <dt>Type</dt><dd>{typeLabel(t.type)}</dd>
            <dt>Category</dt><dd><span className="tag">{t.category}</span></dd>
            <dt>Description</dt><dd>{t.description}</dd>
            <dt>Source</dt><dd>{t.from}</dd>
            <dt>Destination</dt>
            <dd>
              {t.beneficiary ? <>{t.beneficiary.name}<br /><small className="muted">{t.beneficiary.bankName} {t.beneficiary.accountNumberMasked}</small></> : t.to}
            </dd>
            {t.narration && <><dt>Narration</dt><dd>{t.narration}</dd></>}
            <dt>Date</dt><dd>{when}</dd>
            {t.failureReason && <><dt>Reason</dt><dd className="bad">{t.failureReason}</dd></>}
            <dt>Ledger reference</dt><dd className="break tiny">{t.reference}</dd>
          </dl>
        </div>

        <div className="drawer-actions">
          <button type="button" className="btn-outline" onClick={onClose}>Close</button>
          <button type="button" className="btn-primary" onClick={() => window.print()}>Export receipt</button>
        </div>
      </aside>
    </div>
  );
}
