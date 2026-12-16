# Nutrient Skills

This repository contains AI agent skills for [Nutrient](https://www.nutrient.io/) APIs and SDKs.

Each skill lives under `plugins/<plugin-name>/skills/<skill-name>/SKILL.md`. Read the relevant SKILL.md for instructions on how to use a skill.

## Available Skills

- **Hosted MCP** — Use the [Nutrient plugin](https://github.com/PSPDFKit/nutrient-mcp-plugins) when the user wants an agent to process documents through MCP. The local `nutrient-dws-mcp` plugin in this repository wraps the retired server.
- **nutrient-dws / document-processor-api** — Convert, transform, redact, sign, watermark, OCR, and secure documents via the Nutrient DWS Processor API (Python scripts via `uv`).
- **nutrient-dws / document-extraction-api** — Parse documents into spatial elements or Markdown, extract schema-defined fields with citations, classify documents against labels, or detect boundaries in a merged packet via the Nutrient Data Extraction API.
- **nutrient-dws / grounded-rag-ingestion** — Chunk a document into provenance-carrying JSONL ready for embedding. Each chunk carries element type, page index, bounding box, confidence, and reading order. Use for grounded RAG, cited retrieval, or confidence-aware ingestion pipelines.
- **nutrient-dws / dws-viewer-api** — Upload documents to Nutrient cloud storage and mint browser viewer session JWTs via the DWS Viewer API. Use for cloud-backed document viewing, annotation, forms, and signing without running server infrastructure. NOT for the self-hosted Web SDK (`nutrient-web-sdk`) or self-hosted persistence (`nutrient-document-engine`).
- **nutrient-dws / ai-gateway** — Call OpenAI-compatible chat models (`nutrient-s`/`nutrient-m`/`nutrient-l`) or the TypeSafe-compatible decision API (`nutrient-document-decision`, `nutrient-systemone`) via the Nutrient AI Gateway. Use for calibrated yes/no (`noul`), label (`choice`), or ordered-scale (`score`) judgments in place of fragile parsing/regex/keyword-matching — plain REST, no bundled script, works with `@typesafe-ai/sdk` unmodified.
- **nutrient-dws / signer-api** — Placeholder: introduces the DWS Signer API (send documents for eSignature, track envelopes), which is available only on the Enterprise plan; points interested users to sales.
- **make-pdf / make-pdf** — Generate PDFs from Markdown or HTML via DWS, single files or whole directories, with accessible PDF/UA, archival PDF/A, and watermark outputs plus built-in conformance verification (structural checks, optional veraPDF audit).
- **remediate-pdf / remediate-pdf** — Make existing documents accessible with the Nutrient Accessibility API: auto-tag PDFs with PDF/UA semantic structure (headings, lists, tables, reading order), validate against PDF/UA-1 with a JSON report, and route Word, image, and scanned files through conversion and OCR in `document-processor-api` first (Python scripts via `uv`; offline check: verify with the bundled `verify-pdf.py`).
- **loan-file-review / loan-file-review** — Developer preview. Review loan files with the Nutrient Data Extraction API: split a loan packet, classify each document, extract the fields underwriters review with their source page and position, cross-check values between documents, and list what a person should check (Python script via `uv`; also runs from responses saved through the Nutrient connector where api.nutrient.io is blocked). Document review support, not a lending decision.
- **pdf-to-markdown / pdf-to-markdown** — Extract text from PDFs as structured, semantic Markdown. Use when converting a PDF to Markdown, extracting text from a PDF, or processing one or more PDFs into Markdown output.
- **pdf-to-text / pdf-to-text** — Extract text from PDFs as layout-preserving plain text. Use when the consumer wants raw text only, when columns and tables must stay spatially aligned, or when downstream tooling can't parse Markdown. Prefer `pdf-to-markdown` when the consumer benefits from semantic structure.
- **query / query** — Find the most relevant passages in an already-extracted document (the output of `pdf-to-markdown` / `pdf-to-text`) with ranked BM-25 search that returns only the top line windows. Use to answer a question or pull a section from a large converted file without reading it all back into context.
- **nutrient-sdk-dev** — Building with a Nutrient SDK. 14 skills: `nutrient-sdk`, which routes document work to the right SDK and explains licensing and trial mode, and one per SDK family: `nutrient-web-sdk`, `nutrient-document-authoring`, `nutrient-ios-sdk`, `nutrient-android-sdk`, `nutrient-react-native-sdk`, `nutrient-flutter-sdk`, `nutrient-maui-sdk`, `nutrient-python-sdk`, `nutrient-java-server-sdk`, `nutrient-nodejs-server-sdk`, `nutrient-dotnet-server-sdk`, `nutrient-document-engine`, `nutrient-ai-assistant`. Each points to the right nutrient.io API/guide URLs and example repos for that SDK.

## Changing a plugin

Bump the plugin's version in the same pull request as any change to its skills or other shipped files. Claude Code decides whether an installed plugin is current by its version number, not its content. A change merged without a bump never reaches existing installs: `claude plugin update` reports "already at the latest version".

Change the version in each place it is recorded, and keep them equal:

- `plugins/<plugin>/.claude-plugin/plugin.json`
- `plugins/<plugin>/.codex-plugin/plugin.json`
- the plugin's entry in `.claude-plugin/marketplace.json`
- `PLUGIN_VERSIONS` in `scripts/validate-pdf-cli-skills.py`, for `pdf-to-markdown`, `pdf-to-text`, and `query`

Add a line to `CHANGELOG.md` that names the plugin and the new version. Changes to `README.md`, `AGENTS.md`, `CHANGELOG.md`, or CI alone do not need a bump.
