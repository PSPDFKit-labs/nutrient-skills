# Calibrated decisions with System One

Use `POST /ai/v1/systemone` to judge supplied content, not to parse a PDF or extract a schema of
named fields. A request can carry multiple named `questions` evaluated against one shared `state`
(a JSON string, object, or array). Put questions and thresholds in a reviewable place and test
representative examples before building a live workflow.

| Question | Returns | Use for |
| --- | --- | --- |
| `noul` | `noul`, probability from 0 to 1 that the answer is yes | “Does this issue need escalation?” This is not a Boolean. |
| `choice` | `choice`, `confidence`, and `probabilities` keyed by label | Pick a support queue or another allowed label. |
| `score` | `score`, `confidence`, `legend`, and `probabilities` keyed by index | Rate severity or quality on an ordered scale. |
| `boxes` or `spans` | Matches on an image or in the supplied text, with null probability | Find areas or mark text, on Decision v2 only. |

## Decide what the number controls

- **Best label:** read `choice` and check it against the complete `probabilities` map. Show
  a tie as a tie. A suggestion can be useful even when it isn't safe to act on it.
- **Probability cutoff:** compare the original `probabilities[label]` or `noul` to the
  specified cutoff before rounding. For three labels, a distribution of 0.80, 0.12 and 0.08
  gives a top probability of 0.80 but normalized `choice.confidence` of 0.70. The former
  meets an “at least 80% likely” rule. Confidence measures distance above an even split;
  use it only for a confidence rule. Don't reconstruct a distribution from confidence.
- **Ordered rating:** `score` is a probability-weighted index. With levels low, medium, high
  and probabilities 0.1, 0.3, 0.6 the score is 1.5. If a bucket is required, define a rounding
  policy and look up that index in the zero-based `legend`. `score` confidence accounts for
  distance between levels; it isn't interchangeable with `choice` confidence.
- **Supporting words:** [span filters and verification](evidence.md) determine which passages
  are returned and usable. A match score isn't the probability that a claim is true.

## Develop the questions

First drafts often miss ordinary paraphrases. Name the source and ask one concise question per
judgment. Make labels distinct, cover uncertainty and specify what counts as a positive. A short
example can clarify an idiom; a long list of exceptions can obscure the question. Use the model
for interpretation, not for explicit business rules or caller authorization.

Write down expected results for a clear positive, a paraphrase, a negative, a borderline case
and a contradiction. Include both a permitted action and a plausible near miss. With [approved
verification](integration.md#4-verify-and-hand-off), compare the judgment, supporting evidence
and downstream outcome separately. Change **one** of wording, examples, labels or retrieval
filters at a time; keep other questions, inputs and model fixed. Check false positives as well
as misses, then confirm on unseen examples. Preserve user-defined limits. If choosing a new
cutoff is part of the task, evaluate it on labeled data rather than assuming 0.5. If no such
evidence is available, describe the assumption; don't claim calibration.

## Pick a model

- **`nutrient-document-decision-v2`** is recommended in the [Decision API guide](https://www.nutrient.io/guides/dws-ai-gateway/system-one/) where available.
  It supports v1 requests and adds named images via `assets`, image areas (`boxes`), and text
  spans (`spans`). For images, associate each result with its named asset; map normalized
  box edges (0–1,000) to that image's displayed width and height, accounting for cropping or
  rotation. Verify the overlay on the actual image. For text, see [evidence](evidence.md).
- **`nutrient-document-decision`** supports `noul`, `choice`, and `score` over text and embedded
  images. Use `{"type":"image","source":"data:<mime>;base64,<bytes>"}` inside `state` for an image.
- **`nutrient-systemone`** supports the original question types but is text-only. Do not send
  images to it. Choice and score limits vary by model; check the [API reference](https://www.nutrient.io/api/reference/ai-gateway/public/)
  rather than transferring the limits from one alias to another.

Check authenticated `GET /ai/v1/models` for the calling key's model catalog. Choose a model before
submitting. Don't fall back from an image request to a text-only model or resend with another
alias after an uncertain result.

## One-request example

For an approved text smoke test, use a supported alias and this synthetic state. The same
contract works with the TypeSafe SDK (base URL `https://api.nutrient.io/ai`).

```bash
curl --fail-with-body --max-time 30 https://api.nutrient.io/ai/v1/systemone \
  -H "Authorization: Bearer $NUTRIENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "nutrient-document-decision-v2",
    "state": "I was charged twice for my demo subscription this month.",
    "questions": {
      "billing": { "type": "noul", "instructions": "Is this message about billing?" },
      "category": {
        "type": "choice",
        "instructions": "Which support category applies?",
        "criteria": { "billing": "A billing or payment issue", "bug": "A product defect", "question": "A how-to question" }
      }
    }
  }'
```

Expect the `billing` label in `answers.category.choice` for this sample and a numeric probability
in `answers.billing.noul`. Don't expect a particular probability or change the workflow on this
sample alone. For application use, see [integration and verification](integration.md).
