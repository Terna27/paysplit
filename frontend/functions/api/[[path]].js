// Keep the upstream fixed. Never forward browser cookies or follow redirects.
const backend = "https://paysplit-backend-a8ap.onrender.com";
const routes = /^\/api\/(auth|admin|beneficiaries|dashboard|health|kyc|notifications|onboarding|salary-account|settings|split-history|split-rules|splits|transactions|wallets)(\/[a-zA-Z0-9_.-]+)*$/;

function failure(detail,status) {
  return Response.json({detail},{status,headers:{"Cache-Control":"no-store"}});
}

export async function onRequest({request}) {
  const url = new URL(request.url);
  if (!routes.test(url.pathname)) return failure("Unknown API route",404);
  const method = request.method;
  if (!["GET","POST","PUT","DELETE"].includes(method)) return failure("Method unavailable",405);
  const headers = new Headers();
  for (const key of ["Authorization","Accept","Content-Type"]) {
    if (request.headers.has(key)) headers.set(key,request.headers.get(key));
  }
  try {
    const response = await fetch(backend+url.pathname.slice(4)+url.search,{
      method,headers,redirect:"manual",body:method==="GET"?undefined:request.body,
    });
    if (response.status>=300 && response.status<400) return failure("Unexpected API redirect",502);
    const output = new Headers({"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"});
    for (const key of ["Content-Type","Content-Disposition","Retry-After","WWW-Authenticate"]) {
      if (response.headers.has(key)) output.set(key,response.headers.get(key));
    }
    return new Response(response.body,{status:response.status,headers:output});
  } catch {
    return failure("Could not reach the PaySplit backend. Try again shortly.",502);
  }
}
