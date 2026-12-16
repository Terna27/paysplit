// Trust only the authenticated server. Never accept a result via postMessage.
export function monitorKyc({api, onResult, onDelay, visible, schedule=setTimeout,
  cancel=clearTimeout, active=false, subscribe, now=Date.now}) {
  const until = now() + 600000;
  let ended = false, running=false, timer, nextSync = now()+(active ? 8000 : 20000), errors=0;
  async function check() {
    if (ended || running) return;
    if (now() >= until) {
      ended = true;
      onDelay(true);
      return;
    }
    if (visible()) {
      running=true;
      try {
        let state = await api("/api/kyc/status");
        if (ended) return;
        if (state.kyc_status === "pending" && now() >= nextSync) {
          nextSync = now()+(active ? 10000 : 30000);
          const result = await api("/api/kyc/refresh", {method:"POST"});
          if (ended) return;
          if (result.status !== "pending") state = await api("/api/kyc/status");
        }
        if (ended) return;
        if (["approved","rejected","in_review"].includes(state.kyc_status)) {
          ended = true;
          onResult(state);
          return;
        }
        errors=0;
      } catch {
        if (ended) return;
        if (++errors === 3) onDelay(false);
      } finally { running=false; }
    }
    if (!ended) timer=schedule(check, errors ? 12000 : active ? 2500 : 5000);
  }
  timer=schedule(check, active ? 2000 : 4000);
  const unsubscribe = active && subscribe ? subscribe(() => {
    if (ended || running || !visible()) return;
    cancel(timer);
    return check();
  }) : null;
  return () => { ended=true; cancel(timer); unsubscribe?.(); };
}
