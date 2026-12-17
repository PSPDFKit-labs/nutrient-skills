# Troubleshoot an AI Gateway request

Start at the last confirmed stage. Use the existing request ID, endpoint, alias, timestamp, HTTP
status or terminal stream event, and error code. Don't ask for a key, prompt, or response body in
chat or logs. Never repeat a request just to reconstruct an error. For current limits and error
codes, use the [Gateway errors guide](https://www.nutrient.io/guides/dws-ai-gateway/errors/).

| Stage or symptom | What to check |
| --- | --- |
| Before a request reaches Gateway | Check the backend configuration, missing key, and fixed origin. OpenAI SDKs use `https://api.nutrient.io/ai/v1`; TypeSafe SDKs add `/v1` to `https://api.nutrient.io/ai`. Use an AI Gateway-enabled Nutrient key, not an OpenAI key. |
| `400`, `404`, `413` | Match the configured model's `nutrient.api` and capabilities in authenticated `/models` to the endpoint and payload. Check limits, unsupported features and input types. Test keys restrict `/responses` and `/chat/completions` to text inputs. For images on `/systemone`, check that the selected model supports them. Fix the contract before another attempt. |
| `401`, `403`, `402` | Check secret injection and revocation for `401`; verify Gateway access and key scope for `403`; check allowance or wallet for `402`. Don't retry these blindly or change billing during diagnosis. |
| `429`, transient `502`/`503`, timeout or dropped connection | Inspect the code and `Retry-After`, where present. Reduce concurrency, bound retry attempts with backoff and jitter, and check SDK defaults. An uncertain request may already have run and a retry is a new, potentially billable request. Don't automatically replay once the outcome is uncertain. |
| Streaming starts but doesn't finish | Initial HTTP 200 isn't completion. Handle failure events and missing terminal events, such as an absent `response.completed` for a successful Responses stream. For Chat Completions, check the final response and `[DONE]`. Don't publish partial output as complete, run partial tool arguments, or assume disconnect cancels usage. |
| Response succeeded but the app is wrong | Validate the returned type and shape, tool arguments, decision label or vector dimensions as appropriate. Inspect the app's existing destination and side effects before retrying. Recover a validated result without submitting to Gateway again when possible. |

## HTTP 200, but the workflow doesn't work

Start with an approved existing result or local fixture. Compare the raw answer, validated
result, visible UI and actual action. Don't log the source text or make a paid retry to debug
rendering. Follow [decision semantics](decisions.md) and [span verification](evidence.md).

| Symptom | Inspect locally first | If an experiment is authorized |
| --- | --- | --- |
| Wrong judgment | Source scope, labels, original probabilities versus rounded display or confidence | Vary one question at a time against labeled positives, negatives and paraphrases. |
| Strong judgment, empty `spans`, low `p_null` | Was the target present? Match confidence is filtered independently of no-match probability. | Compare the match `threshold` alone, then wording and optional labels separately. Check false matches. |
| High `p_null`, empty list | Check null suppression and whether any quote is warranted. `guess` is not proof. | Compare a clear positive with a genuine absence. Lowering `null_threshold` suppresses more, not less. |
| Match returned but not shown | Replay the exact field, label, revision, offsets and text. Check Unicode units and whether local validation assumes different filters. | No new inference needed to debug a captured mismatch. |
| Accurate quote, wrong meaning | Check surrounding context, who said it, conditions and later corrections. Hold on conflict. | Include a hard negative with the same words but different meaning. |
| All examples go to review | Count losses at each stage, including overlapping reasons. Check that the enabled action reaches its destination. | Verify a representative positive alongside a near miss. Don't loosen a business rule to produce a success. |

For a model change in a retrieval pipeline, check model and dimensions on both indexing and
querying before diagnosing ranking quality.

Report what failed, what was checked, and whether a further call would send data or incur charges.
Escalate with request ID, timestamp, endpoint, model, status, and error code; keep credentials and
customer content out of the report.
