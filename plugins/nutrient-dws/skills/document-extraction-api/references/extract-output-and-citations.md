# Extract: define the fields and check the evidence

## From a request to a schema

For “invoice number and final total,” the entire `--schema` file is:

```json
{
  "type": "object",
  "properties": {
    "invoice_number": { "type": "string", "description": "Invoice identifier exactly as printed, including leading zeros" },
    "total_amount": { "type": "number", "description": "Final invoice total after tax and discounts, not the subtotal or prior balance" }
  },
  "required": ["invoice_number", "total_amount"]
}
```

Reuse an existing schema when supplied. Otherwise derive only the requested fields. For a
purchase order, put repeated lines under an array with `items` describing one line, rather
than numbering keys. Describe ambiguous roles (supplier vs ship-to), units and formats. Use
field descriptions for field-level hints and `--instructions` for document-wide guidance.
Don't put expected answers into either. Mark only genuinely required values as required.

- Use an object root and the [supported JSON Schema subset](https://www.nutrient.io/guides/dws-data-extraction/extract/define-a-schema.md).
  Omit `additionalProperties`, external references and arbitrary schema composition.
  The helper checks the root, serialized UTF-8 size (32 KiB) and optional instructions
  (10,000 characters). These local checks don't prove service acceptance. Published size
  and depth limits differ between the guide and [API reference](https://www.nutrient.io/api/reference/public/);
  keep schemas small and confirm larger requirements before relying on them.
- For direct HTTP, the bare object above becomes the value of `schema` in the
  [request instructions](integration.md). The CLI constructs that wrapper itself.
- `--no-citations` disables evidence and returns empty metadata; it doesn't reduce pricing.
  `--store-run` requests stored history. Don't enable it without a need and approval.

## Check the result field by field

The helper writes the full JSON response to `--out`. Inspect the saved response, not just its
summary. Check the HTTP status and `output` object before consuming data in application code.

1. **Validate values.** Compare `output.data` with the requested types and business rules.
   Check missing keys and `null` separately from valid zero or false values. Validate ranges,
   patterns and totals yourself; schema acceptance isn't enforcement of every constraint.
   Don't fabricate a missing amount or silently replace the printed total with a calculation.
2. **Follow the same path.** For `output.data.line_items[0].price`, inspect
   `output.metadata.line_items[0].price`, not a top-level `price` or a different row.
   Check the evidence before filtering or reordering arrays. Missing metadata is not evidence.
3. **Interpret the returned shape.** Where present use the leaf's `citation.status` and
   `citation.regions`. `cited` indicates source support, `cited-approx` needs review and
   `uncited` has no grounding. Some responses instead expose flat `match`, `source_bboxes`,
   `bbox` and confidence fields. Use what is actually returned; don't assume all shapes coexist.
   A missing score isn't zero. OCR legibility and source matching don't establish that the
   right business field was selected. Don't present confidence as a probability of correctness.
4. **Check the source.** `pageIndex` starts at zero; `pageNumber` and `output.pages[].page`
   start at one. Prefer individual regions to a union box. For overlays, match the page and
   scale top-left render-space pixel coordinates to displayed dimensions, not PDF points.
   Check the label next to the value: a citation pointing to *Subtotal* is wrong for *Total*.
5. **Deliver only the requested result.** Include source pages where available. Flag missing,
   approximate, invalid or conflicting fields for review; a cited total isn't payment approval.
   Preserve the user's requested JSON shape by reporting review notes separately if necessary.

For example, if line 1's price is cited on page index 0 but line 2's price is uncited,
report page 1 for the first price and flag the second. Don't assign page 1 to both.

## Usage and diagnostics

Keep `requestId` when available for support. `metrics` and `usage` are not extracted fields.
For USD plans look for `usage.global_usd.cost` and optional `usage.price_composition`; legacy
responses may include `usage.data_extraction_credits.cost`. Don't require a specific usage
shape to read data, infer zero cost from missing fields, or expose account balances.

Sources: [Extract](https://www.nutrient.io/guides/dws-data-extraction/extract.md),
[citations and confidence](https://www.nutrient.io/guides/dws-data-extraction/extract/citations-and-confidence.md),
[coordinate spaces](https://www.nutrient.io/guides/dws-data-extraction/parsing/coordinate-spaces.md),
[pricing](https://www.nutrient.io/guides/dws-data-extraction/pricing.md).
