# Changelog

## nutrient-dws ai-gateway 1.0.0

Initial release of the AI Gateway skill in the `nutrient-dws` plugin (2.1.0).

- Teaches chat models (`nutrient-s`/`nutrient-m`/`nutrient-l` via `/responses` or
  `/chat/completions`) vs. the TypeSafe-compatible decision API (`nutrient-document-decision`,
  `nutrient-systemone` via `/systemone`) with calibrated `noul`/`choice`/`score` questions
- No bundled script — plain REST, documented for direct use from any language/stack, including a
  `@typesafe-ai/sdk` cookbook since the gateway is wire-compatible with it
- Covers the two decision models' capability differences (image input, choice/score limits) and
  "good vibe coding"-style guidance on thresholds and reviewable question files

## Unreleased

- `nutrient-dws` 2.5.0: the Data Extraction and grounded RAG skills name the parse modes `light`, `standard` and `deep`, the API's names for `structure`, `understand` and `agentic` (https://linear.app/nutrient/issue/DWS-1733). The helpers' `--mode` choices, defaults and cost tables use them; the API still accepts the earlier names.

- `nutrient-sdk-dev` 1.2.1: clarified Web SDK asset loading, offline licensing and Next.js setup in the `nutrient-web-sdk` skill.
- `nutrient-sdk-dev` 1.2.0: upgraded the `nutrient-document-authoring` skill from a minimal URL stub to a verified v2.2 cookbook covering React StrictMode lifecycle, import/export, toolbar/actions/context-menu customization, `actionCalls`, selection/focus handling, programmatic transactions (`TransactionResult<void>` rules), review mode/tracked changes/comments, `visualHighlights`, spreadsheets, and licensing/evaluation mode.

- `nutrient-dws` 2.4.1: Processor, Extract, Parse and RAG helpers keep completed files if publication fails and report the recovery path. Extract refuses existing destinations, requires confirmation for unknown costs and omits response bodies from errors.
- `remediate-pdf` 1.1.3: Auto-tagging accepts recoverable defects in unencrypted input PDFs and omits response bodies from errors. It checks generated page content within per-stream and document limits, preserving uncertain results separately as private, unverified copies.

- `nutrient-dws` 2.4.0: AI Gateway skill 1.2 adds guidance for evaluating questions, verifying text evidence and diagnosing missing matches. Strengthens the routing example and distinguishes offline, replay and user-approved live checks.

- `nutrient-dws` 2.3.0: added AI Gateway integration and troubleshooting guidance for existing applications, including a ticket-routing example and verification at the destination. Updated model selection for embeddings and Decision v2.
- `remediate-pdf` 1.1.2: added guidance for integrating Accessibility API tagging and validation, checking reports, and recovering from partial failures without re-tagging.
- `make-pdf` 1.0.2: migrated Markdown and HTML PDF generation to the Python SDK 5.x Processor API, including batch, watermark, PDF/A and PDF/UA requests.
- `nutrient-dws` 2.2.0: migrated Processor helpers, the workflow template, Data Extraction Parse and grounded RAG chunking to the Python SDK 5.x API. Processor commands validate responses and refuse existing output paths; split saves each range before submitting the next. Added guidance for verifying results and integrating document workflows into applications.
- Codex marketplace: added `make-pdf` and `remediate-pdf`, which were installable from Claude Code only.
- AGENTS.md: added a rule to bump a plugin's version with every change to its shipped files, and listed where the version is recorded.
- `nutrient-sdk-dev` 1.1.1: version bump so existing installs pick up the iOS and Android trial corrections below. No content change.
- README: added an Updating section with the commands that move an existing Claude Code, Codex, or Skills CLI install to the current version.
- `make-pdf` 1.0.1, `nutrient-dws` 2.1.1, `remediate-pdf` 1.1.1: checks of an existing PDF against PDF/UA now route to `remediate-pdf`. Versions bumped so existing installs receive the change.
- Android SDK skill: the trial dialog is followed by the app being killed 30 minutes later, and the Kotlin note now names 2.4.10 as the minimum, matching the system compatibility guide.
- iOS SDK skill: the trial alert blocks the app, and the app is killed 30 minutes later, matching the Android skill.
- Added a Licensing section to the iOS and Android SDK skills (key call, trial mode, and what happens when the trial hour ends, checked by running each with no key), and a note on the Kotlin version Android SDK 12.1.0 needs.
- remediate-pdf 1.1.0: added `validate.py` (PDF/UA-1 validation through `/accessibility/validate_pdfua`, with the JSON report and a summary of every failed check; a pass is reported as machine validation with the checks a person still has to do). The skill routes PDF/UA validation requests here, sends Word, image, and scanned files to `document-processor-api` for conversion and OCR first, and points to Accessibility Studio for fixes the API can't make (Repair, Remediation, reading order, placeholder alt text). `autotag.py` now stops on PDFs with no text layer (exit 4), confirms above 10 pages instead of 20, accepts `NUTRIENT_API_KEY`, and refuses to overwrite existing files without `--overwrite`. Both scripts share one hardened URL fetch (port 443 only, the connected address re-checked, a total download deadline) and redact the key and PDF password from every error. `pypdf` now needs 7.1.1 or later. Corrected the Section 508 notes: Section 508 requires WCAG 2.0 AA, which PDF/UA-1 conformance supports but doesn't establish on its own.
- Corrected the React Native skill's license call to the package's documented `Nutrient.setLicenseKeys` / `Nutrient.setLicenseKey`, and added `webLicenseKey` to the Flutter skill's `Nutrient.initialize`.
- Added a `nutrient-sdk` routing skill to the `nutrient-sdk-dev` plugin (1.1.0). It loads on document work, checks that the project already uses Nutrient, points to the package for the stack, and explains licensing and trial mode.
- Added a Licensing section to the Web, Node.js, Python, Java, .NET, and Document Engine skills: how the key is supplied and what each SDK does without one, checked by running each with no key.
- Corrected the Document Engine skill: with no `ACTIVATION_KEY` or `LICENSE_KEY` the engine starts in evaluation mode; it does not fail on startup.
- Named the two NuGet packages in the .NET SDK skill (`Nutrient.SDK` and `GdPicture.API`), and documented that `GdPicture.API` needs `RegisterKEY("")` to enter trial mode.
- Made the SDK skills' fallback trigger concrete (the project depends on a Nutrient package, or its instruction file says a license is held), and removed "a watermarked browser PDF viewer" from the Web SDK triggers.
- Refresh the Data Extraction and Processor skills with task routing, a cited invoice example, and guidance for classification and automatic packet separation.
- Point MCP users to the supported hosted Nutrient plugin and mark the local Codex plugin as legacy.
- Added a placeholder `signer-api` skill to the `nutrient-dws` plugin: what the Signer API does, and that it is available only on the Enterprise plan.
- Added a 12.x migration reference to the Android SDK skill: which guides to fetch for 11.x → 12.0 and 12.0 → 12.1, a migration workflow, rules for the RxJava to coroutines conversion, and moving from the legacy `io.nutrient:nutrient` artifact to Maven Central. Also corrected the Maven Central coordinates.
- Updated the PDF-to-Markdown, PDF-to-Text, and Query skills for account-enabled Nutrient CLI releases.
- Added `nutrient auth login`, `status`, and `logout` to the conversion skills.
- Documented free Standard conversion, per-page Vision usage, local processing, usage reporting, API-key automation, and offline behavior.
- Clarified that `query` is free, runs locally, and does not use Vision pages.
- Fixed SHA-256 verification for downloaded CLI archives.

## nutrient-dws-mcp 0.1.0

Initial release of the Codex-focused Nutrient DWS MCP plugin.

- Bundles the pinned `@nutrient-sdk/dws-mcp-server` over local stdio
- Uses MCP tools exclusively; no CLI, direct REST, or Python helper fallback
- Includes a focused tool-routing skill with browser OAuth and file-safety guidance
- Adds a Codex repo-marketplace entry for local installation and review

## nutrient-dws dws-viewer-api 1.0.0

Initial release of the DWS Viewer API skill in the `nutrient-dws` plugin (hybrid doer + pointer).

**New:**
- `viewer-session.py` doer script: uploads a document to `POST /viewer/documents` and mints a browser viewer session JWT via `POST /viewer/sessions`, with `upload`, `session`, one-shot `upload-and-session`, and `delete` (teardown) subcommands plus an app-provided (`--app-provided`) mode
- Dedicated `NUTRIENT_DWS_VIEWER_API_KEY` (separate product) with **no silent fallback** to the Processor key — a global DWS key requires an explicit `--allow-global-key` opt-in (avoids minting a browser JWT against the wrong product)
- Least-privilege sessions: default `["read"]`; `write`/`download` require explicit `--allow-write`/`--allow-download`; `--expires-in` clamped to a 24h ceiling with a short-TTL warning; JWT printed once to stdout or written to a `0600` file (`--jwt-out`); API key redacted from error output
- Best-effort cleanup of the uploaded document on every `upload-and-session` failure path (non-2xx, non-JSON 2xx, missing-jwt, or `--jwt-out` write failure), via the confirmed-live `DELETE /viewer/documents/{id}`; live teardown verified by document-list absence (GET-by-id is not a liveness signal)
- `references/viewer-decision-matrix.md` (single source of truth for Viewer API vs Web SDK vs Document Engine routing + confirmed delete contract) and `references/embed-guide.md` (the `NutrientViewer.load({ session })` embed, CDN snippet, llms.txt links)
- `tests/smoke-test-guide.md` for live verification, `tests/smoke_viewer.py` for keyless routing-collision/registration assertions (enforces the `nutrient-web-sdk` disambiguation), and 32 keyless/mocked unit tests

## nutrient-dws grounded-rag-ingestion 1.0.0

Initial release of the grounded RAG ingestion skill in the `nutrient-dws` plugin.

**New:**
- `chunk.py` doer script: transforms `/extraction/parse` spatial output into provenance-carrying JSONL — one chunk per logical element, each with element type, page index, bounding box, confidence, and reading order
- Reuses `document-extraction-api`'s `create_client()` + `client.parse()` rather than re-implementing the API call; runs its own preflight credit-cost gate
- Collision-safe `chunk_id` scheme: content-anchored `doc_id` (never the basename) plus `_e` inter-element and `_tr`/`_kv`/`_w` intra-element discriminators
- Three chunking strategies (element, reading-order-window, table-row), table span-expansion, key-value region mapping, and `--min-confidence` filtering
- `references/provenance-chunk-schema.md`, an illustrative embedding example, and a generated test fixture

## make-pdf 1.0.1 / remediate-pdf 1.0.1

Repackaged both skills as standalone plugins so the install id matches the skill.

**Changed:**
- Install ids are now `make-pdf@nutrient-skills` and `remediate-pdf@nutrient-skills` (previously both shipped inside `nutrient-dws`, whose id said nothing about either skill)
- `remediate-pdf` now bundles its own copy of `verify-pdf.py`, so checking tagged output no longer reaches into the make-pdf plugin (a smoke-test assertion keeps the two copies byte-identical in-repo)
- `make-pdf`'s chaining docs now reference `document-processor-api` (sign/redact/merge) and `remediate-pdf` as separately installable plugins
- `nutrient-dws` returns to its API-scripts scope (`document-processor-api`, `document-extraction-api`)

## nutrient-dws remediate-pdf 1.0.0

Initial release of the remediate-pdf skill in the `nutrient-dws` plugin (auto-tag only).

**New:**
- `autotag.py` doer script: uploads a PDF to `POST /accessibility/autotag` and writes back the PDF/UA-tagged document, via the dedicated DWS Accessibility API (separate `NUTRIENT_ACCESSIBILITY_API_KEY`)
- Direct `httpx` transport (the `nutrient-dws` SDK exposes no Accessibility method); no silent fallback to the Processor key; `--url` SSRF validation; client-side 150 MiB check; quota-confirmation gate; API-key redaction from error output
- `references/accessibility-api-reference.md` and `references/pdf-ua-wcag-compliance-notes.md`
- Conformance **validation is intentionally not part of this skill**: the DWS Accessibility API exposes no validation endpoint yet. Check tagged output with the sibling `make-pdf` skill's `verify-pdf.py` (structural PDF/UA signals, optional veraPDF audit)

## nutrient-dws make-pdf 1.0.0

Initial release of the make-pdf skill in the `nutrient-dws` plugin — Markdown/HTML to compliance-grade PDF via the DWS Build API.

**New:**
- `make-pdf.py`: single files or whole directories (non-recursive, 4 concurrent builds, per-file frontmatter/first-heading/filename titles, no overwriting); outputs standard PDF, accessible PDF/UA (`--accessible`), or archival PDF/A (`--pdfa`, all seven conformance levels), with diagonal text watermarks (`--watermark`)
- Built-in conformance verification after every compliance build: exit `3` = generated but failed verification (PDF kept for inspection); `--no-verify` is the explicit opt-out; verification that cannot run also exits `3` rather than silently passing
- `verify-pdf.py`: standalone structural PDF/UA-1 / PDF/A checker for any PDF or directory (pikepdf), escalating to a full veraPDF audit when `verapdf` is on PATH
- `document`/`memo` templates with light/dark print CSS; real CommonMark+GFM parsing (`markdown-it-py`); documented Chromium limits (no CSS running headers or `target-counter` TOC page numbers)
- Fully offline smoke suite (14 checks, no key or network)

## query 1.0.0

Initial release of the query skill — ranked (BM-25) search over an already-extracted document, returning only the most relevant line windows instead of the whole file.

**New:**
- `query` skill: `query text INPUT "QUERY"` ranks every line of a converted `.md`/`.txt` (or a prebuilt index) and returns the top line windows with global line numbers — "parse once, query many"
- `--emit-index` writes a reusable, self-contained index so repeat questions skip the rebuild
- Shares the `~/.local/share/nutrient/cli/` install and 6-hour update check with `pdf-to-markdown` / `pdf-to-text` (one binary backs all of them)
- Claude Code and Codex plugin manifests

## pdf-to-markdown 1.2.0

**Changed:**
- SKILL.md now points to the `query` skill for searching large conversions instead of reading them back into context ("parse once, query many")

## pdf-to-text 1.1.0

**Changed:**
- SKILL.md now points to the `query` skill for searching large conversions instead of reading them back into context ("parse once, query many")

## pdf-to-text 1.0.0

Initial release of the pdf-to-text skill — layout-preserving plain-text extraction from PDFs, backed by the same `nutrient` CLI as pdf-to-markdown.

**New:**
- `pdf-to-text` skill: each word is placed on a character grid mirroring its on-page position, so columns, indentation, and tabular alignment survive the conversion
- Shares the `~/.local/share/nutrient/cli/` install and 6-hour update check with `pdf-to-markdown` (one binary backs `pdf-to-markdown`, `pdf-to-text`, and `self-update`)
- Claude Code plugin manifest

## pdf-to-markdown 1.1.0

Adapts the wrapper for nutrient 1.1.0's verb-aware CLI.

**Changed:**
- `bin/pdf-to-markdown` now execs through a `pdf-to-markdown`-named symlink so the multi-call binary dispatches on `argv[0]`; forward- and backward-compatible with pre-1.1.0 binaries

## nutrient-sdk-dev 1.0.0

Initial release of the Nutrient SDK development plugin — an umbrella set of skills for building with the Nutrient SDK families.

**New:**
- 13 skills, one per SDK family: `nutrient-web-sdk`, `nutrient-document-authoring`, `nutrient-ios-sdk`, `nutrient-android-sdk`, `nutrient-react-native-sdk`, `nutrient-flutter-sdk`, `nutrient-maui-sdk`, `nutrient-python-sdk`, `nutrient-java-server-sdk`, `nutrient-nodejs-server-sdk`, `nutrient-dotnet-server-sdk`, `nutrient-document-engine`, `nutrient-ai-assistant`
- Each skill points to the relevant nutrient.io API reference and guide URLs (`llms.txt` dumps where available) and example repositories for that SDK
- Corrects stale training data on package names and APIs (e.g. `@nutrient-sdk/viewer` / `NutrientViewer.load`, the PSPDFKit → Nutrient rebrand)
- Claude Code and Codex plugin manifests

## nutrient-dws 2.0.0

Full content rewrite and relicense (Apache-2.0 → MIT) of the DWS document processing skill.

**Changed:**
- Skill content replaced with the canonical implementation from `PSPDFKit-labs/nutrient-agent-skill/nutrient-document-processing/`
- Relicensed from Apache-2.0 to MIT (all authors are Nutrient employees)
- `SKILL.md` rewritten with richer decision rules, anti-patterns, multi-step workflow guidance, and security hardening addendum
- `scripts/` refreshed: 17 single-operation Python scripts (added `add-pages.py`, `delete-pages.py`, `duplicate-pages.py`; removed demo `ocr-watermark*.py` scripts)
- `references/` expanded from 2 to 8 documents: added `compliance-and-optimization.md`, `extraction-and-ocr.md`, `generation-and-conversion.md`, `pdf-manipulation.md`, `request-basics.md`, `security-signing-and-forms.md`, `workflow-recipes.md`
- `assets/templates/custom-workflow-template.py` updated to reflect new multi-step workflow pattern
- `agents/openai.yaml` added for OpenAI Codex agent interface
- `tests/testing-guide.md` added

## nutrient-document-processor-api 1.0.0

Initial release of the Nutrient DWS Processor API plugin.

**New:**
- 18 ready-to-run Python scripts for document conversion, extraction, transformation, and security operations
- Custom workflow template for multi-step document pipelines
- Support for Claude Code (via marketplace), OpenAI Codex, and manual agent installation
