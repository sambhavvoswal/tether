// Same-origin proxy from the Vercel site to the Tether API on Render.
//
// vercel.json rewrites /api/* here (as /api/proxy?__path=...). A plain external
// rewrite is not used because Render answers requests from Vercel's edge with its
// "service waking up" page even while the service is running; a function in
// Singapore (next to Render and Neon) reaches the API normally.
//
// Keeping the API same-origin means the SameSite=Strict refresh cookie keeps working.

const UPSTREAM = (process.env.TETHER_API_ORIGIN || "https://tether-api-ltl8.onrender.com").replace(/\/$/, "");

// A sleeping free Render service can take ~50 s to wake. While it does, Render
// returns an HTML holding page; keep retrying until the real API answers.
const WAKE_DEADLINE_MS = 55_000;
const RETRY_DELAY_MS = 2_500;

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
  "host",
  "content-length",
]);

function upstreamUrl(request) {
  const url = new URL(request.url);
  const path = (url.searchParams.get("__path") || "").replace(/^\/+/, "");
  url.searchParams.delete("__path");
  const query = url.searchParams.toString();
  return `${UPSTREAM}/api/${path}${query ? `?${query}` : ""}`;
}

function forwardHeaders(request) {
  const headers = new Headers();
  for (const [key, value] of request.headers) {
    if (!HOP_BY_HOP.has(key.toLowerCase()) && !key.toLowerCase().startsWith("x-vercel-")) {
      headers.set(key, value);
    }
  }
  const clientIp = request.headers.get("x-real-ip") || request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  if (clientIp) headers.set("x-forwarded-for", clientIp);
  headers.set("x-forwarded-proto", "https");
  headers.set("x-forwarded-host", new URL(request.url).host);
  return headers;
}

function isRenderHoldingPage(response) {
  return (response.headers.get("content-type") || "").includes("text/html");
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function proxy(request) {
  const target = upstreamUrl(request);
  const method = request.method.toUpperCase();
  const body = method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer();
  const started = Date.now();

  let upstream;
  for (;;) {
    try {
      upstream = await fetch(target, { method, headers: forwardHeaders(request), body, redirect: "manual" });
      // The API only returns JSON/files, never HTML: an HTML 200 is Render's wake-up page.
      if (!isRenderHoldingPage(upstream) || Date.now() - started > WAKE_DEADLINE_MS) break;
      await upstream.body?.cancel();
    } catch (err) {
      if (Date.now() - started > WAKE_DEADLINE_MS) {
        return Response.json({ detail: "The server is starting up. Please try again in a moment." }, { status: 503 });
      }
      console.error("proxy fetch failed", err);
    }
    await sleep(RETRY_DELAY_MS);
  }

  const headers = new Headers();
  for (const [key, value] of upstream.headers) {
    const k = key.toLowerCase();
    // fetch() already decoded the body; set-cookie is copied one by one below.
    if (HOP_BY_HOP.has(k) || k === "content-encoding" || k === "set-cookie") continue;
    headers.set(key, value);
  }
  for (const cookie of upstream.headers.getSetCookie()) headers.append("set-cookie", cookie);
  headers.set("cache-control", upstream.headers.get("cache-control") || "no-store");

  return new Response(method === "HEAD" ? null : upstream.body, { status: upstream.status, headers });
}

export const GET = proxy;
export const HEAD = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
