# Diagnose a Processor workflow

Find the last verified stage: **local command → admission → processing → response → local write
or delivery → artifact review**. A missing file doesn't prove there was no charge. Start from
existing, sanitized evidence, not a new submission.

## Before or after dispatch?

| Symptom | Next check |
| --- | --- |
| `NutrientClient` has no `merge`, `convert`, `ocr` or similar method; no `nutrient_dws.builder` | The helpers use the 3.x SDK surface. [Use the isolated interpreter](../SKILL.md#run-a-one-shot-task) if permitted, not an unpinned project install. Help alone doesn't exercise the client. A current application should use its supported SDK or HTTPS. |
| Copied template can't import `lib` | The original lookup was relative to the installed template. Fix only the [temporary copy](workflow-recipes.md#temporary-python-workflow-for-one-off-work). |
| Wrong paths, extra input, missing output | Resolve from the caller's directory. Check absolute paths, commas in merge inputs, output permissions and collisions. Preflight each split filename. The helpers don't prevent overwrites. |
| `'buffer'` after HTML or Markdown conversion | SDK 3.1.0 returns `content`; `convert.py` uses a binary writer. The request may have completed. Recover any retained response first. Choose a text-aware path for future work. |
| Some split results missing | A range can dispatch independently of other ranges. Reconcile requests and retained outputs even if no writes occurred. Don't repeat the whole batch. |
| App fails but direct request works | Compare the actual authorized input versions, multipart field names, proxy limits, timeouts, storage writes and download permissions. Keep auth and CSRF controls intact. |

For local reproduction, use the installed `scripts/` directory, not the historical
`nutrient-document-processing/` paths in the testing guide. Mock transport before exercising
any real command arguments. The guide's happy paths otherwise submit live requests.

## HTTP and job recovery

Use status first, then a bounded error body if available. [Error details](https://www.nutrient.io/guides/dws-processor/developer-guides/errors.md)
may be flat, nested under `error` or absent. Keep a safe operation name, time, status and a
validated `requestId`. Inspect sanitized `failingPaths` locally for the offending field. Never
relay raw provider text, full instructions, credentials, job tokens, document contents or private
URLs. The CLI can print unfiltered exceptions. Share files with [Support](https://www.nutrient.io/guides/dws-processor/support.md)
only with explicit permission.

| Signal | Safe response |
| --- | --- |
| 400 / 415 | Check the selected operation, content type, multipart boundary, JSON shape and field names. Check inclusive bounds, encrypted PDFs and unsupported protected Office inputs. |
| 401 / 403 | Check server configuration, Processor entitlement, optional JWT operations/origin and async eligibility. Never print the key. Test requests cannot create async Build jobs. |
| 402 | Ask the account owner to check allowance and payment restrictions. Don't change billing or retry. |
| 413 | Check the app, proxy, per-file, total body and async admission limits. Splitting changes the output and cost; obtain approval. |
| 422 | Check output size, an invalid action payload or `unsupported_async_build_input`. Distinguish an explicit admission rejection from an uncertain timeout. |
| 408, network loss or unexpected 5xx | Outcome may be unknown. Stop automatic synchronous retries in clients, proxies and queues. Reconcile evidence before proposing a new request. |
| 429 or 503 | Pace work, honor `Retry-After` and bound backoff. Distinguish explicit rejection from uncertain processing. Retry safe reads or confirmed non-admission under policy, not arbitrary POSTs. |
| Async admission 409 | `idempotency_admission_in_progress`: wait as instructed, then retry identical admission with the same key. `idempotency_key_conflict`: stop; work differs. Don't mint a fresh key to bypass it. |
| Async read 404 / 409 / 410 | 404 can mean missing job, denied access or missing/invalid/expired token. Verify both headers and the job path. For `async_result_not_ready` resume polling, not submission. An expired result (410) needs recovery from your own copy or separately approved regeneration. |

For [async jobs](integration.md#asynchronous-build), retain admission state privately and
recover from the latest known job ID. A temporary result-storage failure calls for retrying the
read, not creating another job. For a local write or delivery failure, retry only that step
from a retained, validated result. If no copy survives, say so and seek approval before rerunning.

## When the output is wrong

- **HTML, JSON or ZIP named `.pdf`:** compare the actual status, media type and bytes with
  [the requested output](request-basics.md#match-the-response-to-the-request). A `202` job,
  a proxy error and an image archive aren't PDFs. Reject suspect output even on CLI exit 0.
- **Missing or duplicated pages:** compare ordered `parts`, zero-based inclusive ranges and
  repeated handles. Check whether a transformation ran on one part or the whole assembly.
- **Empty text or poor OCR:** inspect orientation and known text on each relevant page. Verify
  output flags and language. Don't run OCR on every page merely because one field is absent.
- **Faint stamp or visible private data:** inspect rendered pages as well as extracted text.
  Distinguish evaluation marks from the requested stamp and staged annotations from applied
  redactions. Withhold an unsafe document; don't publish and fix later.
- **Invalid signature or conformance:** compare the exact version checked with what was
  delivered. Identify transformations after signing or validation before repeating anything.

Reproduce the failure with mocks first. Report what was processed, what was retained, any
uncertain usage and the smallest outstanding [verification](integration.md#verify-and-hand-off).
