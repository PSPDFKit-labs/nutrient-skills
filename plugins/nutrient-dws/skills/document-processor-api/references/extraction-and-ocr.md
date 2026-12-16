# Searchable PDFs, text, tables and key-value pairs

Choose by the requested result. A PDF with a text layer, extracted page data and schema-defined
business fields are different outputs. Use [Build transport](request-basics.md#build-transport)
for the instructions below, or the [isolated launcher](../SKILL.md#run-a-one-shot-task) for the
listed helpers.

| Result | Route | Check |
| --- | --- | --- |
| Searchable scan or photo | `ocr.py --languages english` or a Build `ocr` action | Open the PDF and select or search known text on the scanned pages. |
| Page text, optionally a plain text file | `extract-text.py --out "$JSON_OUT" --plain-out "$TEXT_OUT"` | Check `pages[].plainText`, reading order and representative characters. The plain file joins nonempty pages, not all page positions. |
| Table data | `extract-table.py` or `json-content` with `tables: true` | Check headers, rows, merged cells and numeric values. An Office conversion is not equivalent. |
| Detected key-value pairs | `extract-key-value-pairs.py` or `json-content` with `keyValuePairs: true` | Check expected keys and values against the source, not a guaranteed custom schema. |
| Named fields with citations, spatial parsing, document Markdown for ingestion, classification or boundary detection | `document-extraction-api` | Use that product's schema, modes and evidence, not Build options. |

## OCR to PDF

Inspect text coverage and orientation first. Don't OCR a born-digital document by default.
Text on the first page doesn't establish that later scans are readable. Correct rotation first;
for mixed packets, scope OCR to the relevant parts. Here only the scan is OCR'd:

```json
{"parts":[{"file":"cover"},{"file":"scan","actions":[{"type":"ocr","language":["english","german"]}]}]}
```

For a wholly scanned document, a top-level action applies after assembly:

```json
{"parts":[{"file":"scan"}],"actions":[{"type":"ocr","language":"english"}]}
```

Use the document's languages, e.g. CLI `--languages english,german` versus a JSON array.
Check `OcrLanguage` in the [reference](https://www.nutrient.io/api/reference/public/) for the
supported names and codes. `skipOcrForSearchableDocuments` is engine-dependent. Inspect faint
text, numbers, accents and non-Latin characters before accepting the result.

## Extract JSON directly

Select `output.type: "json-content"`. Enable only the requested features explicitly; don't
invent a `text` output or an `extraction` action. For plain text only:

```json
{"parts":[{"file":"report"}],"output":{"type":"json-content","plainText":true,"tables":false,"keyValuePairs":false}}
```

For tables and detected pairs together, without plain text:

```json
{"parts":[{"file":"report"}],"output":{"type":"json-content","plainText":false,"tables":true,"keyValuePairs":true}}
```

Use `structuredText` when word, line or paragraph structure is needed. A `language` option
can guide recognition. Check how the selected output already performs recognition before
adding a separate OCR request. If the user needs **both** a searchable PDF and extracted data,
retain the approved PDF and extract from that version as a second operation. Budget both.

The extraction helpers save the JSON response with top-level `pages` and accept `--pages` with
[Build ranges](pdf-manipulation.md). Validate the data against the expected pages and values.
An empty result could mean no matching content, poor recognition or the wrong version; inspect
the source and selected flags before paying to process it again.
