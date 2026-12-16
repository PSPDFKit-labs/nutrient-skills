# Which Viewer setup fits this document?

Decide from the application's current authorization and storage, not its framework. The same
`@nutrient-sdk/viewer` package can display a file in several ways. Hosting the SDK assets
yourself doesn't tell you who authorizes a load or stores the document.

## Product and document source

| Requirement or existing configuration | Route | What to preserve |
|---|---|---|
| DWS preview of a local file, Blob, authorized URL or bytes the browser already receives | **App-provided DWS**: `session` + `document` | Existing file delivery and access controls. No DWS document ID, storage or automatic managed persistence. |
| Static site using DWS for app-provided documents | **App-provided DWS** with an origin-restricted publishable key as `session` | No secret-key minting in the browser. A backend is still needed if the app must gate session issuance per user. |
| DWS document ID, managed streaming or persistent shared annotations | **Managed DWS**: document-bound `session`, no `document` | Resolve the ID from the authorized app record. Upload only if a new managed copy is actually requested and approved. |
| Standalone Web SDK license, trial or offline startup without a DWS session | `nutrient-web-sdk` | Standalone `document` and licensing. Don't add a DWS route to fix a license issue. |
| Self-hosted document service, server persistence or `documentId` + `authPayload.jwt` | `nutrient-document-engine` | Existing server, database and authentication. Don't substitute a DWS session JWT. |

“Add annotations” alone doesn't specify persistence. Check whether edits should stay in the app,
be exported or be shared through managed storage. Ask before changing that decision. Basic preview
doesn't require write, download, forms or signing permissions. For deployment constraints see
[loading setups](https://www.nutrient.io/guides/dws-viewer/developer-guides/choose-the-right-document-opening-and-loading-setup.md)
and [deployment options](https://www.nutrient.io/guides/dws-viewer/developer-guides/deployment-options.md).

## Credentials are not interchangeable

| Credential | Where it belongs | Purpose |
|---|---|---|
| Viewer-enabled secret live API key | Trusted backend or CLI only | Bearer authentication to `https://api.nutrient.io/viewer/*`. Prefer scoped access. |
| Browser session JWT from `POST /viewer/sessions` | Minted on the backend, held briefly in browser memory | Pass the raw `jwt` string as Web SDK `session`. Do not sign one yourself. |
| API access JWT from `POST /viewer/tokens` | Backend services only | Scoped API calls, **not** a browser session. |
| Viewer publishable key | Browser, app-provided documents only | Use as `session`. Restrict **Allowed origins** before use. It lasts until deleted, not one hour. |

The CLI's dedicated variable and explicit global-key fallback are helper policy, not requirements
on application environment names. A [live key](https://www.nutrient.io/guides/dws-viewer/developer-guides/backend-authentication.md)
can cover several enabled products. Confirm Viewer access and the intended tenant separately.

An unrestricted publishable key can be used on other sites at the account's expense. `*.example.com`
doesn't include `example.com` itself. Don't weaken restrictions for development. Allowed origins
are a publishable-key setting, not a session claim, user authentication or file authorization.

## Lifetime, connectivity and usage

- **All DWS loads** need online authorization. Issuing a token and rejected authorizations don't
  count as viewer sessions. Each authorized load counts, even if the PDF later fails to open.
  Another tab, reopen or document switch is another load; moving pages in one instance isn't.
- **App-provided:** Authorization sends the credential, not PDF bytes, to DWS. After load, an
  open document can remain usable offline and after token expiry. Unfinished URL downloads and
  features using other services still need network access. No `setSession()` on this path.
- **Managed:** DWS serves the document and rechecks the token while open. Keep connectivity.
  Each `setSession()` refresh also counts. Use [managed renewal](embed-guide.md#managed-documents)
  only when necessary. Upload, storage and document-count limits are separate from loads.
- **JWT expiry:** One hour by default. Direct API `exp` is absolute Unix seconds; more than
  24 hours ahead returns HTTP 400. The managed CLI takes relative seconds and clamps oversized
  values. App-provided CLI calls always send `{}`. Individual session tokens cannot be revoked;
  don't promise that deleting a document or rotating a backend key invalidates an issued JWT.

Sources: [app-provided loading](https://www.nutrient.io/guides/dws-viewer/developer-guides/open-client-provided-documents.md),
[session generation](https://www.nutrient.io/guides/dws-viewer/developer-guides/generate-a-session-token.md),
[pricing](https://www.nutrient.io/guides/dws-viewer/pricing.md).

## Managed document cleanup

An upload returns `data.document_id`. Keep the ID with its tenant, owner, app record and retention
policy. Closing a viewer only unloads browser state. Distinguish three cases:

1. A failed `upload-and-session` attempts rollback of its own new upload. Record any reported
   orphan. If upload outcome is uncertain, reconcile before retrying; don't delete by title or age.
2. For a disposable test, agree on cleanup before uploading. Delete only the specific approved
   IDs. Do not treat production or user-owned files as test artifacts.
3. For durable records, follow the application's retention and deletion workflow. A delete also
   removes annotations and can remove underlying files and attachments no longer referenced.
   Backups may remain; API deletion is not proof of zero retention.

The [delete operation](https://www.nutrient.io/api/reference/viewer/public/#tag/Documents/operation/delete-document)
is `DELETE /viewer/documents/{id}` with the ID encoded as one path segment. A 200 response may
be plain text. Report API acceptance separately from verification:

- If authorized to list documents, call `GET /viewer/documents` in the same Viewer application
  without filters. Check success, a valid `data` array and each item's **`id`**, not `document_id`.
  Don't log the listing. Follow each `next_cursor` via the `cursor` query parameter until the end.
- If the ID appears, absence wasn't established. If access fails, a page is malformed, a cursor
  repeats or pagination is incomplete, report verification as inconclusive, not success.
- Only a complete valid listing without the ID supports a claim of absence. A direct GET-by-ID
  has returned 404 even for live documents; a session has also been minted for a deleted ID.
  Neither is an existence check. Don't issue another delete as a probe.

See the [list operation](https://www.nutrient.io/api/reference/viewer/public/#tag/Documents/operation/list-documents)
and [Viewer privacy guidance](https://www.nutrient.io/guides/dws-viewer/privacy.md).
