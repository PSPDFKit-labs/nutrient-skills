# Compliance and optimization

Choose the required profile and final delivery format before processing. Preserve an editable
source. Use [Build instructions](request-basics.md#build-transport) for the examples below.
Conversion is not proof of conformance.

## PDF/A archival output

For an explicit archive profile, specify it rather than relying on a conversion default:

```json
{"parts":[{"file":"document"}],
 "output":{"type":"pdfa","conformance":"pdfa-2a","vectorization":true,"rasterization":true}}
```

The [PDF/A guide](https://www.nutrient.io/guides/dws-processor/tools-and-api/pdf-to-pdfa-api.md)
and `PDFAOutput` in the [reference](https://www.nutrient.io/api/reference/public/) describe
`pdfa-1a`, `pdfa-1b`, `pdfa-2a`, `pdfa-2b`, `pdfa-2u`, `pdfa-3a`, `pdfa-3b`, `pdfa-3u`,
`pdfa-4`, `pdfa-4e` and `pdfa-4f`. Choose the profile the recipient requires. The helper's
`--format pdfa` doesn't select a specific level.

Check the rendered pages, retained text, fonts and attachments. Vectorization or rasterization
can change text accessibility. If additional processing is needed, regenerate from the best
source and validate again. Don't promise both PDF/A and password encryption on the same file;
discuss separate archive and protected distribution copies. Validate the final delivered bytes
against the requested profile with an appropriate checker such as veraPDF. Record the profile,
version tested and result. If no validator ran, say “converted, not validated.”

## PDF/UA accessibility

For new tagging, repair or PDF/UA-1 checks use **`remediate-pdf`**. Preserve existing tags and
authored alternative text; validate an already-tagged document before considering replacement.
For scans, check OCR coverage. A machine pass doesn't replace human review of meaning and order.

For an existing combined Processor workflow, the [PDF/UA guide](https://www.nutrient.io/guides/dws-processor/tools-and-api/pdfua-api.md)
marks `/processor/pdfua` as deprecated for new integrations. That guide still shows `pdfua` as
a Build output, but the public `BuildOutput` union reviewed here doesn't list it. CLI acceptance
of `--format pdfua` doesn't settle this discrepancy. Confirm support for the specific deployment
before relying on it. Don't silently add tagging calls. With approval, validate the exact
result using Accessibility or the recipient's required checker.

## Compression and web delivery

Use `output.optimize` on the unsigned delivery copy. For linearization alone:

```json
{"parts":[{"file":"document"}],"output":{"type":"pdf","optimize":{"linearize":true}}}
```

For an image-heavy file, evaluate compression separately:

```json
{"parts":[{"file":"document"}],"output":{"type":"pdf","optimize":{"mrcCompression":true,"imageOptimizationQuality":2}}}
```

`optimize.py --options-json '{"linearize":true}'` takes the **inner options** only; use the
[helper runtime](../SKILL.md#run-a-one-shot-task). Check output size, image detail, scanned
text and small print. Don't discard images or change colors just to meet a size target.
Verify linearization independently and test that the delivery server honors byte ranges;
a smaller file alone proves neither. See [PDF optimization](https://www.nutrient.io/guides/dws-processor/tools-and-api/pdf-optimization-api.md).

Complete edits and optimization before signing. Don't mutate a signed artifact to improve
web delivery. If signing is required, verify the signature and any required conformance or
linearization on the **signed** result.
