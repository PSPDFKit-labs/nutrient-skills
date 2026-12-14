# Security, signing and forms

Process only authorized documents. Keep originals and use restricted working copies. Check
retention terms **before** sending sensitive data: redacting in the cloud still uploads the
unredacted source. See [request basics](request-basics.md) for credentials and Build transport.

## Redaction: detect, review, remove, verify

Use deterministic matches when the target is explicit. Check scanned pages for missing text
and OCR where necessary. These Build instructions **stage** email matches for review:

```json
{"parts":[{"file":"source"}],"actions":[
  {"type":"createRedactions","strategy":"preset","strategyOptions":{"preset":"email-address"}}
]}
```

`SearchPreset` in the [public reference](https://www.nutrient.io/api/reference/public/)
includes `credit-card-number`, `social-security-number`, `email-address`, `date`, `time`,
`url`, `ipv4`, `ipv6`, `mac-address`, `us-zip-code`, `vin`, `north-american-phone-number`
and `international-phone-number`. For a known pattern, replace the creation action with:

```json
{"type":"createRedactions","strategy":"regex","strategyOptions":{"regex":"\\bREF-[0-9]{6}\\b","caseSensitive":true}}
```

**Staged annotations don't remove content.** Review matches and omissions before release. If
permanent application is approved, apply the reviewed annotations to that exact copy with
`{"type":"applyRedactions"}`. For an explicitly approved automatic workflow, this action can
follow `createRedactions` in the same Build. Confirm the scope of any existing redactions first.
Don't substitute flattening or covering text with a rectangle. Inspect the result visually and
check search, copy, extracted text, image content, annotations and metadata for residual data.
Confirm unrelated content survived. Keep uncertain results private.

### Contextual AI redaction

Use `POST /ai/redact` for contextual criteria, not a Build action. For multipart send the PDF
as `file` and the following JSON as `data` (one document, matching field name):

```json
{"documents":[{"file":"file"}],"criteria":"Personal names in the interview notes","redaction_state":"stage"}
```

`redact-ai.py` uses a local PDF with the [helper runtime](../SKILL.md#run-a-one-shot-task).
It defaults to `--mode stage`; `apply` is permanent removal in the output, not preview. Avoid
sensitive values in CLI arguments. The helper requires nonnegative bounds when selecting pages: the `RedactData`
schema treats `end: -1` as the **penultimate** page, unlike Build. Test keys return placeholder
output, not evidence that AI detected or removed anything. Never rely solely on detection.

## Watermarks

Apply a top-level action to mark the whole assembled packet, or a part action for one input.
Set width and height in points or percentages. Examples of individual Build actions:

```json
{"type":"watermark","text":"DRAFT","width":"80%","height":"40%","fontSize":72,"fontColor":"#992222","opacity":0.55,"rotation":35}
```

```json
{"type":"watermark","image":"logo","width":"25%","height":"20%","opacity":0.6}
```

For the second example upload the image under `logo`. For simple text use `watermark-text.py`
with `--text`, optionally `--opacity`, `--font-size` and `--rotation`. Inspect each rendered
page at normal page-fit, especially mixed photo and text pages. A large box or extractable
stamp doesn't guarantee legibility. A provider evaluation mark isn't the requested stamp.

## Fill existing form fields

Inspect actual field names, types and option export values, not just visible labels. Upload the
source PDF under `form` and this separate **Instant JSON file** under `values`:

```json
{"format":"https://pspdfkit.com/instant-json/v1","formFieldValues":[
  {"v":1,"type":"pspdfkit/form-field-value","name":"firstName","value":"Sam"}
]}
```

Use these Build instructions with those two multipart fields:

```json
{"parts":[{"file":"form"}],"actions":[{"type":"applyInstantJson","file":"values"}]}
```

For checkbox or radio fields use the real export value, or `"Off"`, not a guessed boolean.
Check displayed values and editability. Add `flatten` only after confirming the user needs a
noninteractive copy. See [form filling](https://www.nutrient.io/guides/dws-processor/tools-and-api/pdf-form-filling-api.md).

## Passwords and signatures

- **Open an encrypted PDF:** provide the input `password` on its Build file part. Protected
  Office inputs aren't supported. Don't conflate this with output encryption.
- **Protect output:** set `user_password`, `owner_password` and appropriate `user_permissions`
  on PDF `output` from a private runtime source. For `password-protect.py`, inject
  `NUTRIENT_PDF_USER_PASSWORD` and `NUTRIENT_PDF_OWNER_PASSWORD` into that process privately.
  The legacy flags take precedence but expose values in argv. Never log the instructions. Test the
  intended access and restrictions on the new copy. Permissions alone aren't a confidentiality guarantee.
- **Digitally sign:** finish all content mutations first. Confirm authorization, certificate
  requirements and appearance. [POST /sign](https://www.nutrient.io/guides/dws-processor/tools-and-api/pdf-digital-signature-api.md)
  uses multipart PDF `file` and required JSON `data` (`{}` for the default invisible signature,
  no flattening). Optional `image` is a background, `graphicImage` the signature graphic. The
  documented service creates a managed CAdES B-LT signature, not an arbitrary signer identity.
  `sign.py` accepts a local main PDF and optional `--signature-json-file` for parameters.
  Verify the signature, certificate trust, expected signer and integrity of the final bytes
  independently. A visible graphic isn't proof of signing or legal sufficiency.
