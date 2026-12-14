# Generation and conversion

Choose the source and expected output separately. The examples below are [Build instructions](request-basics.md#build-transport).
For a dedicated route such as `POST /processor/generate_pdf` or `/processor/convert_to_pdf`,
use its own [request schema](https://www.nutrient.io/api/reference/public/), not `parts`.

## HTML, URLs and assets

When you control the markup, prefer a repeatable HTML template. Upload the HTML and assets
under the referenced multipart field names. Match asset names to the template's relative
references. Layout belongs on the **HTML part**, not the PDF output. Margins are in mm.

```json
{"parts":[{
  "html":"index.html","assets":["style.css","logo.png"],
  "layout":{"orientation":"landscape","size":"A4",
            "margin":{"top":20,"bottom":20,"left":15,"right":15}}
}]}
```

For an approved hosted web page, use `{"parts":[{"html":{"url":"https://example.com/report.html"}}]}`.
A remote **document** uses `file.url` instead. Neither is permission to fetch arbitrary URLs.
Prefer supplied assets for reproducibility. Remote asset policy, redirects, load deadlines
and font restrictions can change the rendered layout. Inspect images, fonts, headers, margins,
page breaks and clipped text, not just HTTP success.

## Office and image inputs

For uploaded files, use `file` handles. Assemble a report and a photo directly into one PDF:

```json
{"parts":[{"file":"report_docx"},{"file":"photo_jpeg"}]}
```

For approved remote-only inputs use JSON. For example:

```json
{"parts":[{"file":{"url":"https://example.com/report.docx"}}]}
```

Check [supported file types](https://www.nutrient.io/guides/dws-processor/file-types.md).
Common sources include DOCX, XLSX, PPTX, JPEG and PNG. Password-protected Office files are
rejected even with a part password. Confirm expected treatment of tracked changes, print areas,
sheet pagination and image orientation. Don't send additional conversion calls for photos
already supported in a packet.

## Select the output

- **PDF to Office:** `{"parts":[{"file":"source"}],"output":{"type":"docx"}}`.
  Other Office targets include `xlsx` and `pptx`. Inspect tables, page flow, formulas or slide
  layout as applicable. Converting to XLSX is different from [extracting table data](extraction-and-ocr.md).
- **HTML or Markdown:** Build has `output.type` values `html` and `markdown`. For HTML select
  `layout: "page"` or `"reflow"` on the **HTML output**. Confirm the response encoding and
  handle text, not a PDF. Use `document-extraction-api` for document parsing and ingestion.
- **PDF/A or optimized PDF:** see [compliance and optimization](compliance-and-optimization.md).

For [PDF to image](https://www.nutrient.io/guides/dws-processor/tools-and-api/pdf-to-image-api.md),
request `type: "image"` and select `format` (`png`, `jpeg`, `jpg` or `webp`). Supply at least
one of `dpi`, `width` or `height`. This renders the first page only:

```json
{"parts":[{"file":"source","pages":{"start":0,"end":0}}],
 "output":{"type":"image","format":"png","dpi":150}}
```

One rendered page yields an image. Multiple pages can yield a ZIP, **not** a single image.
Verify actual type, page count, dimensions and order before naming or unpacking the result.

## Helper boundaries

Use [the isolated launcher](../SKILL.md#run-a-one-shot-task) with `convert.py --format pdf`
or another compatible binary target. CLI format names are not literal Build output types.
The 3.1.0 client supplies a default resolution for image conversion; use direct Build for
precise page selection or dimensions. Avoid `convert.py --format html` and `--format markdown`:
the client returns `content` but the writer expects `buffer`, so a completed request can fail
locally. Choose the supported path **before** sending the file. Don't auto-retry a writer error.
