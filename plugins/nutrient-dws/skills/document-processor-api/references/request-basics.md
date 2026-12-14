# Processor request basics

Choose the operation by the artifact the caller needs. Use the [public reference](https://www.nutrient.io/api/reference/public/)
for the selected operation, not a similarly named SDK option.

| Goal | Contract |
| --- | --- |
| Assemble, transform or convert with ordered inputs | `POST https://api.nutrient.io/build` with Build instructions. Returns the result directly unless async is requested. |
| One dedicated task | Check [Tools and APIs](https://www.nutrient.io/guides/dws-processor/tools-and-api.md). For example `/processor/generate_pdf` takes an `html` field, `/sign` takes `file` and `data`. Don't post Build instructions to them. |
| Estimate without executing Build | `POST /analyze_build`, authenticated JSON instructions; no local file upload or generated artifact. See costs below. |
| Structured parsing, schema-shaped extraction, classification or boundary detection | Data Extraction `/extraction/*`, not Build `json-content`. |
| Self-hosted or browser assembly | Document Engine `/api/build` and Web SDK `NutrientViewer.build()` have separate contracts. Hosted Processor doesn't create a managed document. |

## Authentication and data

Send `Authorization: Bearer <key>` over HTTPS to `api.nutrient.io` from a trusted process.
Have the account owner configure a Processor-enabled key privately via the [dashboard](https://dashboard.nutrient.io/api_keys/).
Check scopes rather than prefixes. The bundled scripts require `NUTRIENT_API_KEY`; application
code should reuse its server secret store. Don't search credential files or expose keys in chat,
client bundles, logs, screenshots or shell arguments. Restricted [Processor JWTs](https://www.nutrient.io/guides/dws-processor/developer-guides/authentication.md)
from `POST /tokens` are optional; honor allowed operations and any matching `Origin` requirement.
They're not Viewer sessions or a substitute for application authorization.

Confirm permission to process and deliver **each** source and the combined output. Check
[retention and permitted uses](https://www.nutrient.io/guides/dws-processor/privacy.md) and
[processing location](https://www.nutrient.io/guides/dws-processor/security.md) before upload.
Retention-enabled plans may use inputs and outputs for training and evaluation. Don't upload
sensitive personal data on those plans. A processing region doesn't prove the location of all
logs or backups. Use synthetic samples for development.

## Build transport

- **Any uploaded input:** use multipart form data. One `instructions` field contains serialized
  JSON. Append the actual file bytes under each referenced field name. A `file` string is the
  **field name**, not a local path or the original filename. Let the client generate the outer
  boundary. The reference specifies JSON for the instructions part; the [server example](integration.md)
  uses a serialized form field. Use the operation's required media type for each file.
- **All remote inputs:** send the instructions themselves as `application/json`, without an
  `instructions` wrapper. The service retrieves the URLs. Prefer authorized bytes over private
  links. Only allow approved HTTPS destinations and redirect behavior. Never forward arbitrary
  client URLs or log signed links. Optional `file.sha256` is the trusted lowercase hex digest
  of the expected download; it checks integrity, not permission.

For example, upload fields `first_pdf` and `second_pdf` with these instructions:

```json
{"parts":[{"file":"first_pdf"},{"file":"second_pdf"}]}
```

The corresponding all-remote shape, with illustrative addresses only:

```json
{"parts":[{"file":{"url":"https://example.com/first.pdf"}},{"file":{"url":"https://example.com/second.pdf"}}]}
```

[Build](https://www.nutrient.io/guides/dws-processor/developer-guides/combine-workflows.md)
assembles `parts` in array order. Each part can select pages or apply supported local actions.
Top-level `actions` run **after assembly**, in order. A merge doesn't need a merge action.
Use `output` to select the result. For passwords and signing see [security](security-signing-and-forms.md).

## Match the response to the request

Require the documented status and media type (ignoring parameters), bound reads even without
`Content-Length` and check actual content before naming, storing or forwarding it. These are
application safeguards. The CLI accepts only HTTP 200, checks the response media type and
limits each result to 32 MiB for text/JSON or 512 MiB for binary files. These are local limits,
not service limits. It checks PDF structure and encryption state, image signatures or archive
entries, and text or page JSON shape. It doesn't prove fidelity or compliance.

| Request | Expected response and independent check |
| --- | --- |
| Synchronous Build, default PDF or `pdf` / `pdfa` | `200 application/pdf`, plausible `%PDF-` header, opens successfully, expected pages and content. Validate archival claims independently. |
| `image` | Single image or multi-page `application/zip`. Check format, page count, order and dimensions. Bound decompression. |
| `json-content` | `200 application/json`. Parse `pages` and verify the requested fields and representative values. |
| `docx`, `xlsx`, `pptx` | Corresponding Office media type and readable package, not just a ZIP signature. Check layout or cells. |
| `html` or `markdown` | Text output. Check the operation's actual media type and encoding; inspect the actual text and layout. |
| [Asynchronous Build](integration.md#asynchronous-build) | `202` job metadata first, not the artifact. Download and validate the selected output only after completion. |

A response error can be JSON, HTML or empty. Don't write it to the final path. For uncertain
outcomes, [diagnose before retrying](troubleshooting.md).

## Costs and limits

- Check [current pricing](https://www.nutrient.io/guides/dws-processor/pricing.md) and [tool rates](https://www.nutrient.io/guides/dws-processor/pricing/pricing-per-tool.md).
  Count combined operations, page-priced work such as OCR, separate outputs and extra checks.
  A single command can issue multiple requests. Monthly USD usage precedes the wallet; legacy
  accounts can use credits. Free-plan evaluation watermarks are distinct from custom stamps.
- [Analyze Build](https://www.nutrient.io/guides/dws-processor/tools-and-api/analyze-build-api.md)
  is free but still sends instructions to a service. Obtain authorization first. Include accurate
  `content_type` per file part. A `null` page-dependent estimate is unknown, not zero. Analysis
  doesn't guarantee that the actual files will process or authorize spending.
- Successful Build may report `x-nutrient-request-cost-usd` and `x-nutrient-balance-usd`, or
  `x-pspdfkit-request-cost` and `x-pspdfkit-remaining-credits` for credits. A snapshot isn't
  permission. For authorized account checks use the dashboard or the current `/account/info`
  and `/account/{product}/usage` contracts. Never change wallet settings or plans.
- [Test keys](https://www.nutrient.io/guides/dws-processor/test-mode.md) require enablement,
  watermark PDFs and have separate limits (5 MB each way, 10 requests/minute). Don't use them
  to validate AI results or async Build. The pricing FAQ lists 100 requests/minute per live key;
  that's not a throughput guarantee. Pace workloads and respect `Retry-After`.
- Set application limits for file count, input, total body, output, concurrency and time. The
  Build reference distinguishes oversized input (413) from output (422). Don't infer universal
  live byte limits from test keys, sample code or another API. Confirm large workloads with
  [Support](https://www.nutrient.io/guides/dws-processor/support.md).
