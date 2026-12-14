# Assemble and edit PDFs

Use [Build transport](request-basics.md#build-transport) for these JSON instructions. Field
names identify uploaded files. For file tasks use the [isolated helper launcher](../SKILL.md#run-a-one-shot-task).
A user asking to discover boundaries between documents needs `document-extraction-api`, not a
guessed set of page ranges.

## Merge, split or reorder

For [merge](https://www.nutrient.io/guides/dws-processor/tools-and-api/pdf-merge-api.md), order
`parts` exactly as requested. Omit `pages` for a whole input. No merge action is needed.

```json
{"parts":[{"file":"cover"},{"file":"body"},{"file":"appendix"}]}
```

[Build ranges](https://www.nutrient.io/guides/dws-processor/developer-guides/combine-workflows.md)
are **zero-based with both ends included**. Negative indexes count from the end. Use physical
pages, not printed labels; clarify if front matter changes the intended numbering.

| Request on an eight-page PDF | Helper range | Build `pages` | Expected physical pages |
| --- | --- | --- | --- |
| First page | `0:0` | `{"start":0,"end":0}` | 1 |
| First three | `0:2` | `{"start":0,"end":2}` | 1, 2, 3 |
| Pages 4–6 | `3:5` | `{"start":3,"end":5}` | 4, 5, 6 |
| Last two | `-2:-1` | `{"start":-2,"end":-1}` | 7, 8 |

**One output:** reuse a field for each range in the desired order. This returns pages
7, 8, 1, 2, 3, 1 in **one** PDF for that eight-page input:

```json
{"parts":[
  {"file":"report","pages":{"start":-2,"end":-1}},
  {"file":"report","pages":{"start":0,"end":2}},
  {"file":"report","pages":{"start":0,"end":0}}
]}
```

**Separate outputs:** `split.py --ranges '0:2,-2:-1' --out-dir "$OUT" --prefix section`
uses **one Build per range**, not a single ZIP response. Expect `section-01.pdf` and
`section-02.pdf` in requested range order. All names are checked before submission. The helper
saves each result before starting the next and stops at the first failure. Keep earlier files;
reconcile the failed range before retrying. Use a multi-page PDF, a fresh directory and a simple
filename prefix. Check bounds and intentional overlap before submission.

For remote inputs, provide a trustworthy `--page-count` for deletion, indexed insertion or
partial rotation. For split it enables bounds checks. Local PDFs are counted with pypdf.

For `duplicate-pages.py --pages 1,0,1` the values are **indices**, not ranges: output pages
2, 1, 2 only. `delete-pages.py` takes indices to omit; retain at least one page. For a leading
negative value use `--pages=-1` where supported. `add-pages.py --count 1` appends one blank
page unless `--index` selects an insertion point. In Build insert a part such as
`{"page":"new","pageCount":1}` at that point.

## Rotate without dropping pages

`rotate.py --angle 90 --pages 1:2` rotates physical pages 2 and 3. A Build `rotate` action
uses `rotateBy` (90, 180 or 270 degrees clockwise). Apply it to the selected part **only**.
For a document of at least four pages, this preserves the first page and everything after 3:

```json
{"parts":[
  {"file":"report","pages":{"start":0,"end":0}},
  {"file":"report","pages":{"start":1,"end":2},"actions":[{"type":"rotate","rotateBy":90}]},
  {"file":"report","pages":{"start":3,"end":-1}}
]}
```

Omit empty leading or trailing parts. To rotate the entire packet, use a top-level action.
Check the page count, orientation of selected pages and unchanged neighbors before delivery.

## Flatten only a final copy

Confirm the user no longer needs editable fields or annotations. Fill and verify values first.
This example flattens all annotations; use `annotationIds` to narrow the action if needed.

```json
{"parts":[{"file":"filled"}],"actions":[{"type":"flatten"}]}
```

Flattening is not redaction. Preserve the editable original. Verify rendered values and the
intended loss of interactivity before [signing](security-signing-and-forms.md). Don't mutate
a signed file to finish assembling a packet.
