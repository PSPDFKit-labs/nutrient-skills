# Integrate Processor into an application

For an artifact right now use [one-shot commands](../SKILL.md#run-a-one-shot-task). For an
integration, trace one document through the **existing** application: entry point, caller,
permissions, versioned bytes, transformation, destination and test harness. Preserve its stack,
identity, database, storage, middleware and unrelated flows. Build the requested feature, not a
parallel demo. No new UI for backend-only work, managed storage, deployment or MCP setup by
default. If there's no trusted backend, agree on the smallest addition first.

## Choose the boundary

- Specify input order, accepted types, operations, output and when it is needed. Use the
  [operation contract](request-basics.md). A small synchronous merge is a teaching example,
  not an instruction to perform it. A single supported Build often replaces a chain of uploads.
- Keep Processor calls in a server module. Use existing supported SDK methods or raw HTTP.
  The CLI's isolated environment isn't an application dependency. In the [modern Python client](https://pypi.org/project/nutrient-dws/),
  use the `processor` namespace, pass file contents or streams rather than path strings, and
  handle streamed file results. `AsyncNutrientClient` enables asynchronous Python I/O; it
  doesn't by itself request a background job. Check method-specific timeout and retry defaults.
- Authenticate, authorize **each** source and the resulting packet, and preserve the app's CSRF
  protections on browser submissions. If checking `Origin`, compare scheme, host and port to a
  configured trusted origin, not request-derived values. Keep service authentication for jobs.
- Require an explicit action. Enforce file count, allowed options, per-file and aggregate limits
  before buffering, including multipart overhead at ingress. Never accept arbitrary instructions,
  raw storage URLs or endpoints from the caller. Use existing PDF integrity and file safety
  checks. A MIME type and `%PDF-` prefix are screening checks, not a PDF parser.
- Confirm [data and usage approval](request-basics.md#authentication-and-data). Deduplicate
  submissions, bound concurrency and disable automatic replay of ambiguous synchronous POSTs.
  Don't expose credentials, upstream error bodies, provider filenames or stack traces to clients.

## Example: two authorized PDFs to one attachment

This server-only TypeScript example uses Node.js 24+ built-ins. Adapt to the host language and
its normal error handling. The input is two stored version IDs in **the requested order**. For
uploads, bound the raw body first (e.g. 3 MiB including overhead) and reject extra fields.
The 1 MiB per file, 4 MiB result and 30-second timeout are example application policies only.

Bind `Host` to the authenticated caller. `readAllowed` must check ownership and bound reads at
source. `inspect` must open the PDF with the host's approved parser, reject unusable or encrypted
inputs in this example and return the actual page count. `claim` atomically checks permission,
budget and duplicate work for the caller's trusted action ID. `deliver` returns a new authorized
attachment or stores a new version, never replacing an input. Record the stage in the host job
so a delivery failure doesn't requeue processing.

```typescript
type Host = {
  readAllowed(version: string, limit: number): Promise<File>;
  inspect(pdf: Blob): Promise<number>;
  claim(actionId: string, versions: readonly string[]): Promise<void>;
  deliver(actionId: string, file: File): Promise<void>;
};

const MiB = 1024 * 1024;

async function bounded(response: Response, limit: number) {
  const reader = response.body?.getReader();
  if (!reader) throw new Error('Empty Processor response');
  const chunks: Uint8Array[] = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > limit) {
      await reader.cancel().catch(() => undefined);
      throw new Error('Processor response too large');
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return bytes;
}

async function responseError(response: Response) {
  let suffix = '';
  try {
    const body = JSON.parse(new TextDecoder().decode(await bounded(response, 8192)));
    const id = body?.error?.requestId ?? body?.requestId;
    if (typeof id === 'string' && /^[A-Za-z0-9_-]{1,128}$/.test(id)) suffix = ` id=${id}`;
  } catch { /* Missing, oversized or non-JSON error body: keep status only. */ }
  return new Error(`Unexpected Processor response: HTTP ${response.status}${suffix}`);
}

async function pageCount(host: Host, file: File, limit: number) {
  if (file.size > limit || file.type !== 'application/pdf' ||
      await file.slice(0, 5).text() !== '%PDF-') throw new Error('Rejected PDF');
  const count = await host.inspect(file);
  if (!Number.isSafeInteger(count) || count < 1) throw new Error('Invalid page count');
  return count;
}

export async function mergeForDownload(
  host: Host, actionId: string, versions: readonly string[], serverKey: string,
) {
  const key = serverKey?.trim();
  if (!key || !/^[!-~]+$/.test(key)) throw new Error('Check Processor configuration');
  if (!actionId || versions.length !== 2 || !versions[0] || !versions[1]) {
    throw new Error('Expected two document versions');
  }
  const ids = [versions[0], versions[1]] as const;
  const [first, second] = await Promise.all([
    host.readAllowed(ids[0], MiB), host.readAllowed(ids[1], MiB),
  ]);
  const expected = (await pageCount(host, first, MiB)) + (await pageCount(host, second, MiB));
  const form = new FormData();
  form.set('first_pdf', first, 'first.pdf');
  form.set('second_pdf', second, 'second.pdf');
  form.set('instructions', JSON.stringify({ parts: [{ file: 'first_pdf' }, { file: 'second_pdf' }] }));
  await host.claim(actionId, ids);
  const response = await fetch('https://api.nutrient.io/build', {
    method: 'POST', headers: { Authorization: `Bearer ${key}` }, body: form,
    redirect: 'error', signal: AbortSignal.timeout(30_000),
  });
  const media = response.headers.get('content-type')?.split(';', 1)[0]?.trim().toLowerCase();
  if (response.status !== 200 || media !== 'application/pdf') throw await responseError(response);
  const bytes = await bounded(response, 4 * MiB);
  const result = new File([bytes], 'merged.pdf', { type: 'application/pdf' });
  if (await pageCount(host, result, 4 * MiB) !== expected) throw new Error('Unexpected page count');
  await host.deliver(actionId, result);
}
```

Call `mergeForDownload(host, actionId, [coverVersion, appendixVersion], serverKey)` from the
existing handler after its entry checks. The host supplies the secret at runtime. `parts`
determines order, not file arrival time. Let `fetch` set the multipart boundary. The default
synchronous PDF needs no action, output override or polling. Page count doesn't verify order.

Catch exceptions at the application boundary. Map them to safe user messages; log only approved
stage/status/identifier fields. A lost response after claiming work has an uncertain outcome.
Preserve any validated result for delivery recovery if permitted. For private downloads use a
controlled attachment name and the application's cache policy, e.g. `Cache-Control: no-store`.
Don't expose raw upstream headers. For a photo plus PDFs, adapt the input checks and expected
count and use the [mixed packet instructions](workflow-recipes.md#example-mixed-review-packet).

## Asynchronous Build

Use [async jobs](https://www.nutrient.io/api/reference/public/#tag/Async-jobs) only for eligible
`POST /build` work that exceeds the reliable request window. Test requests and some input shapes
are ineligible. A `202` must not enter the synchronous PDF branch above.

1. Persist an app job scoped to the authorized caller before submission. Send `Prefer: respond-async`
   and one stable, nonempty `Idempotency-Key` (at most 255 bytes). For ambiguous admission retry
   only identical work with the same key, payload and relevant headers within its retention window.
   Don't apply this guarantee to synchronous Build.
2. Expect `202`. Privately record the fields under `data`: `job_id`, `status`, `status_url`,
   `result_url`, `job_access_token` and `expires_at`. Validate paths against the job ID and fixed HTTPS
   origin `https://api.nutrient.io` before attaching credentials. Reject redirects. Don't expose
   the job token to the browser or logs.
3. Poll `GET /async/jobs/{jobId}` with **both** the Bearer credential and `X-Async-Job-Token`.
   Read `data.status`, honor `Retry-After`, bound the wait and persist progress. `not_started`, `in_progress` and
   `cancel_requested` aren't success. Stop on `failed`, `cancelled` or `expired`. Treat unknown
   states as errors. Don't assume a cancellation endpoint or a fixed lifetime.
4. Only after `completed`, fetch `GET /async/jobs/{jobId}/result` with both headers before
   expiry. Check the selected response type, bounds and content, then deliver under the same
   access controls. Recover a failed read from the existing job, not a new Build. See
   [troubleshooting](troubleshooting.md#http-and-job-recovery) for conflicts and expired results.

## Verify and hand off

Write down an independent expectation first. For example, two synthetic one-page files labeled
**SAMPLE COVER** and **SAMPLE APPENDIX** must yield a readable two-page file in that order.
Don't compare PDF bytes for equality or require a browser in a worker-only flow.

| Evidence | What to exercise |
| --- | --- |
| Local, no DWS calls | Type-check, build and run regression tests. Mock missing key, unauthorized second file, CSRF, invalid input, limits and duplicate actions: zero upstream calls. Check ordered fields, timeout without replay, malformed success, safe errors, job transitions and delivery failure. |
| Direct API, separate approval | Submit the approved synthetic example once using the documented transport. Inspect the returned artifact independently. This doesn't prove the application works. |
| Actual application, separate approval | Drive the real entry point once. Confirm authorized operations, provider call count, permissions and the downloaded or stored result. Check page order and visible content or task-specific data, not just status. |

Report code locations, configuration **names**, commands and checks actually run, delivered
result versus expectation and remaining gaps. Without credentials, data permission or usage
approval, finish local work and label live checks not run. Don't infer production readiness from
one successful sample.
