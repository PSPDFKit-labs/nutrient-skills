# Integrate the Nutrient Accessibility API

For a single file, use the [bundled commands](../SKILL.md#run-a-one-shot-task). For an
integration, trace one document from the existing authenticated route or worker to the place
where someone reviews it. Identify the version, who may process it, where its bytes come from
and how the result is delivered. Keep the existing stack, authentication, queue, storage and
error conventions. A backend task needs no upload page, viewer, new store or CLI subprocess.

## Choose the operation before writing code

| Requested outcome | Send | Keep |
| --- | --- | --- |
| Check this version | Validate the original once, even if untagged | Unchanged PDF and matching report |
| Tag only | Auto-tag a suitable PDF once | New copy marked **not validated** |
| Remediate an untagged, text-bearing PDF | Tag once, then validate **the returned bytes** | Original, tagged version and report for the tagged version |
| Repair existing tags | Validate first; prefer source edits or Studio Repair | Original tags and authored descriptions unless replacement is explicitly approved |

For remediation, inspect text coverage on scans and mixed pages and reassess after any approved
OCR or conversion. See [file selection](../SKILL.md#run-a-one-shot-task). Don't automatically
validate both versions, re-tag a failing PDF or use a mutable “latest” pointer as the checked
version. Viewing a PDF isn't evidence of remediation.

## Fit the application boundary

- **Server only:** resolve an Accessibility-enabled live key from the existing secret store.
  Don't use a browser variable, Processor JWT or client-supplied key. No SDK, MCP login or
  plugin installation is required. Allow HTTPS to `api.nutrient.io` on port 443 by hostname.
- **Access:** authenticate the caller, authorize the requested operations and document version,
  and protect all copies, reports and downloads with the same access policy. Apply existing
  CSRF protections on cookie-authenticated routes; preserve service authentication for workers.
- **Data:** confirm the account's [retention, permitted data use](https://www.nutrient.io/guides/dws-accessibility/privacy.md)
  and processing region before transfer. Don't assume zero retention. Prefer bytes from
  authorized storage to arbitrary URLs. Enforce an intake limit **before buffering**, check PDF
  integrity using existing file controls and reject unsupported or empty input. A name, MIME type
  or signature alone doesn't establish safety.
- **Cost:** agree on documents, operations and maximum spend before live use. Budget tagged pages
  and each validation separately at [current rates](https://www.nutrient.io/guides/dws-accessibility/pricing.md).
  Limit concurrency. Claim work once per requested action and version; deduplicate submissions
  and disable automatic client, proxy and queue retries for these POSTs. A client timeout isn't
  proof that the service didn't process the file.

## Example: review an existing document version

This server-side JavaScript module uses Node.js 24+ built-ins for small, unprotected PDFs.
Adapt the same [request and report contract](accessibility-api-reference.md) to the host stack.
The 10 MiB PDF limit, 2 MiB JSON limit and 120-second deadline are **example app policies**,
not service limits. Enforce the intake limit upstream too. For larger workflows, use bounded
streaming and storage appropriate to the app.

The worker receives a trusted job and the application's existing storage adapter:

- `store.authorizeAndRead(job, limit)` checks access, budget, input and permission for the
  requested action, including tag replacement. It returns `{ version, pdf }` with an immutable
  version ID matching `job.version` and a `Blob`, or denies access. Never take the decision from a browser flag.
- `store.saveTagged(sourceVersion, pdf)` persists the exact bytes as a **new, unvalidated**
  version under the same permissions and returns its immutable ID. It must not rewrite the PDF.
- `store.saveReport(version, raw, summary)` atomically associates the original JSON bytes and
  summary with that version. Use request-scoped storage methods bound to the authorized job.

```js
import { Buffer } from 'node:buffer';

const PDF_LIMIT = 10 * 1024 * 1024;
const JSON_LIMIT = 2 * 1024 * 1024;

async function checkPdf(pdf) {
  if (!(pdf instanceof Blob) || pdf.size > PDF_LIMIT || await pdf.slice(0, 5).text() !== '%PDF-') {
    throw new Error('Rejected PDF');
  }
}

async function post(operation, pdf, key) {
  const tagging = operation === 'autotag';
  const expected = tagging ? 'application/pdf' : 'application/json';
  const limit = tagging ? PDF_LIMIT : JSON_LIMIT;
  const form = new FormData();
  form.set('file', new Blob([pdf], { type: 'application/pdf' }), 'document.pdf');
  const response = await fetch(`https://api.nutrient.io/accessibility/${operation}`, {
    method: 'POST', headers: { Authorization: `Bearer ${key}` }, body: form,
    redirect: 'error', signal: AbortSignal.timeout(120_000),
  });
  const type = (response.headers.get('content-type') ?? '').split(';')[0].trim().toLowerCase();
  if (response.status !== 200 || type !== expected || !response.body) {
    await response.body?.cancel().catch(() => {});
    throw new Error(`${operation}: unexpected response (HTTP ${response.status})`);
  }
  const chunks = [];
  let size = 0;
  for await (const chunk of response.body) {
    size += chunk.byteLength;
    if (size > limit) throw new Error(`${operation}: response too large`);
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

function summarize(raw) {
  const body = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw));
  const { isValid, conformance, validationReport } = body ?? {};
  const { profile, result, failureCount, failedChecks } = validationReport ?? {};
  const invalid = () => { throw new Error('Inconsistent PDF/UA-1 report'); };
  if (typeof isValid !== 'boolean' || conformance !== (isValid ? 'pdfua-1' : 'none') ||
      profile?.conformance !== 'pdfua' || profile.part !== 1 ||
      result?.isCompliant !== isValid || typeof result.statement !== 'string' ||
      !Number.isSafeInteger(failureCount) || failureCount < 0 || !Array.isArray(failedChecks) ||
      isValid !== (failedChecks.length === 0)) invalid();

  let total = 0;
  for (const check of failedChecks) {
    if (typeof check?.id !== 'string' || !check.id.trim() || !Array.isArray(check.occurrences) ||
        check.occurrenceCount !== check.occurrences.length || check.occurrenceCount < 1) invalid();
    for (const item of check.occurrences) {
      if (typeof item?.context !== 'string' || typeof item.objectReference !== 'string' ||
          typeof item.statement !== 'string') invalid();
    }
    total += check.occurrenceCount;
  }
  if (total !== failureCount) invalid();
  return { state: isValid ? 'machine-pass' : 'machine-fail', failureCount,
    checkCount: failedChecks.length, examples: failedChecks.slice(0, 3).map(c => c.id.slice(0, 100)) };
}

export async function review(job, store, serverKey) {
  const { action } = job;
  if (!['validate', 'tag', 'tag-and-validate'].includes(action)) throw new Error('Unknown action');
  const input = await store.authorizeAndRead(job, PDF_LIMIT);
  if (!input?.version || input.version !== job.version) throw new Error('Document unavailable');
  const key = serverKey?.trim();
  if (!key || !/^[!-~]+$/.test(key)) throw new Error('Check server credentials');
  let { version, pdf } = input;
  await checkPdf(pdf);

  if (action !== 'validate') {
    const bytes = await post('autotag', pdf, key);
    pdf = new Blob([bytes], { type: 'application/pdf' });
    await checkPdf(pdf);
    version = await store.saveTagged(input.version, pdf);
    if (!version || version === input.version) throw new Error('Expected a new version');
    if (action === 'tag') return { version, state: 'not-validated' };
  }

  // On validation failure the tagged version already exists, without a verdict.
  const raw = await post('validate_pdfua', pdf, key);
  const summary = summarize(raw);
  await store.saveReport(version, raw, summary);
  return { version, ...summary };
}
```

Call `review({ action: 'validate', version }, store, serverKey)` for a check or
`review({ action: 'tag-and-validate', version }, store, serverKey)` for approved remediation.
Here `version` selects the source within the authenticated job. Use `action: 'tag'` for an
explicit tag-only request. The client sets the multipart boundary; omitting auto-tag `data`
selects the default PDF/UA-1 target.

## Recovery and presentation

A returned `machine-fail` is a completed validation. Show the total failures and distinct check
count, not just the first three examples. Render IDs and statements as text. Limit access to the
full report. A `machine-pass` still needs [human review](pdf-ua-wcag-compliance-notes.md).

Handle exceptions at the worker boundary. Record the stage in the existing job state and map
errors to safe messages, never raw bodies, stack traces or credentials. **No trustworthy
verdict** is different from a failed machine check. Don't let an exception requeue the whole job.

- If validation times out, the new version is still unvalidated. Reconcile processing and costs,
  then, with approval, run **validate only** on the saved version. If persistent copies aren't
  permitted, use an authorized in-memory handoff instead and disclose when recovery is impossible.
- If saving the report fails, retain the response in permitted job state inside `saveReport` if
  possible. Recover the local write or delivery rather than resubmitting the PDF. If no result
  survives, say so. See [troubleshooting](troubleshooting.md) for ambiguous outcomes.
- After edits or a new export, keep old results historical. Never display them as a verdict on
  the replacement, even if it has the same filename.

## Verify and hand off

Use a synthetic one-page PDF with a heading, paragraph and two list items. Confirm its starting
tag state and intended content and reading order independently. Do not promise that tagging
will make it pass. Report each level separately:

| Evidence | What to verify |
| --- | --- |
| Local, no service use | Run project tests and build. Mock distinct original and tagged bytes. Assert zero calls on refused access, invalid input or missing key; one for check-only or tag-only; two for tag-and-validate. Confirm the second body, stored version and report match. Test a valid failing report, contradictory flags/counts, wrong media, oversized response, timeout and failed save without replay. |
| Direct API, only with approval | Submit the approved operations once from the server. Check that the returned PDF opens, content is preserved and the actual report describes the intended version. This does not test the app. |
| Live application, separate approval | Exercise the actual authenticated route or worker. Check call counts, access restrictions, delivered bytes and report association. For a UI, test download, summary and error states; otherwise inspect the job result. |
| Human review | Check semantics, navigation and reading order with assistive technology on the delivered version. A successful build or HTTP response does not test these. |

Hand off code locations, configuration **names** and run commands, operations supported, version
and result, checks actually run, untested paths and remaining review. No live key, data approval
or usage authorization? Complete the local work and label live verification as not run.
