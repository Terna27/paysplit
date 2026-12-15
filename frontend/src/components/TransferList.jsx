import { useState } from "react";
import { receipt } from "../api";
import { saveFile } from "../ledger";
import { useApi } from "../hooks/useApi";
import { naira, shortDate } from "../format";
import StatusPill from "./StatusPill";
import ErrorBox from "./ErrorBox";

export default function TransferList({ beneficiaries, onRefresh }) {
  const [page, setPage] = useState(1);
  const [downloadError, setDownloadError] = useState(false);
  const { data, error, loading, reload } = useApi(
    `/api/transactions?type=beneficiary_transfer&page=${page}`
  );
  const names = new Map(beneficiaries.map(b => [`beneficiary:${b.id}`, b.name]));

  async function download(row) {
    setDownloadError(false);
    try {
      saveFile(await receipt(row), `receipt-${row.id}.pdf`);
    } catch {
      setDownloadError(true);
    }
  }

  return (
    <article className="card transfers-card">
      <div className="card-head">
        <h2>Outgoing transfers</h2>
        <button type="button" className="btn-ghost" onClick={() => { reload(); onRefresh(); }}>Refresh</button>
      </div>
      {loading && <p className="muted">Loading…</p>}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {downloadError && <p role="alert">Could not download the receipt. Please try again.</p>}
      {data?.items.length === 0 && <p className="muted state-box">No transfers on this page.</p>}
      {data?.items.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>To</th><th>Salary split rule</th><th>Date</th><th>Status</th><th className="num">Amount</th><th /></tr></thead>
            <tbody>
              {data.items.map(t => (
                <tr key={t.id}>
                  <td>{t.destination_label || names.get(t.destination) || "Beneficiary"}</td>
                  <td>{t.description}</td>
                  <td>{shortDate(t.createdAt)}</td>
                  <td><StatusPill status={t.status} /></td>
                  <td className="num">{naira(t.amountKobo)}</td>
                  <td>{t.receiptAvailable && (
                    <button type="button" className="link" onClick={() => download(t)}>Receipt</button>
                  )}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(page > 1 || data?.hasNext) && (
        <div className="card-head">
          <button className="btn-ghost" disabled={loading || page === 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span>Page {page}</span>
          <button className="btn-ghost" disabled={loading || !data?.hasNext} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
    </article>
  );
}
