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

A `score` is a probability-weighted index, not necessarily an integer. If the app needs a bucket,
choose how to map it to the zero-based `legend` deliberately. `score` confidence and `choice`
confidence aren't interchangeable. If the task is simply “which label fits best?”, use `choice`;
add a threshold only when deciding whether to act. Set thresholds using labeled evaluation data
rather than assuming `0.5` is correct, and send uncertain cases to review. Keep deterministic
business rules deterministic; use the model when the judgment depends on interpreting content.

## Pick a model

- **`nutrient-document-decision-v2`** is recommended in the [Decision API guide](https://www.nutrient.io/guides/dws-ai-gateway/system-one/) where available.
  It supports v1 requests and adds named images via `assets`, image areas (`boxes`), and text
  spans (`spans`). Use the guide for the new question shapes and coordinate system.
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
