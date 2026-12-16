---
name: dws-viewer-api
description: >-
  Use the Nutrient DWS Viewer API to mint a viewer session JWT, upload or delete a managed
  document, or integrate and troubleshoot cloud PDF viewing in a browser. Covers app-provided
  files, publishable keys, DWS-managed streaming, annotations, forms, signing and collaboration
  with NutrientViewer.load({ session }). For standalone viewing without a DWS session use
  nutrient-web-sdk; for self-hosted persistence use nutrient-document-engine.
when_to_use: >-
  DWS Viewer API, cloud viewer, POST /viewer/sessions, POST /viewer/documents, embedding a
  DWS-authorized preview in an existing app, or diagnosing authorization, CSP and rendering
  failures with a DWS session. A framework or @nutrient-sdk/viewer import alone isn't a DWS signal.
license: MIT
metadata:
  author: nutrient-sdk
  version: "1.0"
  homepage: "https://www.nutrient.io/api/viewer-api/"
  repository: "https://github.com/PSPDFKit-labs/nutrient-skills"
  compatibility: "Bundled CLI requires Python 3.10+, uv and internet. Application integrations use Web SDK and the application's own stack."
  short-description: "Mint sessions, manage documents and integrate or troubleshoot DWS cloud viewing"
---

# Nutrient DWS Viewer API

Start with the requested result. A session token is enough for “mint a token,” not for
“make preview work in our app.”

- **Run one operation:** Choose one command below. Return its result and stop. No app edits,
  automatic upload, browser load or extra smoke test.
- **Build:** Follow the [integration guide](references/integration.md) in the existing stack.
  For a route-only request, stop after testing the route. For a preview, also [embed Web SDK](references/embed-guide.md)
  and [verify visible pages](references/troubleshooting.md#verify-the-requested-workflow).
- **Explain:** Walk through the relevant path without editing files, changing settings or making calls.
- **Diagnose:** Start with the [failing stage](references/troubleshooting.md). Don't upload again
  or remint just because the viewer is blank.

## Who supplies the document?

| Situation | Session and browser load |
|---|---|
| The authorized app or browser already has the file. No DWS storage requested. | **App-provided:** backend posts `{}` to `/viewer/sessions`; browser passes `session` **and** `document`. No upload or deletion. The app controls file access. |
| Browser-only app with an approved origin-restricted publishable key | **App-provided:** use that key as `session` with `document`. No secret in the browser. The key doesn't authenticate users. |
| An existing DWS ID, or approved managed storage, streaming or persistent shared edits | **Managed:** authorize the record, reuse its ID or upload once, mint a document-bound session. Browser passes `session` **without** `document`. |

Keep DWS-backed browser wiring here, including React, Vue and Next.js. Route standalone license
keys or offline startup to `nutrient-web-sdk`, and self-hosted persistence to
`nutrient-document-engine`. If unclear, check the [decision matrix](references/viewer-decision-matrix.md)
before changing storage. A preview request alone isn't permission to upload a private file.

## One-shot commands

Confirm the intended [Viewer application](https://dashboard.nutrient.io/viewer-api/), document
access and permission for the operation. Without approval or credentials, prepare the command
or local checks only. Configure the secret privately; never ask for it in chat or print it.

- The helper uses `NUTRIENT_DWS_VIEWER_API_KEY`. To explicitly permit fallback to a Viewer-enabled
  `NUTRIENT_API_KEY`, put `--allow-global-key` **before** the subcommand. Never switch accounts silently.
- Set `SKILL_DIR` to the absolute directory containing this file. Run from the caller's workspace.
  `PDF` is the approved local file, `DOCUMENT_ID` the exact authorized DWS ID, and `JWT_OUT` a
  **new** file path in an existing private directory outside the repository. Set only what the
  selected command needs. The helper can overwrite an existing regular file.
- Minting requires an explicit output choice. Use `--jwt-out` (mode `0600`) and report **only the
  path**, not the bearer token. Never use `--print-jwt` in a transcript, pipeline or CI log.

Choose one alternative, **not** a sequence:

```bash
# Existing managed document: read-only by default. No upload.
uv run "$SKILL_DIR/scripts/viewer-session.py" session --document-id "$DOCUMENT_ID" --jwt-out "$JWT_OUT"

# The browser supplies the file. No ID or file is sent.
uv run "$SKILL_DIR/scripts/viewer-session.py" session --app-provided --jwt-out "$JWT_OUT"

# Upload only: return document_id and identify who owns retention.
uv run "$SKILL_DIR/scripts/viewer-session.py" upload --file "$PDF"

# Both explicitly requested: return the new ID and protected token path.
uv run "$SKILL_DIR/scripts/viewer-session.py" upload-and-session --file "$PDF" --jwt-out "$JWT_OUT"

# Delete only the specific managed document authorized for removal, including its annotations.
uv run "$SKILL_DIR/scripts/viewer-session.py" delete --document-id "$DOCUMENT_ID"
```

**Managed permissions:** `read` only unless explicitly asked for `--allow-write` or
`--allow-download`. An explicit `--permissions` list overrides those flags. Use short lifetimes;
`--expires-in` takes seconds, defaults to 3600 and is capped by the helper at 86400.

**App-provided warnings:** The helper warns about scope and expiry because it sends `{}`.
This is the [documented app-provided request](https://www.nutrient.io/guides/dws-viewer/developer-guides/open-client-provided-documents.md).
It sets neither managed permissions nor a custom expiry. Don't pass permission or expiry flags
here; they have no effect. The service defaults to one hour, not unlimited lifetime.

**Usage and cleanup:** Minting alone doesn't count as a viewer load. Each authorized load counts
(even if rendering fails), as does a managed `setSession()` refresh. Navigation doesn't. Uploads
consume separate quotas; check [current pricing](https://www.nutrient.io/guides/dws-viewer/pricing.md).
On failure after a combined upload, the helper attempts to remove that new document. Report the
actual outcome and any remaining ID. Don't delete successful uploads on close. A `deleted=` line
reports the API response; verify absence by checking `id` across all valid pages of
`GET /viewer/documents` when authorized. A GET-by-ID 404 or successful mint is not proof.
See [managed cleanup](references/viewer-decision-matrix.md#managed-document-cleanup) for details.
