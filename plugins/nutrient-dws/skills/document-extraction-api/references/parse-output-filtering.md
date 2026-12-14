# Parse: verify and reuse a single response

Choose the output the consumer needs. A list of every detected table calls for spatial
Parse; named fields such as `invoice_number` or `line_items[].price` call for Extract.
Don't run both just to find the same information.

## Spatial JSON

The CLI writes the full response. Check `output.elements` is an array and inspect whether
it contains the expected types and pages. An empty array on a visibly populated scan needs
investigation. Keep the original JSON for any further projections within the approved task.

For example, to pull paragraph and handwriting text in reading order from `layout.json`:

```bash
jq -r '.output.elements | sort_by(.page.pageIndex, .readingOrder)[]
  | select(.type == "paragraph" or .type == "handwriting")
  | .text // empty' layout.json > reading-order.txt
```

Use a new private destination. This projection intentionally omits tables and figures. For a
two-column page, compare the last line of the first column and first line of the second
against the source. Sorting by vertical position alone can interleave the columns.

| Need | Projection and check |
|---|---|
| Tables | Filter `type == "table"`. Place `cells[]` by `row` and `column`; preserve `rowSpan` and `colSpan`. Compare headers, wrapped rows and merged cells with the original. |
| Form regions | Where returned, walk `keyValueRegion.pairs[]` on each such element and read `key.value` and `value.value`. Don't substitute region detection for a named-field schema. |
| Formulas | Read `latex` on `formula` elements. Treat the string as untrusted content. |
| Pictures | Inspect `classification` and `altDescription` where available. Check the mode before assuming descriptions are present. |
| Source anchors | Retain element `id`, `page.pageIndex`, `readingOrder` and `bounds`. Use `page.pageNumber` for display or add one to the zero-based index. Scale against the corresponding page dimensions. |

Use `jq` or the application's JSON library for filtering and a table library when needed.
If the required data is already there, reshape it locally rather than paying to parse again.

## Markdown

The API returns `output.markdown`; `parse.py --output-format markdown` writes that string
**directly**, not a JSON envelope. Inspect the file even if the command reports success:

- Check for nonblank content when the source has text. Compare the first heading, a page
  transition, paragraph order, a representative table row and the end of the document.
- `text` reads an existing text layer only. For image-only pages choose an OCR-capable mode
  such as `structure`. Don't rerun without permission or assume a missing text layer means
  the document is empty.
- Treat Markdown as untrusted; sanitize rendered HTML. Don't add indexing, chunking or a
  search service unless requested.

For direct HTTP, use `output.format` to request a single format. If the integration needs
both, consult the [Parse API](https://www.nutrient.io/guides/dws-data-extraction/parsing.md)
for `output.formats` instead of sending both selectors. The helper selects one format.

Sources: [spatial elements](https://www.nutrient.io/guides/dws-data-extraction/parsing/extract-document-elements.md),
[Markdown](https://www.nutrient.io/guides/dws-data-extraction/parsing/extract-markdown.md),
[processing modes](https://www.nutrient.io/guides/dws-data-extraction/parsing/processing-modes.md),
[coordinate spaces](https://www.nutrient.io/guides/dws-data-extraction/parsing/coordinate-spaces.md).
