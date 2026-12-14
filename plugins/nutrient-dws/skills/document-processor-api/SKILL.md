---
name: document-processor-api
description: >-
  Use Nutrient DWS Processor API to process files, integrate document workflows in an app or
  worker, explain Build instructions, or troubleshoot requests and outputs. Generate PDFs from
  HTML or URLs, convert Office files and images, merge PDFs, split at known page ranges, rotate
  pages, OCR scans, extract text, tables or key-value pairs, redact PII, watermark, sign, fill
  forms, encrypt, optimize, linearize or produce PDF/A. For PDF/UA remediation and validation
  use remediate-pdf. For schema-defined fields, document parsing, classification or discovering
  document boundaries use document-extraction-api.
license: MIT
metadata:
  author: nutrient-sdk
  version: "2.0"
  homepage: "https://www.nutrient.io/api/"
  repository: "https://github.com/PSPDFKit-labs/nutrient-skills"
  compatibility: "Bundled helpers use Python 3.10+, uv and the 3.x client. Application integrations use server-side HTTPS or a supported SDK. Cloud operations require internet and authorized credentials."
  short-description: "Generate, convert, assemble, OCR, redact, sign, archive, and optimize documents"
---

# Nutrient Document Processing

Start with the requested result, not credential setup. Infer the workflow from the user's
inputs, operations in order, output format and destination. Ask only when a missing decision
changes the result, permissions, data handling or cost.

| Request | What to do |
| --- | --- |
| “Merge these PDFs” or another file task | Use the one-shot path below. Return verified files, not a sample application. |
| “Add this to our app” | Read [Integration](references/integration.md). Implement in the existing backend, preserving authentication, storage and unrelated behavior. Test locally; implementation isn't permission for live calls. |
| “How does this work?” or “What would it cost?” | Explain the [request and billing model](references/request-basics.md) or relevant [recipe](references/workflow-recipes.md). No edits, uploads or account calls. |
| “Why did this fail?” | Start at the [last confirmed stage](references/troubleshooting.md). A timeout or missing file isn't proof that processing didn't happen. |

## Run a one-shot task

**Before sending anything:** confirm the documents, destination, authorized operations and
spend. Include all pages, split requests and separate steps. Check account retention and
processing terms; never upload sensitive personal data on a retention-enabled plan. Use
synthetic files for tests. Without permission, stay local: inspect files, prepare instructions
or test with mocks. Don't change accounts, plans or billing.

**Helper runtime:** these scripts use the old `NutrientClient` convenience methods. Their
unpinned inline dependency can resolve to an incompatible SDK (4+). Even `--help` may work
while `merge` is missing. Where permitted, run the **interpreter** in a separate environment
with `nutrient-dws==3.1.0`, not the script as the `uv run` target. This is a workaround for
the bundled scripts only. Don't downgrade a host project or run `uv add` to fix them. If the
older package isn't allowed or the helper can't represent the task, use the [HTTP contract](references/request-basics.md)
or an existing compatible application client instead, **before** submission.

Set `SKILL_DIR` to the absolute directory containing this file. Keep the caller's working
directory. Supply `NUTRIENT_API_KEY` privately through the process environment for approved
calls; never paste it into chat, command arguments, code, browser variables or logs. For a
preloaded dependency cache, `uv run --offline` prevents package downloads, **not** API calls.

```bash
uv run --no-project --with 'nutrient-dws==3.1.0' python -B "$SKILL_DIR/scripts/merge.py" --help
```

**Pick one command**, not the whole block. Set absolute input paths (`FIRST`, `SECOND`,
`PDF`, `DOCX`, `SCAN`) and `OUT` to a new private directory. Preflight every destination,
including split filenames. The writers can overwrite files and follow symlinks. Never use an
input, alias or existing target. For paths containing commas, avoid the merge helper's CSV
input and use individual multipart fields instead.

```bash
uv run --no-project --with 'nutrient-dws==3.1.0' python -B "$SKILL_DIR/scripts/merge.py" --inputs "$FIRST,$SECOND" --out "$OUT/packet.pdf"
uv run --no-project --with 'nutrient-dws==3.1.0' python -B "$SKILL_DIR/scripts/split.py" --input "$PDF" --ranges '0:2,-2:-1' --out-dir "$OUT" --prefix section
uv run --no-project --with 'nutrient-dws==3.1.0' python -B "$SKILL_DIR/scripts/convert.py" --input "$DOCX" --format pdf --out "$OUT/report.pdf"
uv run --no-project --with 'nutrient-dws==3.1.0' python -B "$SKILL_DIR/scripts/ocr.py" --input "$SCAN" --languages english --out "$OUT/searchable.pdf"
uv run --no-project --with 'nutrient-dws==3.1.0' python -B "$SKILL_DIR/scripts/extract-text.py" --input "$PDF" --out "$OUT/text.json" --plain-out "$OUT/text.txt"
```

- **Build ranges are zero-based and inclusive.** `0:0` = first page, `0:2` = first three,
  `-2:-1` = last two. The split example assumes at least five pages and sends **two concurrent
  requests**, producing `section-01.pdf` and `section-02.pdf`. For one packet use ordered
  parts instead. Check page count, overlap and order first. AI redaction has different bounds.
- **Inspect before delivery.** Exit 0 or a `.pdf` suffix isn't proof: a helper can save HTML as
  a PDF. Check format, open the file, compare expected pages, text or data, and inspect visible
  changes. Keep originals. Report output paths, checks performed and any gaps. Don't replay an
  ambiguous request or switch to another client after a possibly billed failure.

## Operation index

Use the same isolated launcher with the named script and `--help` for flags. Open only the
matching reference. Prefer authorized bytes to arbitrary URLs.

| Task | Helper or direct route |
| --- | --- |
| [Generate or convert](references/generation-and-conversion.md) | `convert.py` for binary conversions. Use direct HTTP for HTML templates, layout, HTML or Markdown results and precise image selection. |
| [Assemble and edit](references/pdf-manipulation.md) | `merge.py`, `split.py`, `rotate.py`, `add-pages.py`, `duplicate-pages.py`, `delete-pages.py`. Keep at least one page. Confirm before flattening editable content. |
| [OCR and extract](references/extraction-and-ocr.md) | `ocr.py`, `extract-text.py`, `extract-table.py`, `extract-key-value-pairs.py`. Check text coverage first. Searchable PDF and JSON are distinct outputs. |
| [Protect, mark, fill and sign](references/security-signing-and-forms.md) | `watermark-text.py`, `redact-ai.py` (local PDF, staged by default), `sign.py` (local PDF), `password-protect.py` (passwords in arguments; use a private backend for real secrets). Prefer explicit patterns over AI for known targets. Sign last. |
| [Compliance and delivery](references/compliance-and-optimization.md) | `convert.py` for PDF/A; `optimize.py` for compression and linearization options. Validate the final artifact; never mutate a signed original. |

## Multiple operations and product boundaries

- Prefer one supported Build for a single artifact. Order `parts`, scope actions to a part or
  the assembled document, then select `output`. See [workflow recipes](references/workflow-recipes.md)
  for sequencing, separate endpoints and using `assets/templates/custom-workflow-template.py`
  **outside** the installed skill. Never commit generated pipelines under `scripts/`.
- Use `document-extraction-api` for schema-defined fields with citations, structured parsing,
  whole-document Markdown for ingestion, classification or detecting boundaries in a packet.
  Use `remediate-pdf` for new accessibility tagging, repair and PDF/UA-1 checks. Browser display
  belongs to `dws-viewer-api`. A download alone needs no viewer or managed document.
- For explicit MCP requests use the [hosted Nutrient plugin](https://github.com/PSPDFKit/nutrient-mcp-plugins)
  and account sign-in, not the retired local plugin. Configure only with permission. Check the
  tools actually advertised; an MCP call doesn't test the application's integration.

See the [reference index](references/REFERENCE.md) for individual contracts and troubleshooting.
