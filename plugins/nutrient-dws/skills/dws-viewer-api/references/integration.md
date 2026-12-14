# Add DWS Viewer to an existing application

Trace one authorized document from its source to the page that should show it. Reuse the app's
framework, identity and access checks, storage, server runtime, secret configuration, SDK version,
security headers and tests. Preserve downloads, manual workflows and unrelated routes. Don't
create a replacement app, upload page, database or MCP connection just to show a PDF.

## Choose the smallest change

- **The browser already has access:** Keep the existing file picker or protected retrieval.
  Have the backend issue a session without binding a DWS document. Pass the file and token to
  Web SDK. No file goes through the mint route. Authorize the file source independently.
- **Browser only:** With an approved [publishable key](https://www.nutrient.io/guides/dws-viewer/developer-guides/open-client-provided-documents.md)
  restricted to the intended origins, skip the mint route and go to the [embed guide](embed-guide.md).
  If per-user session issuance is required, use a trusted backend instead. Never expose a secret.
- **DWS storage or an existing managed ID:** Follow [managed documents](#managed-documents)
  and use the same session endpoint with a server-selected document binding. Don't upload on open.

For a backend-only request, implement and test the route without adding a browser component.
Use the application's HTTP client, not a production shell-out to the CLI. For a walkthrough,
explain the relevant steps without making changes.

## Before live use

Confirm the [Viewer application](https://dashboard.nutrient.io/viewer-api/), hosting region,
Viewer-enabled key, [plan and budget](https://www.nutrient.io/guides/dws-viewer/pricing.md)
with the account owner. A region choice isn't a blanket residency guarantee. Check
[retention and processing requirements](https://www.nutrient.io/guides/dws-viewer/privacy.md)
before storing a file. Don't create accounts, change region, loosen origins, adjust billing or
use private documents for a test. Missing approval doesn't block local mocks.

| Caller | Destination | What crosses the boundary |
|---|---|---|
| Browser | Same-origin app route, e.g. `POST /api/viewer-session` | Existing app auth and CSRF controls, JSON `{}`. Response: `200 {sessionToken}` with `Cache-Control: no-store`. |
| Trusted backend | `POST https://api.nutrient.io/viewer/sessions` | Secret Bearer key and server-built JSON. Response: `201` with top-level `jwt`. |
| Browser Web SDK | `https://api.pspdfkit.com` for app-provided authorization | `session` credential, not the app-provided PDF. The SDK makes this call. |
| Browser asset loader | `https://cdn.cloud.nutrient.io` if using the CDN | SDK scripts and assets, never the secret. |

For example, on a private attachment page, reuse the existing authorized PDF download as a
Blob. On Open, the browser checks the file and mount, calls the app's session route and passes
`sessionToken` plus fresh bytes to Web SDK. Next and Previous change pages on that instance;
Close unloads it. Neither navigation nor close needs another backend call to mint a token.

The local route name and `sessionToken` field are app conventions. Return only the JWT string
in that field, not the upstream envelope, `de_instance`, raw errors or secret. Never derive a
`serverUrl` from `de_instance`. If outbound access is restricted, allow server HTTPS to
`api.nutrient.io` by hostname, not fixed IP. Browser CSP is separate.

## Backend session route

1. Use the existing authenticated POST route pattern. Apply a small request limit, app CSRF
   checks and usage limits before contacting DWS. For an origin allowlist, use trusted config,
   not a value derived from incoming headers. Reject unknown origins. Keep any existing CSRF
   tokens on the app request, not the upstream request.
2. Authorize the user for the feature and, where applicable, the specific app record and tenant.
   Never accept raw DWS IDs, URLs, file bytes, permissions or token claims from the client.
3. Build the body on the server. For app-provided documents send `{}`; omit `document_id` and
   `allowed_documents` rather than sending `[]` or `"any"`. If needed, compute `exp` on the
   server in Unix seconds. See [session lifetime](viewer-decision-matrix.md#lifetime-connectivity-and-usage).

This server-only JavaScript example uses standard Request/Response APIs. Wire `authorize` to the
app's checks above. It must return `null` on denial, `{ kind: "app" }` for authorized app-provided
access, or `{ kind: "managed", id }` from a trusted record lookup. Never pass request JSON as the
access decision. `apiKey` and `allowedOrigin` come from private server configuration. The exact
origin check and ten-second timeout are example application policies, not DWS requirements.

```js
export async function viewerSession(request, { apiKey, allowedOrigin, authorize }) {
  const headers = { "Cache-Control": "no-store" };
  const fail = status => new Response(null, { status, headers });
  if (request.method !== "POST") return fail(405);
  if (!allowedOrigin || request.headers.get("Origin") !== allowedOrigin) return fail(403);
  if (!request.headers.get("Content-Type")?.match(/^application\/json(?:;|$)/i)) return fail(415);
  const input = await request.json().catch(() => null);
  if (!input || typeof input !== "object" || Array.isArray(input) || Object.keys(input).length) {
    return fail(400);
  }
  const access = await authorize(request);
  if (!access) return fail(403);
  if (!apiKey?.trim()) return fail(503);

  const body = {};
  if (access.kind === "managed") {
    if (typeof access.id !== "string" || !access.id.trim()) return fail(403);
    body.allowed_documents = [{ document_id: access.id, permissions: ["read"] }];
  } else if (access.kind !== "app") {
    return fail(403);
  }

  try {
    const response = await fetch("https://api.nutrient.io/viewer/sessions", {
      method: "POST",
      headers: { Authorization: `Bearer ${apiKey.trim()}`, "Content-Type": "application/json" },
      body: JSON.stringify(body), redirect: "error", signal: AbortSignal.timeout(10_000)
    });
    if (response.status !== 201) {
      await response.body?.cancel();
      return fail(502);
    }
    const result = await response.json();
    if (typeof result?.jwt !== "string" || !result.jwt.trim()) return fail(502);
    return Response.json({ sessionToken: result.jwt }, { headers });
  } catch {
    return fail(502);
  }
}
```

Use the framework's normal safe handling for local authentication or storage errors. Keep the
secret out of client-prefixed environment variables, source control, browser bundles and logs.
Never send an API access JWT from `/viewer/tokens` to the browser. No need to sign your own JWT.
See [backend authentication](https://www.nutrient.io/guides/dws-viewer/developer-guides/backend-authentication.md)
and [session generation](https://www.nutrient.io/guides/dws-viewer/developer-guides/generate-a-session-token.md).

## Managed documents

1. **Resolve or upload once.** Reuse the DWS ID mapped to the authorized record. Only for
   approved new storage, send the raw PDF bytes to `POST https://api.nutrient.io/viewer/documents`
   with the server Bearer key and `Content-Type: application/pdf`. The helper uses binary
   `application/octet-stream`. For multipart uploads use `file` and let the HTTP client set the
   boundary. Use an appropriate bounded upload deadline. Don't blindly repeat a lost response.
2. **Persist the mapping.** Check HTTP 200 and a usable `data.document_id`. Store the mapping
   from tenant, owner and app record to DWS ID in the existing database before minting. Handle
   failed persistence as an unresolved upload, not a reason to create a second copy.
3. **Authorize each open.** For example, mount the route above under the app's document path.
   Resolve its app record ID under the signed-in user before returning managed access. Missing
   mapping or cross-tenant access must fail closed, not fall back to an unbound session.
   Use `allowed_documents[].permissions`, not `document_permissions`. Grant only `read` for
   preview. Add write or download only when the feature and the user's access both require it.
4. **Open with the session alone.** No document bytes in the browser configuration. Keep
   [retention and deletion](viewer-decision-matrix.md#managed-document-cleanup) separate from close.

See [upload formats](https://www.nutrient.io/guides/dws-viewer/developer-guides/upload-documents.md)
and [backend integration](https://www.nutrient.io/guides/dws-viewer/developer-guides/use-with-your-backend.md).
Next: [embed in the existing page](embed-guide.md) or [verify the route](troubleshooting.md#verify-the-requested-workflow).
