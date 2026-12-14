# Multi-step Processor workflows

First identify the artifacts the user actually wants. For one PDF, prefer ordered `parts`,
part-local edits and then top-level `actions` in one [Build](request-basics.md#build-transport)
where supported. Multiple billable operations can share one request. Separate outputs,
review gates and dedicated operations such as `/sign` need their own handling. Don't reprocess
inputs merely to change how a stored result is delivered.

## Example: mixed review packet

The caller supplied a photo, a two-page report and one page of notes, in that order. The
requested result is a single PDF with an optional **DRAFT FOR REVIEW** stamp. Use the same
[backend controls as a merge](integration.md), adapted for three authorized inputs. Validate
image format, dimensions, decoded size and orientation, not just the filename. Build converts
the photo; no separate image conversion or merge action is needed.

```json
{
  "parts":[{"file":"photo"},{"file":"report"},{"file":"notes"}],
  "actions":[{
    "type":"watermark","text":"DRAFT FOR REVIEW","width":"90%","height":"55%",
    "fontSize":54,"fontColor":"#992222","rotation":35,"opacity":0.6
  }]
}
```

Upload matching fields. Add the action on the server only when requested. Otherwise omit
`actions` entirely. Don't pass through caller-supplied Build JSON. Expect photo → report 1 →
report 2 → notes, **four** readable pages. Render the delivered file. Check that the mark is
legible at page-fit against both light and dark areas without obscuring content. The settings
above are starting values, not a guarantee. A provider watermark doesn't satisfy the request.
Test stamp-off separately with mocks.

## Sequencing by outcome

| Goal | Sequence and boundary | Before release |
| --- | --- | --- |
| Searchable scan plus extracted text | OCR the needed pages; keep that searchable PDF. Extract JSON from that exact version in a second operation. If only data is needed, check [direct extraction](extraction-and-ocr.md) first. | Search representative text and check values, page order and OCR quality. |
| Redacted delivery PDF | Orient and OCR scans if needed. Create redactions, review, then apply on the reviewed copy. Add an approved watermark or optimization before any separate signing step. | Check removal, not merely annotation presence. Never release a preview as redacted. |
| HTML report to archive | Supply HTML and assets, select PDF/A output in the same Build where supported. | Check fonts and pagination; validate the recipient's exact profile. |
| Existing PDF to accessible output | Start from the cleanest source. Preserve existing tags. For new tagging or validation use `remediate-pdf`; see [PDF/UA guidance](compliance-and-optimization.md#pdfua-accessibility). | Validate the delivered version and perform human review. |
| Filled, signed form | Import field values into the correct version. Check them. Flatten only if approved. Sign in a separate `/sign` request. | Verify field appearances, intended editability and signature integrity. |
| Web delivery | Finish edits, optionally compress, linearize the unsigned output and serve through a byte-range-capable path. | Compare size and quality, check linearization and actual range responses. |
| Packet for signature | Select ranges and rotate affected parts, assemble, then apply shared marks and final optimization. Review the packet before signing. | Confirm no missing or duplicated pages and no post-signing mutations. |

## Temporary Python workflow for one-off work

For an application implement an ordinary backend module instead. For an approved throwaway
file job, use direct Build when simpler. If using the bundled builder template:

1. Set `SKILL_DIR` to the absolute, trusted installed skill directory and `WORK` to a new
   private temporary directory outside it. Use [the isolated 3.1.0 runtime](../SKILL.md#run-a-one-shot-task)
   only if permitted. Copy `assets/templates/custom-workflow-template.py` to `$WORK/job.py`.
   Never add a generated pipeline under `scripts/`.
2. The template's relative lookup breaks when moved. **In the disposable copy only**, replace
   its `sys.path.insert(...)` line with these lines before the `lib.common` import. Supply the
   trusted path from the invoking process, never from uploaded data:

```python
import os
sys.path.insert(0, str(Path(os.environ["SKILL_DIR"]).resolve(strict=True) / "scripts"))
```

3. Replace the sample OCR and watermark actions with exactly the requested operations. Choose
   part-local versus assembled scope deliberately. `write_workflow_output` expects binary output;
   don't use it for text or structured JSON. Check imports without processing a file:

```bash
SKILL_DIR="$SKILL_DIR" uv run --no-project --with 'nutrient-dws==3.1.0' python -B "$WORK/job.py" --help
```

4. Mock the request and verify action order before live use. Only with data and spend approval,
   replace `--help` with the customized arguments, e.g. `--input "$PDF" --out "$NEW_PDF"`.
   Keep the output outside the disposable directory. Inspect the result, report its path and
   remove only task-owned temporary files unless the user wants the script retained.
