# Troubleshoot Data Extraction without repeating paid work

Locate the first failing step: local validation → request → upstream response → field or
content review → application destination. Reuse the saved response or a sanitized mock.
Record the operation, mode, status, safe `requestId` and relevant `errorDetails.code` or
`errorDetails.failingPaths` if available. Don't paste raw errors, keys, signed URLs,
account balances or document contents into reports. Not every error body is JSON.

## The result looks wrong

| Symptom | Check first |
|---|---|
| Final total equals subtotal | Compare the cited label and region to the source. Check whether `total_amount` specifies final total after tax and discounts. Don't silently calculate a replacement. |
| Missing item or citation | Match array indexes before sorting. Check for `null`, omission, disabled citations, approximate matches and legacy metadata. See [field review](extract-output-and-citations.md). |
| Summary reports citations but the requested value lacks evidence | The CLI checks overall metadata presence, not each leaf. Flag the affected field; don't cite another field's page. |
| Blank Markdown or missing tables | Inspect the actual output type and the source text layer. `text` doesn't OCR scans. Look for spatial `table` elements before changing mode. See [Parse checks](parse-output-filtering.md). |
| Request succeeded but nothing appeared in the app | Check envelope parsing, schema mapping, validation, queue delivery or persistence. Compare the uncorrected output with the destination. Don't resubmit to repair a downstream save. |

## The request didn't succeed

| Signal | Next step |
|---|---|
| CLI exits before the request | Check input, schema and destination paths. Extract requires exactly one of `--input` or `--url`; Parse takes a local file only. Neither accepts `--mode auto`. For Extract exit 2, read stderr: fix missing or invalid arguments first. Only use `--yes` for an explicit high or unknown cost message, after operator approval. |
| Cannot publish output | Recover the completed file at the reported path in the private output directory. Move it to a new name without replacing an existing file. Don't resubmit. |
| Missing key, 401 or 403 | Check server configuration without displaying it. An empty `NUTRIENT_EXTRACT_API_KEY` blocks CLI fallback. Check bearer authentication for 401 and product entitlement or key scope for 403. |
| 400 | Check file content, password protection, schema and request shape. `--schema` takes a bare object schema, not the [multipart instructions wrapper](integration.md). Fix invalid fields before retrying. |
| 402 | Check usage or storage quota. Don't change billing, top up or retry until resolved. |
| 413 or 422 | Check [file and request limits](https://www.nutrient.io/guides/dws-data-extraction/file-types.md), including multipart overhead. For URL input check accessibility, size and download timeout. For presets check the published ID/version. |
| 408, timeout or lost connection | Outcome unknown. A client timeout doesn't cancel processing. Check available run or request details before another submission. |
| 429 or transient 5xx | Honor `Retry-After` where present. Use bounded backoff only for eligible retries within the authorized budget. Don't replay an uncertain billable request blindly. |

## Longer workflows, only when needed

- [Asynchronous runs](https://www.nutrient.io/guides/dws-data-extraction/runs/async.md): confirm feature access and approval for stored inputs and results. `202` means queued. For the same async submission and bytes, reuse the same `Idempotency-Key` on retries; synchronous endpoints ignore it. Poll `GET /extraction/runs/{runId}` with backoff starting no faster than every two seconds. Stop on `done`, `error` or `canceled`; on `done` retrieve `GET /extraction/runs/{runId}/assets/result`.
- [Batches](https://www.nutrient.io/guides/dws-data-extraction/batches/api.md): inspect each document's outcome. Don't replay successful items to recover a failure.
- For a stored preset, send `processor` and optional `version` **instead of** an inline schema. Check the [API reference](https://www.nutrient.io/api/reference/public/) for the chosen operation. These are direct API workflows, not extra bundled CLI flags.

For unresolved failures use the [error guide](https://www.nutrient.io/guides/dws-data-extraction/errors.md)
and [Support](https://www.nutrient.io/guides/dws-data-extraction/support.md) with safe request identifiers.
