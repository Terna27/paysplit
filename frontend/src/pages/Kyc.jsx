import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../AuthContext";
import ErrorBox from "../components/ErrorBox";
import ErrorList from "../components/ErrorList";
import IdentityDialog from "../components/IdentityDialog";
import { monitorKyc } from "../kycMonitor";
import Stepper from "../components/Stepper";

const STEPS = [
  {title:"Profile Basics",text:"Name, country and phone"},
  {title:"Identity & liveness",text:"Verify with Dojah"},
  {title:"Salary account",text:"Sandbox bank account"},
];

// Page title + "Dashboard › Complete KYC" (Figma)
function KycHeader({ children }) {
  return (
    <div className="page-head">
      <div>
        <nav className="breadcrumb" aria-label="Breadcrumb"><Link to="/dashboard">Dashboard</Link> › <span>Complete KYC</span></nav>
        <h1>Complete KYC</h1>
        <p className="muted">Complete your profile and verify your identity to set up your sandbox salary account.</p>
      </div>
      {children}
    </div>
  );
}

export default function Kyc() {
  const {user,reloadUser} = useAuth();
  const {data:state,loading,error,reload} = useApi("/api/kyc/status");
  const [busy,setBusy] = useState(false);
  const [errors,setErrors] = useState([]);
  const [url,setUrl] = useState("");
  const [notice,setNotice] = useState("");
  const [editing,setEditing] = useState(false);
  const checking = useRef(false);
  const [hint,setHint] = useState("");
  const pending = state?.kyc_status === "pending";
  const latestReload = useRef(reloadUser);
  useEffect(() => { latestReload.current = reloadUser; }, [reloadUser]);
  useEffect(() => {
    if (!pending || busy || editing || loading) return;
    return monitorKyc({
      api, active: Boolean(url),
      subscribe(check) {
        window.addEventListener("focus", check);
        document.addEventListener("visibilitychange", check);
        return () => {
          window.removeEventListener("focus", check);
          document.removeEventListener("visibilitychange", check);
        };
      },
      visible: () => !document.hidden,
      onResult(result) {
        setUrl("");
        setErrors([]);
        setNotice(result.kyc_complete ? "Identity verified. You can now set up your salary account." :
          result.kyc_status === "rejected" ? "Verification unsuccessful. Review your details and try again." :
          "Verification submitted. Your identity is still under review.");
        reload();
        latestReload.current();
      },
      onDelay(stopped) {
        const msg = stopped ? "Automatic checks paused. Close and check verification status to continue." :
          "Connection interrupted. PaySplit is retrying automatically.";
        if (url) setHint(msg);
        else setNotice(stopped ? "Check verification status to resume automatic checks." : msg);
      }
    });
  }, [pending, busy, editing, loading, reload, url]);
  const waiting = ["pending", "in_review"].includes(state?.kyc_status);
  useEffect(() => {
    if (!waiting || pending || busy || editing || loading) return;
    async function refresh() {
      if (document.hidden || checking.current) return;
      checking.current = true;
      try {
        await api("/api/kyc/refresh", {method:"POST"});
        setErrors([]);
        setNotice("");
        reload();
        await reloadUser();
      } catch {
        setErrors(["Could not refresh verification. Select Check verification status to retry."]);
      } finally { checking.current = false; }
    }
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [waiting, pending, busy, editing, loading, reload, reloadUser]);
  if (loading) return <p className="page-loading">Checking verification…</p>;
  if (error) return <ErrorBox error={error} onRetry={reload}/>;
  const step = !state.profile_complete || editing ? 0 : !state.kyc_complete ? 1 : 2;
  const status = state.kyc_status;
  const account = state.salary_account_status;
  async function run(path,method="POST",body) {
    if (busy || checking.current) return;
    setBusy(true);
    setErrors([]);
    setNotice("");
    setUrl("");
    setHint("");
    try {
      const result = await api(path,{method,body});
      if (path === "/api/kyc/fresh" && result.updated) setNotice("Your verification status has changed. Check the result below.");
      else if (path === "/api/kyc/start" || path === "/api/kyc/fresh") setUrl(result.url);
      else if (path === "/api/kyc/restart") {
        setEditing(true);
        setNotice("Previous attempt closed. Check your details and complete a new verification.");
      } else if (path === "/api/me/details") {
        setEditing(false);
        setNotice("Profile saved.");
      } else setNotice("Status updated.");
      reload();
      await reloadUser();
    } catch (err) {
      setErrors(err.messages || ["Could not complete this step. Please try again."]);
    } finally { setBusy(false); }
  }
  function save(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    run("/api/me/details","PUT",Object.fromEntries(form));
  }
  return (
    <div className="kyc-page">
      <KycHeader><Link to="/dashboard" className="btn-outline">Dashboard</Link></KycHeader>
      <div className="kyc-layout">
        <aside className="card kyc-side"><Stepper steps={STEPS} current={account==="active" && state.kyc_complete ? 3 : step}/></aside>
        <div>
          <p role="status">{notice}</p>
          <ErrorList errors={errors}/>
          {step===0 && <form className="card" onSubmit={save}>
            <h2 className="step-title">Profile Basics</h2>
            <div className="field-row">
              <label className="field">First name<input name="firstName" autoComplete="given-name" maxLength={100} required/></label>
              <label className="field">Last name<input name="lastName" autoComplete="family-name" maxLength={100} required/></label>
            </div>
            <label className="field">Email<input value={user.email} disabled/></label>
            <div className="field-row">
              <label className="field">Country<select disabled><option>Nigeria</option></select></label>
              <label className="field">Phone number<input name="phone" type="tel" autoComplete="tel" placeholder="08012345678" required/></label>
            </div>
            <p className="muted small">Use the names on your test ID. Your profile becomes locked during verification.</p>
            <button className="btn-primary" disabled={busy}>Save and continue</button>
            {editing && <button type="button" className="btn-outline" onClick={()=>setEditing(false)}>Cancel</button>}
          </form>}
          {step===1 && <article className="card">
            <h2 className="step-title">Identity and liveness</h2>
            <p>Status · {status.replaceAll("_"," ")}</p>
            {status==="in_review" && state.review_reason==="name_mismatch" ? <>
              <p role="alert">Your profile name does not match the identity returned by Dojah. Waiting will not resolve this mismatch.</p>
              <p>Use the assigned sandbox identity for this account. If you need another test identity, contact support.</p>
              <button type="button" className="btn-outline" disabled={busy} onClick={() => {
                if (window.confirm("Close this attempt? You will need to verify your identity and liveness again.")) run("/api/kyc/restart");
              }}>Correct details and restart</button>
            </> : status==="in_review" ?
              <p>PaySplit still needs to confirm your identity. Check that your profile names match the sandbox identity. If this persists, contact support for review.</p> :
              <p>Use your sandbox details. Complete the check inside PaySplit and your status will update automatically.</p>}
            {["not_started","rejected"].includes(status) && <button className="btn-outline" disabled={busy} onClick={()=>setEditing(true)}>Update profile</button>}
            {url && status==="pending" && <IdentityDialog url={url} message={hint}
              onExit={() => run("/api/kyc/refresh")} />}
            {!url && ["not_started","rejected","pending"].includes(status) && <button className="btn-primary" disabled={busy} onClick={()=>run("/api/kyc/start")}>{status==="not_started"?"Start verification":"Resume verification"}</button>}
            {!url && status==="pending" && <div>
              <p>If Dojah skipped the ID or selfie step and PaySplit still shows pending after five minutes, start a fresh check.</p>
              <button type="button" className="btn-outline" disabled={busy} onClick={() => {
                if (window.confirm("Replace this pending session? Progress in the old session will be lost."))
                  run("/api/kyc/fresh");
              }}>Start fresh verification</button>
            </div>}
            {["pending","in_review"].includes(status) && <button className="btn-outline" disabled={busy} onClick={()=>run("/api/kyc/refresh")}>Check verification status</button>}
            {status==="approved" && <p>Liveness is incomplete. Contact support for review.</p>}
          </article>}
          {step===2 && <article className="card">
            <h2 className="step-title">Salary account</h2>
            <p className="pill pill-success">Identity and liveness verified</p>
            <p>Sandbox account · {account.replaceAll("_"," ")}</p>
            {account==="active" ? <Link to="/profile" className="btn-primary">View account details</Link> :
              ["pending","not_created"].includes(account) ?
                <button className="btn-primary" disabled={busy} onClick={()=>run("/api/salary-account","POST",{confirmed:true})}>
                  {account==="pending"?"Refresh sandbox account":"Create sandbox salary account"}
                </button> : <p>Contact support to review your account status.</p>}
          </article>}
        </div>
      </div>
    </div>
  );
}
