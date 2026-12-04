import { createFileRoute } from "@tanstack/react-router";
import { auth } from "@/lib/auth/server";

/**
 * Better Auth, mounted same-origin at /api/auth/*.
 *
 * Multi-cookie responses are relayed through the raw Node response when one
 * is available. The Node/SRVX transport used by this deployment collapses
 * duplicate `Set-Cookie` headers to their last value whenever the underlying
 * ServerResponse already carries that header set earlier in the chain, which
 * dropped Better Auth's `session_token` cookie (sign-in emits session token +
 * cookie-cache cookies) and left every session unreadable. Writing the full
 * cookie array via `setHeader` first and re-shelling the Web response without
 * its `Set-Cookie` headers preserves all of them; a writeHead() that no longer
 * carries `Set-Cookie` cannot overwrite the stored array. Runtimes without an
 * attached Node response (none in this deployment) fall through and rely on
 * their own multi-value Set-Cookie serialization.
 */
interface NodeServerResponseLike {
  headersSent: boolean;
  setHeader: (name: string, value: string | string[]) => unknown;
}

async function runAuth(request: Request): Promise<Response> {
  const response = await auth.handler(request);
  const cookies = response.headers.getSetCookie();
  if (cookies.length <= 1) return response;
  const nodeRes = (
    request as unknown as {
      runtime?: { node?: { res?: NodeServerResponseLike } };
    }
  ).runtime?.node?.res;
  if (!nodeRes || nodeRes.headersSent) return response;
  nodeRes.setHeader("set-cookie", cookies);
  // Return a response shell WITHOUT Set-Cookie so the downstream flat-array
  // `writeHead` cannot overwrite the array stored above.
  const headers = new Headers(response.headers);
  headers.delete("set-cookie");
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

export const Route = createFileRoute("/api/auth/$")({
  server: {
    handlers: {
      GET: ({ request }) => runAuth(request),
      POST: ({ request }) => runAuth(request),
    },
  },
});
