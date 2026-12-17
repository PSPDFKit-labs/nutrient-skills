---
name: ai-gateway
description: >-
  Use Nutrient AI Gateway to generate or summarize text, call functions, create embeddings,
  or make calibrated decisions with System One: classify a message, flag for review, rate
  severity, or highlight wording behind a decision. Use for a one-off API request, integrating
  the Gateway into an existing app or worker, or diagnosing requests, model routing, and
  streaming. Covers the OpenAI-compatible Responses, Chat Completions, and Embeddings APIs
  and the TypeSafe-compatible decision API (noul, choice, score, boxes, and spans).
license: MIT
metadata:
  author: nutrient-sdk
  version: "1.2"
  homepage: "https://www.nutrient.io/api/"
  repository: "https://github.com/PSPDFKit-labs/nutrient-skills"
  compatibility: "Server-side HTTPS or a compatible SDK in the existing stack. Live requests require authorized AI Gateway credentials. No bundled runtime."
  short-description: "Generate text, embed content, and integrate calibrated decisions with Nutrient AI Gateway"
---

# Nutrient AI Gateway

Start with what the user wants delivered. A test reply and a request wired into a production
worker are different jobs, even when both use `/responses`.

- **Try one request:** Choose the operation, use approved sample input, check the result, and
  stop. Do not scaffold an app or run the other examples.
- **Build or explain an integration:** Follow the [integration guide](references/integration.md)
  in the existing stack. For a walkthrough, explain where the pieces belong without editing or
  making calls. For implementation, verify what the app does with the result, not just the API call.
- **Diagnose a problem:** Start with the [last confirmed stage](references/troubleshooting.md)
  and the existing status, request ID, or stream events. Don't resubmit just to see what happened.

## Choose the operation

Paths below are relative to `https://api.nutrient.io/ai/v1`.

| Desired result | Use |
| --- | --- |
| Generate, summarize, draft, or call functions | `POST /responses` for new generation work when the model supports it. Keep `/chat/completions` for an existing compatible integration or an alias that requires it. |
| Embed text for similarity or retrieval | `POST /embeddings` with an embedding alias, such as `nutrient-embedding`. Use the same model and dimensions for indexing and querying. |
| Judge supplied text or image content: yes/no, label, score, or route for review | `POST /systemone` with a decision model. See [question formats and model differences](references/decisions.md). |
| Show the words supporting a judgment on supplied text | Use Decision v2 `spans`. Follow [finding and checking evidence](references/evidence.md) for request filters, source offsets and conflicting statements. |
| Extract named fields or line items with citations, parse a document, classify document types, or find document boundaries | Use the sibling `document-extraction-api` skill. A Gateway judgment about supplied content isn't schema-based extraction or document intake. |
| Prepare cited chunks from a document for retrieval | Use `grounded-rag-ingestion` for chunking and source metadata, then embed the resulting text with Gateway if requested. |

Use authenticated `GET /models` when choosing or debugging an alias. Check the advertised API
and limits rather than guessing from the model name. The OpenAI-shaped `data` list includes
models for generation and embeddings; the TypeSafe-shaped `models` list contains decision models.
Read `nutrient.api` on each model card. Example aliases are not a substitute for discovery.

For decisions, test the question as well as the code. A good classification can come back with
no usable evidence. If the intended action never becomes available, [find the stage that blocked it](references/troubleshooting.md)
instead of relaxing the user's rules.

## Before a live call

- Default to local verification unless live use is authorized. Mocks test your handling of the
  answers you supply, not which answers Gateway returns. Replay approved sanitized examples
  locally when available. A key is not consent; approval for a smoke test is not approval for
  a tuning run. See [verification options](references/integration.md#4-verify-and-hand-off).
- Use a [key with AI Gateway access](https://dashboard.nutrient.io/ai-gateway/api_keys/).
  Keep it in the server's existing secret store or environment. `NUTRIENT_API_KEY` is the
  example variable, not a required name. Don't ask for a key in chat or expose it in browser or
  mobile code, source, logs, or diagnostics. An OpenAI provider key is not a Gateway credential.
- Confirm the input, permission to send it, and authorized usage before calling the service.
  Live requests are [billed in USD based on token usage](https://www.nutrient.io/guides/dws-ai-gateway/pricing.md).
  Where enabled, test keys make real provider requests without charging the customer.
  They accept only text inputs on `/responses` and `/chat/completions`. On `/systemone`,
  test keys can send images if the selected model supports them.
  Use synthetic input and review [data handling](https://www.nutrient.io/guides/dws-ai-gateway/security-and-privacy.md)
  before sending confidential data. Without permission, stay local and say what wasn't run.
- Use the existing OpenAI-compatible SDK or trusted server HTTP client. For OpenAI SDKs set the
  base URL to `https://api.nutrient.io/ai/v1`; the TypeSafe SDK adds `/v1` itself, so its base URL
  is `https://api.nutrient.io/ai`. Neither path requires MCP or a new Nutrient SDK dependency.

## Make one test request

Use this synthetic text for a requested generation smoke test. Set the key privately in the
process environment and choose a supported generation alias. The timeout is for this small check,
not the Gateway's request limit.

```bash
curl --fail-with-body --max-time 30 https://api.nutrient.io/ai/v1/responses \
  -H "Authorization: Bearer $NUTRIENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"nutrient-s","input":"Summarize in one sentence: The demo report is due on Monday. Notify the team if the deadline slips."}'
```

Check that the reply preserves the Monday deadline and notification condition; wording can vary.
For a decision, check the expected label or probability shape against the sample; for embeddings,
check the vector count, finite values, and dimensions expected by the consumer. Report the result
and what was checked, not just the HTTP status. See the [JavaScript and Python quickstart](https://www.nutrient.io/guides/dws-ai-gateway/getting-started/)
and the [API reference](https://www.nutrient.io/api/reference/ai-gateway/public/) for the wire contract.
