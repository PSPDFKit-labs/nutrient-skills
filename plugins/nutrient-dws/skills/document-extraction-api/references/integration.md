# Integrate Data Extraction into an existing application

Start with the intended destination. For example, an invoice worker can take an authorized
PDF from existing storage and put a draft with supporting evidence into the existing review
queue. It doesn't need a new upload screen, database or standalone app.

## 1. Trace the existing workflow

1. Locate the file intake, access checks, server runtime, configuration, outbound HTTP client,
   data model and tests. Identify who can read the original and who can receive the result.
2. Define what the consumer needs. Use **extract** for named values and **parse** for the
   whole document. Agree on types, required fields and what the app does with uncertain
   results. Reuse an existing schema or [derive one from the request](extract-output-and-citations.md).
3. Implement the smallest change in the host stack. For an existing form, populate an
   editable draft and preserve manual entry and save behavior. For a worker, test its output
   queue or record. For a walkthrough, explain where each piece belongs without making changes.

## 2. Establish the data and credential boundary

- Use a server-side [key with Data Extraction access](https://www.nutrient.io/guides/dws-data-extraction/getting-started.md).
  Keep the application's existing secret mechanism; `NUTRIENT_API_KEY` is an example name,
  not an HTTP field. Never send the key to browser code, logs, chat or source control. Use a
  dummy key in tests. No CLI, Python dependency or MCP connection is required for direct HTTP.
- Authorize access before reading or submitting a file. Validate nonempty content, supported
  type and size against the app's policy and [operation limits](https://www.nutrient.io/guides/dws-data-extraction/file-types.md).
  Don't trust filename or MIME alone. Preserve the app's CSRF controls for browser-triggered
  requests. Bound concurrency, duplicate submissions and timeouts. These are app controls.
- Confirm document approval, page budget and [pricing](https://www.nutrient.io/guides/dws-data-extraction/pricing.md)
  before live use. Check [privacy and processing location](https://www.nutrient.io/guides/dws-data-extraction/privacy.md):
  free plans retain inputs and outputs for improvement by default. Omitting `storeRun` isn't
  a retention opt-out. Extract in any mode, `agentic` parse and `auto` routed to `agentic`
  may involve US inference. Don't change billing or retention settings as part of setup.

## 3. Send one request from the backend

Use `Authorization: Bearer <secret>` at the fixed origin `https://api.nutrient.io`. Use the
app's HTTP client with a bounded timeout. Don't forward credentials on redirects or let a
browser select the upstream. Choose one request format:

| Task | Local file: multipart `file` + JSON-serialized `instructions` | Public URL: JSON body |
|---|---|---|
| `POST /extraction/extract` | Put `schema`, `parseConfig`, `options` and optional document-wide `instructions` string **inside** the one instructions object. | Put `url` beside those same properties at the top level, not under an outer `instructions` key. |
| `POST /extraction/parse` | Use `mode` and `output` in the instructions object. No schema or `parseConfig`. | Put `url`, `mode` and `output` at the top level. |

Let the multipart library set the boundary. Prefer authorized bytes to arbitrary URLs. Never
make a private document public to use URL input or fetch untrusted URLs through your backend.

### Worked example: invoice PDF to review queue

This server-side JavaScript example uses standard `fetch`, `FormData` and a validated PDF
`Blob`. Adapt the same HTTP contract to the host language. The caller supplies the authorized
record ID, backend configuration and an existing function that enqueues a **draft for human
review**. Don't take credentials, instructions or a tenant ID from the browser.

```js
const schema = {
  type: "object",
  properties: {
    invoice_number: { type: "string", description: "Invoice identifier exactly as printed" },
    vendor_name: { type: "string", description: "Company issuing the invoice, not the buyer" },
    currency: { type: "string", description: "Three-letter ISO 4217 currency code" },
    total_amount: { type: "number", description: "Final total after tax and discounts, not subtotal" }
  },
  required: ["invoice_number", "total_amount"]
};

export async function queueInvoice({ recordId, pdf, apiKey, timeoutMs, enqueueDraft }) {
  if (!apiKey?.trim()) throw new Error("Data Extraction key not configured");
  const instructions = {
    schema, parseConfig: { mode: "understand" }, options: { includeCitations: true }
  };
  const form = new FormData();
  form.append("file", pdf, "invoice.pdf");
  form.append("instructions", JSON.stringify(instructions));
  const response = await fetch("https://api.nutrient.io/extraction/extract", {
    method: "POST", headers: { Authorization: `Bearer ${apiKey}` }, body: form,
    redirect: "error", signal: AbortSignal.timeout(timeoutMs)
  });
  if (response.status !== 200) throw new Error(`Extraction failed: HTTP ${response.status}`);
  const result = await response.json().catch(() => null);
  const output = result?.output;
  const data = output?.data;
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new Error("Unexpected extraction response");
  }
  const fields = {}, evidence = {}, issues = [];
  for (const [name, spec] of Object.entries(schema.properties)) {
    const value = data[name];
    const valid = spec.type === "number" ? Number.isFinite(value)
      : typeof value === "string" && value.trim() !== "";
    if (!valid) {
      if (value != null || schema.required.includes(name)) issues.push(`${name}: missing or invalid`);
      continue;
    }
    fields[name] = value;
    const leaf = output.metadata?.[name];
    if (leaf) evidence[name] = leaf;
    if (leaf?.citation?.status !== "cited" || !leaf.citation.regions?.length) {
      issues.push(`${name}: check source`);
    }
  }
  return enqueueDraft({ recordId, fields, evidence, issues, pages: output.pages ?? [] });
}
```

This example conservatively flags legacy evidence for human review. Adapt the checks to the
[returned citation shape and business rules](extract-output-and-citations.md), including
currency and reconciliation with the source. Never auto-approve a payment. Treat document
text and extracted values as untrusted data; render text safely and don't log the payload.
If saving the draft fails, recover the existing approved result where possible rather than
submitting the PDF again.

**Alternative URL request** for just one field, using a placeholder URL:

```json
{
  "url": "https://example.com/invoice.pdf",
  "schema": {
    "type": "object",
    "properties": { "invoice_number": { "type": "string" } }
  },
  "parseConfig": { "mode": "understand" },
  "options": { "includeCitations": true }
}
```

### If the consumer needs the whole document instead

For [Parse](https://www.nutrient.io/guides/dws-data-extraction/parsing.md), a spatial request's
instructions can be as small as:

```json
{ "mode": "structure", "output": { "format": "spatial" } }
```

Validate `output.elements` or request `markdown` and check `output.markdown` before passing
it to the consumer. See [output checks](parse-output-filtering.md). The direct APIs default
to `understand` when mode is omitted. For mixed documents consider explicit `auto` in
[Extract's `parseConfig.mode`](https://www.nutrient.io/guides/dws-data-extraction/extract/parse-configuration.md)
or [Parse's `mode`](https://www.nutrient.io/guides/dws-data-extraction/parsing/processing-modes.md)
if variable per-page rates and processing location are acceptable. This is not a CLI flag value.

## 4. Verify and hand off

Record expected values **before** testing. For this integration use a one-page synthetic PDF:
“Example Supply Co. — Invoice INV-1001 — Subtotal USD 100.00 — Tax USD 23.45 — Total USD 123.45.”
Expect `INV-1001`, `Example Supply Co.`, `USD` and numeric `123.45`, not `100.00`. Check the
cited region against the printed total on page 1. This is not the public CLI sample.

1. **Local:** Run the project's relevant tests, type checks and build. Mock HTTP; verify
   method, destination, dummy authorization, file and decoded instructions. Rejected access,
   invalid files and missing configuration must cause zero upstream calls. Test malformed
   responses, missing fields, wrong types, uncertain citations, timeouts and status errors.
   Verify the intended draft or downstream artifact and existing behavior, not just `fetch`.
2. **API only (optional):** With explicit permission, isolate the contract using the synthetic
   file only if needed. Don't spend another submission by default. This bypasses the app.
3. **Live application:** With approved credentials, data and usage, run the real intake once.
   Compare the uncorrected fields and evidence at the destination with the recorded expectations.
   For a form, check correction, save and reopen. A mock, build or HTTP 200 isn't this check.

Report changed locations, configuration **names** and run commands. For each check state
**passed**, **failed** or **not run**, with observations or the blocker. Include discrepancies,
review needs, usage if known and remaining work. See [troubleshooting](troubleshooting.md)
for errors and longer-running jobs.
