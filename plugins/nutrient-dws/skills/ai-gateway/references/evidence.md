# Find and verify supporting words

Use `spans` on `nutrient-document-decision-v2` for a passage in text already supplied by the
caller. A [decision](decisions.md) asks what the text means. A span asks where the evidence is.
Neither verifies the other. When evidence is required, preserve the judgment for review if
there is no usable match. A generated explanation is not a source quotation.

## Ask about the current source

Example body for `POST /ai/v1/systemone`. The old plan informs the comparison but only the
supplier's latest note can confirm a new date. Give the span question a specific `target`;
the default `*` searches all text fields. Use optional `criteria` for distinct kinds of match,
not just because another question has labels.

```json
{
  "model": "nutrient-document-decision-v2",
  "state": { "previousPlan": "Delivery on Wednesday.", "latestNote": "Confirmed: delivery on Friday." },
  "questions": {
    "change": { "type": "choice", "instructions": "Which delivery detail changed?", "criteria": { "date": "Delivery day", "place": "Destination", "other": "Neither or unclear" } },
    "confirmed": { "type": "noul", "instructions": "Does the supplier confirm the new delivery day in the latest note?" },
    "proof": { "type": "spans", "target": "latestNote", "instructions": "Mark the words confirming the new day, e.g. ‘Monday is confirmed’." }
  }
}
```

Illustrative `answers` (not a prediction or a live capture):

```json
{
  "change": { "type": "choice", "choice": "date", "probabilities": { "date": 0.8, "place": 0.12, "other": 0.08 }, "confidence": 0.7 },
  "confirmed": { "type": "noul", "noul": 0.94 },
  "proof": { "type": "spans", "p_null": 0.03, "spans": [
    { "field": "latestNote", "span": [0, 30], "text": "Confirmed: delivery on Friday.", "confidence": 0.72 }
  ] }
}
```

## Diagnose empty evidence before changing the question

The [SpansQuestion contract](https://www.nutrient.io/api/reference/ai-gateway/public/openapi.yml)
has two independent filters. Keep request settings and response checks consistent.

| Setting | Meaning | Effect of lowering it |
| --- | --- | --- |
| `threshold` (default 0.5) | Minimum confidence of an individual span | Admits more candidates, including possible false matches |
| `null_threshold` (default 0.5) | If the probability of **no match** exceeds this value and `min_spans` is zero, matches are suppressed | Suppresses more results |

`min_spans` defaults to zero. A positive minimum can force weak matches; don't use it to
manufacture proof. `max_spans` caps the number returned. `truncated` can mean other candidates
were omitted, not that a verified match is invalid. If completeness matters, require review.

- `{"type":"spans","p_null":0.08,"spans":[]}`: even with a strong yes/no answer, no
  individual span may clear the match filter. This does **not** reveal unseen candidate scores.
  Check source and wording. If approved to evaluate, keep inputs and questions fixed and try
  a lower match threshold alone. Count newly found confirmations **and** false matches on negatives.
- `{"type":"spans","p_null":0.85,"spans":[]}`: check for genuine absence or null suppression.
  A `guess` may contain suppressed candidates. Never promote it to a verified match.

A candidate at 0.36 could pass a 0.30 match filter but not 0.50. These are illustrative values,
not recommended settings. Compare optional labels or a shorter question in separate trials.
Do not change an action cutoff to compensate for missing evidence.

## Bind the quotation to the original text

Validate answer type, finite probabilities in [0, 1], the `spans` array and, for labeled
questions, allowed `label` and numeric `label_confidence`. Match confidence measures the
span; label confidence concerns its category. Neither is the probability of the underlying
claim. Only accept the expected field and source revision. Resolve nested fields through
known application paths, not arbitrary property access. Preserve whitespace, line endings and
Unicode normalization from the submitted field. Map to the rendered version explicitly.

Offsets are field-relative; the end is exclusive. Check the API and SDK's indexing convention
before converting. JavaScript string indices count UTF-16 units; `Array.from` counts code
points. In `📦 Ready`, `Ready` starts at 3 UTF-16 units but 2 code points. Ordinary ASCII
tests cannot distinguish them. Neither unit necessarily counts visible graphemes.

This JavaScript example returns a verified half-open UTF-16 range or `null`. Use a documented
unit when known. When unspecified, accept only one distinct exact match across the supported
interpretations. Bound field length and match count at intake; precompute a shared index map
for many spans. Don't search for the first occurrence of a repeated phrase.

```js
function sourceRange(source, field, item, unit = "unknown") {
  if (typeof source !== "string" || typeof field !== "string" || item?.field !== field ||
      typeof item.text !== "string" || !item.text.trim() ||
      !Array.isArray(item.span) || item.span.length !== 2) return null;
  const [a, b] = item.span;
  if (!Number.isSafeInteger(a) || !Number.isSafeInteger(b) || a < 0 || b <= a || b > source.length) return null;
  const matches = new Map();
  function verify(i, j) {
    const split = k => /[\uD800-\uDBFF]/.test(source.charAt(k - 1)) && /[\uDC00-\uDFFF]/.test(source.charAt(k));
    if (!split(i) && !split(j) && source.slice(i, j) === item.text) matches.set(i, [i, j]);
  }
  if (unit === "utf16" || unit === "unknown") verify(a, b);
  if (unit === "points" || unit === "unknown") {
    const points = Array.from(source);
    if (b <= points.length) verify(points.slice(0, a).join("").length, points.slice(0, b).join("").length);
  }
  return matches.size === 1 ? matches.values().next().value : null;
}
```

## Check meaning before acting

Display the exact match distinctly from context. A correct substring such as “confirmed”
inside “not confirmed” proves only that those characters occur. Check who is speaking, the
scope of the statement and the **whole current source**, not just the matched clause. An old
quotation, a condition, or a later withdrawal can reverse the meaning. Test a genuine later
reconfirmation too. A keyword blacklist alone cannot establish intent. If there is a conflict,
missing context or ambiguous attribution, require review even when the numeric scores pass.
For consequential actions, require the application's own authorization and confirmation.

[Verify the destination](integration.md#4-verify-and-hand-off) and [diagnose unexpected holds](troubleshooting.md).
