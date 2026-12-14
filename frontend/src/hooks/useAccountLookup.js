import { useEffect, useState } from "react";
import { api } from "../api";

// As soon as a 10-digit account number is typed, ask the bank whose account it is.
// Returns { name, checking, problem }: name is the bank's account name once found.
export function useAccountLookup(bankCode, bankName, accountNumber) {
  const [result, setResult] = useState({ key: "", name: null, problem: null });
  const key = `${bankCode}:${accountNumber}`;
  const ready = /^\d{10}$/.test(accountNumber);

  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    api("/api/transfers/check-account", { method: "POST", body: { bankCode, bankName, accountNumber } })
      .then((r) => !cancelled && setResult({ key, name: r.accountName, problem: null }))
      .catch((err) => !cancelled && setResult({ key, name: null, problem: err.messages?.[0] || "We couldn't check that account." }));
    return () => { cancelled = true; };
  }, [key, ready, bankCode, bankName, accountNumber]);

  // Only trust an answer for the account number that is in the box right now
  const current = ready && result.key === key;
  return {
    name: current ? result.name : null,
    problem: current ? result.problem : null,
    checking: ready && !current,
  };
}
