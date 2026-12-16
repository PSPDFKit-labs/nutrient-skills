# Embed a DWS-authorized viewer in the existing page

Use the [document source](viewer-decision-matrix.md) to choose one load shape. Both use
Nutrient Web SDK. Neither needs `licenseKey`, `documentId`, `authPayload.jwt` or a client-side
secret. Get a session at runtime from the [app route](integration.md) or use an approved
origin-restricted publishable key for an app-provided document.

| Document | Web SDK options beyond the container and assets |
|---|---|
| App-provided | `session: sessionToken, document: documentBytes` (or an authorized URL) |
| Browser-only, app-provided | `session: publishableKey, document: documentBytes` |
| DWS-managed | `session: sessionToken` **only**; the token binds the document |

## Load the SDK once

Reuse a compatible `@nutrient-sdk/viewer` import in client-only code **or** load a pinned CDN
entry script before the app script. Don't load two SDKs or import the browser runtime during
server rendering. In React, Vue or Next.js, hold the viewer in the component that owns the
container, not in global application state. Give the visible container a nonzero width and an
explicit height in the app stylesheet, e.g. `#viewer { width: 100%; height: 75vh; }`.

```html
<script src="https://cdn.cloud.nutrient.io/pspdfkit-web@1.27.0/nutrient-viewer.js"></script>
<div id="viewer"></div>
```

This is a pinned [quickstart](https://www.nutrient.io/guides/dws-viewer/getting-started.md)
example, not a requirement to change versions. With `useCDN: true` the SDK fetches matching
runtime assets. For [self-hosted assets](https://www.nutrient.io/guides/web/self-host-assets.md),
serve the archive matching the entry script and set `baseUrl` to the directory containing
`nutrient-viewer-lib/` instead. `baseUrl` takes precedence. DWS still authorizes each load.

## Content Security Policy

Merge required sources into the page's **existing** CSP. Adding a second policy doesn't relax
the first. These are additions for the app-provided PDF example with CDN assets, not a complete
site policy. Validate the actual deployment against the [Web SDK CSP guide](https://www.nutrient.io/guides/web/troubleshooting/content-security-policy.md).

| Directive | Check |
|---|---|
| `script-src` | Allow the entry script and runtime origin `https://cdn.cloud.nutrient.io` and `'wasm-unsafe-eval'` for WebAssembly. Don't add JavaScript `'unsafe-eval'`. |
| `style-src` | Allow `https://cdn.cloud.nutrient.io` for stylesheets **and** support SDK-injected styles. Prefer the app's per-response style nonce passed as `nonce` to `load()`; inline style permission alone doesn't allow CDN CSS. |
| `connect-src` | Keep `'self'` for the app route, `https://cdn.cloud.nutrient.io` for assets and `https://api.pspdfkit.com` for app-provided authorization. `api.nutrient.io` is the backend's destination, not a substitute. Include only needed document or managed service origins. |
| `worker-src` | Allow `'self'` and `blob:` for default workers. For Office documents in Firefox also allow the SDK asset origin. |
| `font-src` and `img-src` | Allow the CDN in `font-src`. Keep `'self' data: blob:` in `img-src`; missing `blob:` can leave pages blank. |

Don't disable CSP or use wildcards. When the application uses a [nonce](https://www.nutrient.io/api/web/interfaces/Configuration.html#nonce),
pass the matching value into the example below. If the site already permits `'unsafe-inline'`
in `style-src`, that covers injected styles, not CDN stylesheets. Don't relax a nonce-based
policy. For a new policy, prefer a fresh nonce per response and test the final page in the
browser, including styles and visible PDF content.

## App-provided PDF: open, navigate and close

Use one controller per mount. Bind `open(file)` to an explicit action, not an effect, render,
hot reload or timer. This example uses a same-origin cookie-authenticated route with the
server-side origin check in [integration.md](integration.md). Include the app's existing CSRF
token when required. For a private file already in storage, reuse the authorized retrieval
instead of adding a file picker or public URL.

```js
export async function requestSession(signal) {
  const response = await fetch("/api/viewer-session", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: "{}", cache: "no-store", redirect: "error", signal
  });
  if (!response.ok) throw new Error(`Session unavailable (HTTP ${response.status})`);
  const data = await response.json().catch(() => null);
  if (typeof data?.sessionToken !== "string" || !data.sessionToken.trim()) {
    throw new Error("Invalid session response");
  }
  return data.sessionToken;
}

export function createPreview(container, { getSession = requestSession, nonce } = {}) {
  const sdk = window.NutrientViewer;
  let pending = null;
  let instance = null;

  async function open(file) {
    if (pending || instance) return false;
    if (!sdk || !container?.clientWidth || !container.clientHeight) {
      throw new Error("Viewer script or visible container unavailable");
    }
    pending = new AbortController();
    const { signal } = pending;
    try {
      if (!file || file.size < 5 || file.size > 5 * 1024 * 1024 ||
          (await file.slice(0, 5).text()) !== "%PDF-") {
        throw new Error("Choose a nonempty PDF up to 5 MiB");
      }
      const documentBytes = await file.arrayBuffer();
      if (signal.aborted) return false;
      const session = await getSession(signal);
      if (signal.aborted) return false;
      const loaded = await sdk.load({
        container, useCDN: true, session, document: documentBytes, signal, nonce,
        disableForms: true, initialViewState: new sdk.ViewState({ readOnly: true })
      });
      if (signal.aborted) {
        sdk.unload(loaded);
        return false;
      }
      instance = loaded;
      return true;
    } catch (error) {
      if (signal.aborted) return false;
      throw error;
    } finally {
      pending = null;
    }
  }

  function move(delta) {
    if (!instance) return;
    instance.setViewState(state => {
      const next = state.currentPageIndex + delta;
      return next >= 0 && next < instance.totalPageCount
        ? state.set("currentPageIndex", next) : state;
    });
  }

  function close() {
    pending?.abort();
    if (instance) sdk.unload(instance);
    instance = null;
  }
  return { open, move, close };
}
```

- Create `const preview = createPreview(document.querySelector("#viewer"))` after the SDK
  and container are ready. For the npm entry use the imported SDK instead of the window global.
  For browser-only loading, provide `getSession: () => publishableKey` instead of fetching a JWT.
  Never put a minted JWT into a bundle, URL, persistent browser storage or telemetry.
- Await `preview.open(file)` and enable Next/Previous only on `true`. Call `preview.move(1)`
  or `preview.move(-1)` on the same instance. Page indexes start at zero; display pages from 1.
  Handle errors with a safe message and no automatic reload. The size cap, PDF header check and
  view-only UI are example policies. `readOnly` hides editing controls, not programmatic access.
- Call `preview.close()` on close and unmount. For a switch, close, let any pending open settle,
  then open the new file explicitly. `instance.load()` isn't supported on this path. Use a fresh
  [ArrayBuffer](https://www.nutrient.io/guides/web/open-a-document/from-arraybuffer.md) because
  the SDK can detach it. Release owned URLs and references. No DWS document needs deletion.
- App-provided sessions are checked at load, not refreshed with `setSession()`. An open file
  can remain usable after expiry. Each new load needs connectivity and a valid credential.

## Managed documents

Keep the same duplicate-open, cancellation and unload guards. Replace the file validation and
buffer steps with the authorized app-record lookup. Have `getSession(signal)` call the protected
route for that record. Replace the load call with this one, **without** `document`:

```js
const loaded = await sdk.load({ container, useCDN: true, session, signal, nonce });
```

Use a document-bound `read` grant for preview. Keep the connection open. Permitted edits can
save immediately with [managed autosave](https://www.nutrient.io/guides/web/open-a-document/from-dws-viewer-api.md#saving-behavior).
For long sessions, reauthorize the same record on the backend, then call `instance.setSession(newJwt)`
before expiry or within 30 seconds from `onAuthFailed`, as described in the
[client authentication guide](https://www.nutrient.io/guides/web/viewer/client-authentication.md).
Each refresh counts as a session; don't refresh on a timer for a short preview. Stop if access
was withdrawn or the instance was closed. Unload isn't deletion.

Next: [check actual rendering and navigation](troubleshooting.md#verify-the-requested-workflow).
