import { useApi } from "../hooks/useApi";
import { saveFile } from "../ledger";
import { receipt } from "../api";
import { useEffect, useState } from "react";
import StatusPill from "./StatusPill";
import { CloseIcon } from "./Icons";
import { naira, typeLabel } from "../format";

const SIGN = { in: "+", out: "−", move: "" };

// Slides in from the right with everything about one transaction, plus a printable receipt
export default function TransactionDrawer({ transaction, onClose }) {
  const {data,error,loading,reload} = useApi("/api/transactions/"+transaction.id);
  const t = data || transaction;
  const [busy,setBusy] = useState(false);
  const [problem,setProblem] = useState("");
  async function download() {
    setBusy(true);
    setProblem("");
    try {
      saveFile(await receipt(t),"paysplit-receipt-"+t.id+".pdf");
    } catch(err) {
      setProblem(err.messages?.join(" ") || "Could not download receipt.");
    } finally { setBusy(false); }
  }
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
          <p className="receipt-label muted small center">PaySplit transaction</p>
          <p className={`receipt-amount amount-${t.direction}`}>{SIGN[t.direction]}{naira(t.amountKobo)}</p>
          <p className="center"><StatusPill status={t.status} /></p>
          <dl className="pc-details">
            <dt>Reference</dt><dd>{t.reference}</dd>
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
            {t.ledger_entry_id && <><dt>Ledger reference</dt><dd className="break tiny">{t.ledger_entry_id}</dd></>}
            {t.fee_kobo != null && <><dt>Fee</dt><dd>{naira(t.fee_kobo)}</dd></>}
          </dl>
        </div>

        {loading && <p>Checking receipt availability…</p>}
        {error && <button className="btn-outline" onClick={reload}>Retry transaction details</button>}
        {problem && <p role="alert" className="bad">{problem}</p>}
        {data && !data.receiptAvailable && <p>Receipts are available for confirmed or completed transactions.</p>}
        <div className="drawer-actions">
          <button type="button" className="btn-outline" onClick={onClose}>Close</button>
          {data?.receiptAvailable && <button type="button" className="btn-primary" disabled={busy} onClick={download}>Download PDF receipt</button>}
        </div>
      </aside>
    </div>
  );
}
