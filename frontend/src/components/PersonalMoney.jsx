import { useEffect, useState } from "react";
import Modal from "./Modal";
import { personal, naira } from "../api";
import "./personal.css";

export default function PersonalMoney({ hidden, onRefresh }) {
  const [account, setAccount] = useState(null);
  const [view, setView] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [review, setReview] = useState(null);
  const [receipt, setReceipt] = useState("");
  const [bankID, setBankID] = useState("");
  const [bankSource, setBankSource] = useState(false);
  const [pending, setPending] = useState("");
  useEffect(() => {
    let active = true;
    personal("state").then(data => {
      if (!active) return;
      setAccount(data);
      setBankID(data.bank_pending || "");
      if (data.tag) setPending(sessionStorage.getItem("peer:"+data.tag) || "");
    }).catch(e => {
      if (active && e.status !== 404) setError(e.message);
    });
    return () => { active = false; };
  }, []);
  if (!account) return error ? <p role="alert">PayTag unavailable. {error}</p> : null;
  const { tag, wallets } = account;
  const wallet = wallets[0];
  const funding = view === "Add money" || view === "Confirm funding";
  const storageKey = "peer:"+tag;
  function open(page) {
    if (busy) return;
    setView(page);
    setError("");
    if (!page) {
      setReview(null);
      setBankSource(false);
      if (view === "Transfer complete" || view === "PayTag ready" || view === "Deposit complete" || view === "Check deposit") onRefresh();
    }
  }
  function finish(result) {
    if (result?.status !== "completed" || !result.transaction_id) {
      throw new Error("Still unconfirmed. Check again before sending any more money.");
    }
    sessionStorage.removeItem(storageKey);
    setPending("");
    setReceipt(result.transaction_id);
    setView("Transfer complete");
  }
  async function checkBank(id) {
    const result = await personal("bank/check/"+encodeURIComponent(id), {});
    if (result.status === "completed" && result.transaction_id) {
      setReceipt(result.transaction_id);
      setBankID("");
      setView("Deposit complete");
    } else if (result.status === "failed") {
      setBankID("");
      setView("Add money");
      setError("Kora did not complete the payment. Check sandbox bank transfer access.");
    } else {
      setError("Awaiting Kora confirmation. Check again shortly.");
    }
  }
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    setBusy(true);
    setError("");
    try {
      if (view === "Set up PayTag") {
        if (data.pin !== data.repeat) throw new Error("Your PINs do not match.");
        delete data.repeat;
        await personal("setup", data);
        setView("PayTag ready");
      } else if (view === "Send money" || view === "Add money") {
        if (!/^\d{1,7}(\.\d{1,2})?$/.test(data.amount)) throw new Error("Enter a valid naira amount.");
        const [whole, fraction=""] = data.amount.split(".");
        const amount = Number(whole)*100 + Number(fraction.padEnd(2,"0"));
        if (amount < 1 || amount > (funding ? 100000000 : Math.min(wallet.kobo,100000000)))
          throw new Error("Check your balance and the ₦1,000,000 sandbox limit.");
        if (funding && bankSource && (amount < 10000 || amount % 100))
          throw new Error("Enter whole naira from ₦100 to ₦1,000,000.");
        const next = await personal(funding && bankSource ? "bank/preview" : funding ? "fund/preview" : "preview", {tag:funding ? tag : data.tag.trim(), amount_kobo:amount});
        setReview(next);
        setView(funding ? "Confirm funding" : "Confirm transfer");
      } else if (view === "Confirm transfer" || view === "Confirm funding") {
        const { tag, amount_kobo, request_id, expires, signature } = review;
        if (funding && bankSource) {
          setBankID(request_id);
          setView("Check deposit");
          try {
            const result = await personal("bank", { tag, amount_kobo, request_id, expires, signature,
              confirmed:true, pin:data.pin });
            if (result.status === "failed") {
              setBankID("");
              setView("Add money");
              throw new Error("Kora declined this request. Check bank transfer API access.");
            }
          } catch (e) {
            if ([403,409,422].includes(e.status)) {
              setBankID("");
              setView(e.status === 403 ? "Confirm funding" : "Add money");
            }
            throw e;
          }
          await checkBank(request_id);
          return;
        }
        const reference = funding ? "fund:"+request_id : request_id;
        sessionStorage.setItem(storageKey, reference);
        setPending(reference);
        try {
          finish(await personal(funding ? "fund" : "send", { tag, amount_kobo, request_id, expires, signature,
            confirmed:true, pin:data.pin }));
        } catch (e) {
          if ([403,409,422].includes(e.status)) {
            sessionStorage.removeItem(storageKey);
            setPending("");
            if (e.status === 409) setView(funding ? "Add money" : "Send money");
          } else setView("Check transfer");
          throw e;
        }
      } else if (view === "Check deposit") {
        await checkBank(bankID);
      } else if (view === "Check transfer") {
        const path = pending.startsWith("fund:") ? "fund/status/"+encodeURIComponent(pending.slice(5))
          : "status/"+encodeURIComponent(pending);
        finish(await personal(path));
      }
    } catch (e) {
      setError(e.message || "Please try again.");
    } finally {
      form.querySelectorAll("input[type=password]").forEach(field => { field.value=""; });
      setBusy(false);
    }
  }
  const pin = <label>Six-digit transaction PIN<input name="pin" type="password" autoComplete="off"
    required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} /></label>;
  return <>
    <section className="peer-actions card" aria-label="Personal payments">
      <div><strong>{tag || "PaySplit transfers"}</strong>
        <div className="small muted">{tag ? wallet.name+" · "+(hidden ? "₦ ••••••" : naira(wallet.kobo)) : "Choose a wallet to send and receive money"} · Sandbox</div>
      </div>
      {tag ? <>
        <button type="button" className="btn-outline" disabled={Boolean(pending)}
          onClick={() => open(bankID ? "Check deposit" : "Add money")}>
          {bankID ? "Check deposit" : "Add money"}</button>
        <button type="button" className="btn-outline" onClick={() => open("Receive money")}>Receive money</button>
        <button type="button" className="btn-primary" onClick={() => open(pending ? "Check transfer" : "Send money")}>
          {pending ? "Check transfer" : "Send money"}</button>
      </> : <button type="button" className="btn-primary" onClick={() => open("Set up PayTag")}>Set up PayTag</button>}
    </section>
    {view && <Modal title={view} showLogo={false} onClose={() => open("")}
      subtitle="PaySplit sandbox · No real money moves">
      <form key={view} className="peer-form" onSubmit={submit}>
        {view === "Set up PayTag" && <>
          <p>Choose carefully. Your PayTag and linked wallet cannot be changed here.</p>
          <label>PayTag<input name="tag" placeholder="@peterterna" required pattern="@?[a-zA-Z][a-zA-Z0-9_]{3,23}" /></label>
          <small>4–24 letters, numbers or underscores. Start with a letter.</small>
          <label>Send and receive from<select name="wallet_id" required defaultValue="">
            <option disabled value="">Choose your wallet</option>
            {wallets.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
          <label>Current PaySplit password<input required type="password" name="password" autoComplete="current-password" /></label>
          {pin}<label>Repeat PIN<input name="repeat" type="password" autoComplete="off" required inputMode="numeric" maxLength={6} /></label>
          <button className="btn-primary" disabled={busy}>Create PayTag</button>
        </>}
        {view === "PayTag ready" && <p>Your PayTag is ready. Close to refresh the dashboard.</p>}
        {view === "Receive money" && <>
          <strong>{tag}</strong><p>Share this PayTag with another enrolled sandbox user. Money goes to {wallet.name} without running salary rules.</p>
          <button type="button" className="btn-outline" onClick={async e => {
            const btn=e.currentTarget;
            try { await navigator.clipboard.writeText(tag); btn.textContent="Copied"; }
            catch { setError("Select and copy your PayTag above."); }
          }}>Copy PayTag</button>
        </>}
        {view === "Add money" && <>
          {account.bank_enabled && <label>Source<select value={bankSource ? "bank" : "salary"}
            onChange={e=>{setBankSource(e.target.value==="bank");setError("");}}>
            <option value="salary">Salary account</option>
            <option value="bank">Bank transfer · Kora sandbox</option>
          </select></label>}
          <p>To <strong>{wallet.name} ({tag})</strong></p>
          {bankSource && <small>Kora will simulate a bank payment after confirmation. Your salary balance stays unchanged.</small>}
          <label>Amount in naira<input required name="amount" inputMode="decimal" placeholder="10000.00" /></label>
          <small>No fee. This move won’t trigger your salary split rules.</small>
          <button className="btn-primary" disabled={busy}>Review amount</button>
        </>}
        {view === "Confirm funding" && <>
          <p>{bankSource ? "Kora sandbox" : "Salary account"} → <strong>{wallet.name} ({review.tag})</strong></p>
          <strong>{naira(review.amount_kobo)} · No fee</strong>
          {!bankSource && !hidden && <p>Available salary after this move · {naira(review.available_kobo-review.amount_kobo)}</p>}
          <small>Review expires in five minutes.</small>
          {pin}
          <button disabled={busy} className="btn-primary">{bankSource ? "Simulate deposit of" : "Add"} {naira(review.amount_kobo)}</button>
        </>}
        {view === "Send money" && <>
          <p>From {wallet.name} · {hidden ? "Balance hidden" : naira(wallet.kobo)}</p>
          <label>Recipient PayTag<input required name="tag" placeholder="@john" autoComplete="off" /></label>
          <label>Amount in naira<input required name="amount" inputMode="decimal" placeholder="5000.00" /></label>
          <button className="btn-primary" disabled={busy}>Review transfer</button>
        </>}
        {view === "Confirm transfer" && <>
          <p>From {wallet.name} to <strong>{review.name} ({review.tag})</strong></p>
          <strong>{naira(review.amount_kobo)} · No fee</strong>
          <small>Check the recipient and amount. Review expires in five minutes.</small>
          {pin}
          <button disabled={busy} className="btn-primary">Send {naira(review.amount_kobo)}</button>
        </>}
        {view === "Check deposit" && <>
          <p>Check this payment before requesting another deposit. Keep this reference for support.</p>
          <code>psbank-{bankID.replaceAll("-", "")}</code>
          <button className="btn-primary" disabled={busy}>Check deposit status</button>
        </>}
        {view === "Deposit complete" && <><p>Bank deposit confirmed. Close to refresh your wallet.</p><code>{receipt}</code></>}
        {view === "Check transfer" && <>
          <p>Check the last request before sending again. If it stays unconfirmed, contact support with this request ID.</p>
          <code>{pending}</code><button disabled={busy} className="btn-primary">Check status</button>
        </>}
        {view === "Transfer complete" && <><p>Transfer completed. Your transaction reference is</p><code>{receipt}</code></>}
        {error && <p role="alert">{error}</p>}
        {busy && <p role="status">Please wait…</p>}
        <button type="button" className="btn-outline" disabled={busy} onClick={() => open("")}>Close</button>
      </form>
    </Modal>}
  </>;
}
