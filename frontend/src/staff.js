export async function staffView(path, request, ApiError) {
  const person = p => ({...p, name:p.name || "Profile incomplete", kycStatus:p.setup.kyc_status,
    accountNumber:p.account,bankName:p.bank,createdAt:p.created_at});
  if (path === "/api/admin/overview") {
    const d = await request(path);
    const [users,salaries] = await Promise.all([request("/api/admin/users"),request("/api/admin/salaries")]);
    return {totalUsers:d.users,verifiedUsers:d.verified,pendingVerification:d.unverified,
      totalSalaryPaidKobo:d.confirmed_salary_kobo,salaryPayments:d.payments,
      recentUsers:users.slice(0,5).map(person),
      recentSalaries:salaries.slice(0,5).map(s=>({...s,userId:s.user_id,userName:s.reference,receivedAt:s.recorded_at,amountKobo:s.amount_kobo}))};
  }
  if (path.startsWith("/api/admin/users?")) return (await request(path)).map(person);
  if (path.startsWith("/api/admin/salaries?") ||
      /^\/api\/admin\/users\/[a-f0-9-]{36}(?:\/splits\/[a-f0-9-]{36})?$/i.test(path)) return request(path);
  throw new ApiError(["This admin action is unavailable."],403);
}
