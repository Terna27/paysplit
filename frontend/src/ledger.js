const types = {
  bank_deposit: ["bank_deposit", "Bank deposit", "in"],
  salary: ["salary_in", "Salary", "in"],
  wallet: ["wallet_allocation", "Wallet", "move"],
  beneficiary: ["beneficiary_transfer", "Beneficiary", "out"],
  wallet_funding: ["wallet_funding", "Wallet funding", "move"],
  wallet_return: ["wallet_to_salary", "Wallet return", "move"],
  transfer_refund: ["reversal", "Refund", "in"],
};

export function entry(row) {
  const [type, category, direction] = types[row.kind] || [row.kind, "Other", "move"];
  return { ...row, type, category, direction, displayRef: row.reference.slice(0, 8),
    createdAt: row.recorded_at, amountKobo: row.amount_kobo, from: row.source_label ?? row.source, to: row.destination_label ?? row.destination,
    failureReason: row.next_step, receiptAvailable: row.receipt_available === true &&
      ["confirmed","completed"].includes(row.status) };
}

export async function ledgerPage(path, request) {
  const query = new URLSearchParams(path.split("?")[1]);
  const page = Number(query.get("page")) || 1;
  const limit = 20;
  const params = new URLSearchParams({ offset: String((page - 1) * limit), limit: String(limit + 1) });
  for (const [field, key] of Object.entries({search:"search",status:"status",from:"start",to:"end",
    walletId:"wallet_id",beneficiaryId:"beneficiary_id"})) {
    if (query.get(field)) params.set(key, query.get(field));
  }
  const kind = Object.keys(types).find(k => types[k][0] === query.get("type"));
  if (kind) params.set("kind",kind);
  const rows = await request("/api/transactions?" + params);
  return { page, hasNext: rows.length > limit, items: rows.slice(0,limit).map(entry) };
}

export function saveFile(blob, name) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(blob);
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
