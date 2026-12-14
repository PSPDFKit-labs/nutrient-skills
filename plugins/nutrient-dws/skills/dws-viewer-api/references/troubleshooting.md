# Diagnose and verify DWS Viewer

Find the first failing step: app access → session issuance → SDK and assets → browser
authorization → visible pages → navigation and close. A successful session response says
nothing about rendering. Inspect existing evidence first; a second upload or load can count
again. Record only the stage, safe status, request ID if available and relevant CSP directive.
Don't save tokens, document contents, private URLs or credential-bearing network exports.

## Symptoms and checks

| Symptom | Check before trying again |
|---|---|
| App route rejected before reaching DWS | Confirm the signed-in user, tenant, record access, trusted origin/CSRF policy and server runtime configuration. Check key presence without printing it. No access should mean no upstream request. |
| `401` from `/viewer/sessions` | Use a Viewer-enabled secret Bearer key on the server. Check scope and intended application. A publishable key or `/viewer/tokens` access JWT is not a substitute for this browser-session flow. |
| `400` from `/viewer/sessions` | Check JSON, Unix seconds for `exp`, the 24-hour ceiling and `allowed_documents[].permissions`. For app-provided files use `{}`. If that still fails, have the account owner confirm [Viewer setup](https://dashboard.nutrient.io/viewer-api/) and region. Don't upload a private file as a workaround. |
| `201` but local route or SDK rejects the result | Read the nonempty top-level `jwt`. Pass the raw string to `session`, not the upstream object, a `Bearer ` prefix, `de_instance` or a backend access token. Check expiry without logging the JWT. |
| SDK asks for a license key | Check the [document path](viewer-decision-matrix.md). App-provided needs both `session` and `document`; managed needs `session` alone. Don't add a trial license to mask a DWS configuration error. |
| Publishable key origin error | Match the real site against **Allowed origins**. A subdomain wildcard doesn't cover the parent domain. Don't remove restrictions for a local test. |
| Authorization fetch failed | Check connectivity and `connect-src` for `https://api.pspdfkit.com` on app-provided loads. Permitting `https://api.nutrient.io` in the browser doesn't cover that host. |
| SDK missing, styles absent or load hangs | Check client-only script/import order, duplicate SDKs, asset version, `baseUrl` vs `useCDN`, CDN stylesheet access, WebAssembly and worker directives. Compare with the [CSP checklist](embed-guide.md#content-security-policy). |
| Page counter advances but viewer is blank | Inspect actual page pixels, container visibility and height at load, `img-src blob:`, blocked assets and buffer reuse. Don't mistake controls for document content. |
| Managed `403`/`404`, lost changes or interrupted reading | Check tenant-to-document mapping, permissions and `/viewer/...` path. Confirm storage mode, connectivity, expiry and [managed renewal](embed-guide.md#managed-documents). A mint can succeed for a missing ID. Don't grant broader permissions just to debug. |
| Unexpected usage or quota exhaustion | Trace duplicate mounts, clicks, tabs, reloads, switches and managed refreshes. Compare [usage](https://www.nutrient.io/guides/dws-viewer/pricing.md) with authorized loads, not JWT count. Don't raise limits, change plans or retry automatically. |
| Timeout, `429`, `5xx` or lost upload response | An abort doesn't undo an upload or authorized load. Reconcile document state first. Only retry eligible operations with bounded backoff and known approval. Don't assume idempotency or poll synchronous upload/session calls as jobs. |
| Delete appears to succeed | Distinguish the response from [verified absence](viewer-decision-matrix.md#managed-document-cleanup). Don't trust an incomplete listing, GET-by-ID 404 or a new JWT. |

Upload errors may be text or different JSON shapes. Branch on HTTP status before parsing.
For unusual managed files check [supported types](https://www.nutrient.io/guides/dws-viewer/file-types.md),
account limits and [large-document diagnostics](https://www.nutrient.io/guides/dws-viewer/troubleshooting/large-document-triage.md)
before contacting [support](https://www.nutrient.io/guides/dws-viewer/support.md).

## Verify the requested workflow

Match the check to the deliverable. A CLI-only request doesn't need a browser. For an
integration, keep the following results separate. Don't add a live call merely to fill the list.

### Local checks without credentials

- Run the app's relevant tests, type checks and build. Mock both the session response and
  SDK load. Use dummy secrets only. Verify no server secret in client assets, responses or logs.
- For a server route, test missing or foreign origin under the example policy, denied users,
  cross-owner access, invalid input and missing configuration. Require **zero** upstream calls.
  For valid access assert one fixed POST, the expected `{}` or authorized document binding,
  `201 → jwt` and a `no-store` app response containing only `sessionToken`. Exercise redirects,
  timeouts, non-201, non-JSON and empty JWT. Don't forward raw errors.
- For app-provided files test source access separately from permission to mint. Reject invalid
  files before minting. For publishable keys expect **no** mint route. Test duplicate clicks,
  close while loading, stale completion, page bounds and unload on switch or unmount.
  Check that existing downloads and unrelated document workflows still work.

### Optional API-only check

Only with authorization, isolate a session request if needed. Record status and whether a
nonempty JWT was obtained, never its value. Token shape alone doesn't validate claims, access
or Web SDK acceptance. Skip this check if the app flow already covers it.

### Approved live browser check

Use a synthetic two-page PDF with distinct visible text on each page. Record expected text
and order independently before opening. The helper's one-page smoke fixture can't test navigation.

1. In the actual app at its configured origin, use a normal authorized account. Open once.
   Expect one session request for the JWT path, none for a publishable key. Check that the SDK
   visibly renders page 1 and reports two pages. A built-in browser PDF preview isn't evidence.
2. Go to page 2 and back. Verify the distinct text on each page without another session request
   or load. Close and confirm the viewer is removed. Don't automatically retry a failed load.
3. For app-provided files verify no managed upload occurred and no PDF bytes went through the
   session route. For managed files, verify the expected record is opened. Check write denial
   for a read-only session only on an approved disposable record; hidden UI isn't enforcement.
   Record any separately authorized cleanup and verification.

### Handoff

Report the path chosen and why, changed route/component locations, SDK version and asset mode,
configuration **names** and exact run commands. For local, API-only and live browser checks
state **passed**, **failed** or **not run** with evidence or the blocker. Include expected vs
observed page content, usage if known, remaining setup and any test document still requiring
cleanup. Don't label a working build or a `201` as end-to-end success.
