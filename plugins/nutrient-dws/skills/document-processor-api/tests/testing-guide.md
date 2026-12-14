# Processor helper verification

Run from the installed `document-processor-api` directory with Python 3.10+ and uv:

```bash
uv run tests/test_processor.py -v
```

This suite generates small PDFs in temporary directories, supplies synthetic credentials,
blocks socket connections and intercepts HTTPX requests from the actual Python SDK. It tests
all 16 helpers and a relocated template. No account or real document is required. With packages
cached, `uv run --offline tests/test_processor.py -v` also disables package downloads. The
`--offline` flag alone **does not** prevent an ordinary CLI command from submitting a job.

When changing the SDK range, run this suite with the minimum supported Python and a current
Python. Check request paths, multipart names, part order, action scope, output options and
failures before release. Keep inline dependencies in the scripts, template, tests and CI in sync.
`uv run scripts/merge.py --help` exercises argument parsing only.

## Optional live verification

Only with explicit authorization for the data, processing and spend, pick **one** relevant
[one-shot command](../SKILL.md#run-a-one-shot-task) and synthetic inputs with a known result.
Use a new private destination. Check the returned file in an independent reader, including
page count, order, selected content, visible changes or extracted values. Record what you
actually verified. Mocked responses don't establish service acceptance, rendering, signature
trust, effective redaction or conformance. If dispatch is uncertain, [reconcile the request](../references/troubleshooting.md)
before authorizing another attempt. Never automatically resubmit an entire split batch.
