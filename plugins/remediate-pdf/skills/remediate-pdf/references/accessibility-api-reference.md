# Nutrient Accessibility API reference

Use the [public API reference](https://www.nutrient.io/api/reference/accessibility/public/) for the
wire contract and [Integration](integration.md) for a worked server example. The bundled
commands implement a subset of the API, not a required application dependency.

## Authentication and keys

Use HTTPS to `api.nutrient.io` and `Authorization: Bearer <live API key>` on the server.
[Select a key](https://www.nutrient.io/guides/dws-accessibility/getting-started.md) privately
and verify Accessibility access. Treat keys as opaque: a prefix doesn't establish permission.
A unified DWS key may cover several enabled products, but scopes and legacy accounts can
restrict access. Processor `/tokens` JWTs are not Accessibility credentials.

The scripts trim surrounding whitespace and use the first nonblank value of
`NUTRIENT_ACCESSIBILITY_API_KEY`, then `NUTRIENT_API_KEY`. These names are local conventions,
not HTTP fields. Don't expose keys or PDF passwords to clients, command lines or logs.

## Requests

Both operations are synchronous. There is no documented polling, retrieval by job ID or
idempotency guarantee. Prefer existing authorized PDF bytes. For multipart requests, let
the HTTP client generate the boundary. Do not send both a URL and a file.

### Auto-tag: `POST https://api.nutrient.io/accessibility/autotag`

| Content type | Body |
| --- | --- |
| `multipart/form-data` | `file` (`application/pdf`); optional `data` (`application/json`) such as `{"conformance":"pdfua-1"}` |
| `application/pdf` | Raw PDF bytes |
| `application/json` | Remote source, for example `{"file":{"url":"https://example.com/input.pdf"}}` |

`pdfua-1` is the default and only supported target. Expect **HTTP 200, `application/pdf`,
binary PDF bytes**. Check media type and a plausible `%PDF-` header, then confirm the copy
opens and preserves the content. The header alone isn't proof of PDF integrity. Don't parse
the response as JSON or assume a tagged copy passed validation.

`autotag.py` uploads multipart `file` and requires an unencrypted input, even if an owner-restricted
PDF opens without a password. For a 2xx response the helper checks the PDF itself:

- A strict parse and bounded page content checks must pass before it writes the requested file
  (default `<input-stem>-tagged.pdf`). This doesn't verify visual fidelity or PDF/UA compliance.
- If the PDF needs parser recovery, opens with encryption, has uncertain stream data or exceeds
  verification limits, the helper saves a separate private **unverified** copy and exits 1.
  Inspect it locally. Don't repeat the POST or mistake an older output for the new copy.
- Non-PDF bodies, pageless documents and broken page content references are rejected without
  publishing a file. Check usage before considering another request.

The local checks cover plain and Flate-compressed page content, optionally wrapped in ASCII85
or ASCIIHex. Other encodings and non-default predictors require separate inspection. The local
limits are 75 MB per decoded stream, 150 MiB across page contents and 1 MiB per ASCII wrapper.

The helper checks for extractable text somewhere in the input, not on every relevant page.
Auto-tagging doesn't OCR scans, and validation may not detect missing text. For remediation,
prepare those pages first. For check-only, leave the input unchanged.

### Validate: `POST https://api.nutrient.io/accessibility/validate_pdfua`

Send `multipart/form-data` with **one** `file` (`application/pdf`) or `url` (`text/plain`).
After tagging, send the **returned bytes** as `file`, not the original URL. Expect **HTTP 200,
`application/json`** on a completed check, whether or not the document passed.

Validation accepts `pspdfkit-pdf-password` as plain text or `base64:<encoded-password>`.
`validate.py --with-password` reads `NUTRIENT_PDF_PASSWORD` and sends the latter form using
UTF-8. Both forms are secrets. The auto-tag endpoint doesn't document this header; don't
assume protected files can be tagged the same way.

**URL distinction:** both scripts download `--url` themselves and upload multipart `file`.
They require public HTTPS/443, recheck the connected address, refuse redirects and limit the
download to 150 MiB and 300 seconds. Direct API URL fields instead disclose the URL to the
service for retrieval. Use only approved sources, not arbitrary caller URLs. A mutable URL
or filename alone does not identify a checked version.

## Interpret a complete report

`isValid` and `conformance` are **top-level**. The other fields below live under
`validationReport`. For a publication decision, require the following consistency checks in
addition to a successful request. They are defensive application policy, not a claim that the
scripts enforce the whole schema.

1. Bind the report to the exact immutable version or digest submitted. Require a boolean
   `isValid`, `profile.conformance: "pdfua"`, `profile.part: 1`, a boolean `result.isCompliant`,
   a string `result.statement`, a nonnegative integer `failureCount` and an array `failedChecks`.
2. Each failed check needs a descriptive string `id`, positive integer `occurrenceCount` and
   matching `occurrences` array. Each occurrence has string `context`, `objectReference` and
   `statement`. Sum the counts across complete checks and reconcile with `failureCount`.
   Never do this on a truncated UI summary. Keep the unmodified report under access controls.
3. Classify by agreement, not by truthiness, HTTP status or the wording of a statement:

| Outcome | `isValid` and `result.isCompliant` | `conformance` | `failureCount` | `failedChecks` |
| --- | --- | --- | --- | --- |
| Passed PDF/UA-1 machine validation | both `true` | `"pdfua-1"` | 0 | empty |
| Failed PDF/UA-1 machine validation | both `false` | `"none"` | positive | nonempty |
| No trustworthy verdict | Any missing, contradictory, malformed or wrong-version evidence | — | — | — |

`validate.py` checks a boolean `isValid` against the emptiness of a list of check objects.
It doesn't reconcile every field above. Inspect the saved report (default local path:
`<input-stem>-validation.json`) even on exit 0. Exit 3 means the helper saved a failing report;
it's not a network failure. Exit 1 indicates an error. If the evidence disagrees, withhold the
verdict and [diagnose the discrepancy](troubleshooting.md). A pass still requires [human review](pdf-ua-wcag-compliance-notes.md).

**Passing example:**

```json
{"conformance":"pdfua-1","isValid":true,
 "validationReport":{"failedChecks":[],"failureCount":0,
  "profile":{"conformance":"pdfua","part":1},
  "result":{"isCompliant":true,"statement":"PDF file is compliant with validation profile requirements."}}}
```

**Failing example** (illustrative, one check):

```json
{"conformance":"none","isValid":false,
 "validationReport":{"failureCount":1,
  "profile":{"conformance":"pdfua","part":1},
  "result":{"isCompliant":false,"statement":"PDF file is not compliant with validation profile requirements."},
  "failedChecks":[{"id":"MissingDocumentTitle","occurrenceCount":1,
   "occurrences":[{"context":"Document","objectReference":"None","statement":"Document title is missing."}]}]}}
```

In the [recorded failing report](../tests/fixtures/validation-failing.json), two unembedded fonts
contribute to **8 failures across 7 checks**. Use `context` for document-level placeholders
such as `"None"` or `"0 obj"`. An object reference isn't a page number. The CLI shows up to
three occurrence locations per check. In an app, bound the displayed summary and render any
upstream strings as plain text, never HTML.

## Limits, billing and diagnostics

- Both helpers cap input at 150 MiB. The [getting-started guide](https://www.nutrient.io/guides/dws-accessibility/getting-started.md)
  lists 150 MiB; the [product page](https://www.nutrient.io/api/accessibility-api/) says 150 MB.
  Confirm borderline cases. An oversized upload (413) differs from an oversized tagged output
  (422). See [status-specific recovery](troubleshooting.md#http-errors).
- Estimate **tagged pages × page rate + validations × validation rate** from [current pricing](https://www.nutrient.io/guides/dws-accessibility/pricing.md).
  On USD plans monthly usage precedes the prepaid wallet. Include comparisons and repeat checks.
  Optional validation headers include `x-nutrient-request-cost-usd` and `x-nutrient-balance-usd`
  (or `x-pspdfkit-request-cost` and `x-pspdfkit-remaining-credits` on credit billing).
  Don't require these headers or treat a balance as authorization.
- `autotag.py` may read `output.page_count` and `required_license_features.pdf_to_pdfua_api.units`
  from `x-pspdfkit-build-stats`, falling back to a local estimate where possible. These aren't
  guaranteed cost or balance headers. The `pdf_to_pdfua` engine is also used by Processor's
  `/build` PDF/UA output. Don't pay to tag a prepared PDF again just to validate it.
- Processor OCR and conversion need their own authorization. On free plans, watermarked output
  may cause the watermark to be tagged as page content. Inspect the prepared file first.
