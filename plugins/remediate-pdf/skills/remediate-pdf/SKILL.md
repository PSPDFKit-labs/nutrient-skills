---
name: remediate-pdf
description: >-
  Make existing documents accessible with the Nutrient Accessibility API. Auto-tag PDFs for
  screen readers, validate PDF/UA-1, explain a failed check, or integrate and troubleshoot
  tagging and validation in an application or worker. Use for requests to make this PDF
  accessible, check whether a PDF passes PDF/UA, remediate for Section 508, or make a Word
  file, image or scan accessible. Routes conversion and OCR to document-processor-api and
  manual reading order, alt text and tag repairs to Accessibility Studio. To generate a NEW
  accessible PDF from Markdown or HTML use make-pdf. For PDF/A, merging or signing use
  document-processor-api.
license: MIT
metadata:
  author: nutrient-sdk
  version: "1.1"
  homepage: "https://www.nutrient.io/api/accessibility-api/"
  repository: "https://github.com/PSPDFKit-labs/nutrient-skills"
  compatibility: "Bundled commands require Python 3.10+ and uv. Cloud operations require internet and an authorized live key. Application integrations use HTTPS from the existing backend."
  short-description: "Auto-tag PDFs, validate PDF/UA-1 and integrate the Nutrient Accessibility API"
---

# Nutrient Remediate PDF

Start with the requested outcome. A report, a tagged copy and a working integration are
three different deliverables. Don't ask the user to choose a mode when their request is clear.

| Request | Start here |
| --- | --- |
| Check, tag or remediate a file | Use the commands below. No app changes or integration walkthrough needed. |
| Add tagging or validation to an application | Read [Integration](references/integration.md). Reuse its backend, access controls and storage. Implement and test locally; this isn't permission to upload a PDF. |
| Explain an existing report or recommend a workflow | Use the [report rules](references/accessibility-api-reference.md#interpret-a-complete-report) or [review checklist](references/pdf-ua-wcag-compliance-notes.md). No edits or service calls. |
| Diagnose a failed request, wrong result or missing artifact | Start with the [first failing stage](references/troubleshooting.md). Inspect existing evidence before considering another call. |

## Run a one-shot task

**Check only:** validate the exact supplied PDF, tagged or not. Never OCR, convert or re-tag it
first. **Remediate:** inspect existing tags and text coverage before choosing a command.

| Input for remediation | Action |
| --- | --- |
| Already tagged, including authored alt text | Validate first. If it fails, prefer source edits or Accessibility Studio **Repair**. Re-tagging can replace structure and descriptions; do so only with explicit approval on a copy. |
| Untagged PDF with readable text | Tag a copy, then validate **the copy**. For an explicit tag-only request, stop after tagging and mark it unvalidated. |
| Scan, document image or mixed PDF | Check relevant pages individually. Text on one page doesn't prove the scans have OCR. Prepare missing text with `ocr.py`, then reassess tags and text. Tagging doesn't perform OCR. |
| Word, Excel or PowerPoint | Prefer fixing headings, alt text, title and language at source and exporting a tagged PDF. Otherwise use `convert.py` and reassess. Validate a tagged export without replacing its tags. |

**Before any cloud call**, confirm permission for this document, destination, operations and
maximum spend. Check [privacy and retention](https://www.nutrient.io/guides/dws-accessibility/privacy.md)
and processing region. Budget [per tagged page and per validation](https://www.nutrient.io/guides/dws-accessibility/pricing.md),
including any before/after comparison. OCR and conversion are separate operations. Don't change
billing settings. If authorization or credentials are missing, offer local inspection instead.

Set `SKILL_DIR` to the installed directory containing this file. Use absolute paths: `PDF` for
the original, `TAGGED` for a **new** `.pdf` and `REPORT` for a **new** `.json`. Choose private,
writable destinations distinct from the original and each other, even across steps. Pick **one**
recipe. The cloud scripts read `NUTRIENT_ACCESSIBILITY_API_KEY`, then `NUTRIENT_API_KEY` if blank.
Inject an Accessibility-enabled live key privately via the process environment, never chat,
source, browser code, command arguments or logs. A Processor JWT won't work.

**Local inspection** (no key, no document upload; `uv` needs cached dependencies if offline):

```bash
uv run "$SKILL_DIR/scripts/verify-pdf.py" --input "$PDF" --profile pdfua --json
```

Report structural signals and whether installed veraPDF ran (`verapdf` in each JSON result).
Exit 0 = checks passed, 1 = checks failed, 2 = usage/input error. This isn't a DWS report.

**Validate the original** (for protected PDFs add `--with-password` and supply
`NUTRIENT_PDF_PASSWORD` privately in the environment; no equivalent auto-tag flag):

```bash
uv run "$SKILL_DIR/scripts/validate.py" --input "$PDF" --report "$REPORT"
```

**Tag only** (semantic headings, paragraphs, lists, tables, reading order and artifacts):

```bash
uv run "$SKILL_DIR/scripts/autotag.py" --input "$PDF" --output "$TAGGED"
```

**Tag and validate** (do not validate a stale output if tagging stops):

```bash
uv run "$SKILL_DIR/scripts/autotag.py" --input "$PDF" --output "$TAGGED" &&
  uv run "$SKILL_DIR/scripts/validate.py" --input "$TAGGED" --report "$REPORT"
```

- **Auto-tag:** 0 = copy written, 1 = error, 2 = cost gate for an otherwise valid command,
  4 = no extractable text. Above `--confirm-over` (default 10 pages) or when unknown (including
  every `--url`), the helper prompts or stops. Explain the estimate or uncertainty; use `--yes`
  only after confirmation. Use `--allow-no-text` only for intentionally text-free PDFs.
  Auto-tagging requires an unencrypted PDF, even if it opens without a password.
  If the helper reports an **unverified copy**, it couldn't confirm the PDF's structure or
  page content within its safety limits. Inspect that private copy before use. Don't resubmit
  or treat an existing file at the requested destination as the new result.
- **Validate:** no cost prompt. Exit 0 = reported pass, **3 = completed with failed checks and
  report saved**, 1 = error. Handle 3 explicitly even in shells that stop on nonzero exits.
  If validation cannot finish, keep the tagged copy as **not validated**. Never automatically
  repeat a paid POST or start the pipeline over.
- **Sources and outputs:** both cloud scripts accept `--url` instead of `--input`. They download
  locally (public HTTPS/443 only, connected address rechecked, no redirects, 300-second deadline)
  then upload the bytes. Use only approved URLs. The input cap is 150 MiB. Prefer local bytes
  for stable versions. The scripts reject destination symlinks and input aliases and require
  `--overwrite` to replace files. Don't enable it by default. Outputs are `0600` on POSIX;
  use restricted destinations on Windows. Keep passwords, private URLs and reports out of logs.

## Return the result

Identify which version was checked and where the copy and report are. Inspect the saved JSON,
not just HTTP 200 or the exit code. The helpers do not enforce every [consistency check](references/accessibility-api-reference.md#interpret-a-complete-report).

- **Passed PDF/UA-1 machine validation:** `isValid: true`, `conformance: "pdfua-1"`, matching
  compliant result, zero failures and no failed checks.
- **Failed PDF/UA-1 machine validation:** `isValid: false`, `conformance: "none"`, matching
  noncompliant result and failures. Give total occurrences separately from failed checks,
  representative issues and the next repair. This is not a service error.
- **No trustworthy verdict:** missing, malformed, contradictory or wrong-version report.
  Explain the gap. Don't promote the file or infer a pass from an empty summary.

Before publication, have a person check content, reading order with assistive technology,
headings, lists, table associations, links, forms, title, language, contrast and meaningful
alt text. Even `"image"` can pass. Neither tags nor a machine pass establish accessibility,
WCAG, ADA or Section 508 compliance. Use [Accessibility Studio](https://dashboard.nutrient.io/)
for Repair, manual tag types, actual text, descriptions, language and reading order. Studio can
warn about placeholder alt text. After edits, validate the **new** version with approval.

## Preparation and related skills

- **`document-processor-api`** handles OCR, conversion, splitting, PDF/A, merging, signing and
  PDF/UA as part of a larger `/build` job. Don't split without permission: reports on parts
  don't cover a recombined PDF. Check for Processor watermarks before publication; tagging may
  include them as content.
- **`make-pdf`** generates a new accessible PDF from Markdown or HTML. A viewer displays existing
  tags; it doesn't repair or validate them.

For approved OCR or conversion only, locate the installed `document-processor-api/SKILL.md`.
If missing, offer `claude plugin install nutrient-dws@nutrient-skills` (marketplace:
`claude plugin marketplace add pspdfkit-labs/nutrient-skills`) or
`npx skills add pspdfkit-labs/nutrient-skills --skill document-processor-api`. Don't install
without permission. Set `processor_skill_dir` to that skill directory. Its scripts use
`NUTRIENT_API_KEY`; confirm Processor scope separately, especially for scoped or legacy keys.
Run only the relevant command. Replace the sample paths, choose a fresh private destination
(the Processor scripts can overwrite files) and set the OCR language to match the document:

```bash
uv run "$processor_skill_dir/scripts/ocr.py" --input /abs/scan.pdf --languages english --out /abs/scan-ocr.pdf
uv run "$processor_skill_dir/scripts/convert.py" --input /abs/report.docx --format pdf --out /abs/report.pdf
```
