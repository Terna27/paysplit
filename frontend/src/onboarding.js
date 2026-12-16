export async function onboarding(path, {method="GET",body}, request, ApiError) {
  if (path === "/api/kyc/status" && method === "GET") return request(path);
  if (["/api/kyc/start","/api/kyc/fresh"].includes(path) && method === "POST") {
    const result = await request(path,{method});
    if (path === "/api/kyc/fresh" && result.status === "updated") return {updated:true};
    if (!/^https:\/\/identity\.dojah\.io\/verify\/[A-Za-z0-9_-]{1,200}$/.test(result.verification_url))
      throw new ApiError(["The verification link is unavailable. Please try again."],502);
    return {url:result.verification_url};
  }
  if (path === "/api/kyc/restart" && method === "POST") return request(path,{method});
  if (path === "/api/kyc/refresh" && method === "POST") return request(path,{method});
  if (path === "/api/salary-account" && method === "POST") {
    if (body?.confirmed !== true) throw new ApiError(["Confirm the sandbox account request."],400);
    return request(path,{method});
  }
  if (path === "/api/notifications/preferences") {
    if (method === "GET") return request(path);
    if (method === "PUT") {
      const days = body?.payday_days_before;
      if (days !== null && (!Number.isInteger(days) || days<1 || days>7))
        throw new ApiError(["Choose 1 to 7 days or turn reminders off."],400);
      return request(path,{method,body:{payday_days_before:days}});
    }
  }
  throw new ApiError(["Unsupported onboarding action."],400);
}
