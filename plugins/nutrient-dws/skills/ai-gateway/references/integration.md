# Integrate AI Gateway into an existing application

Start at the destination: a draft in the existing UI, a decision in the current review queue,
or vectors in the existing index. Trace the entry point, caller permissions, server runtime,
configuration, model or HTTP client, output consumer, and tests. Preserve the app's auth,
storage, middleware, and unrelated flows. Don't create a parallel demo app or add a new runtime
when the host already has a suitable client.

## 1. Choose the contract

- **Generation:** Reuse the server's OpenAI-compatible client if it supports the endpoint and
  features you need. Configure a separate client instance if the app still calls another
  provider; don't globally redirect unrelated requests. Set the [Gateway base URL and key](../SKILL.md#before-a-live-call)
  in server configuration. Use Responses for a new integration where the chosen alias advertises
  it; don't change a working Chat Completions contract just to migrate providers. Test the fields,
  tool calls, or structured output the app actually consumes, not just a greeting.
- **Decisions:** Use `/systemone` over HTTPS or the compatible TypeSafe SDK. Put question wording,
  labels, and thresholds in one reviewable location. Evaluate with labeled examples before
  choosing an action threshold. Use probability or confidence to decide whether to act, not as
  proof that an outcome is correct. See [decision semantics](decisions.md). If the user needs
  supporting words, follow [evidence retrieval and verification](evidence.md) before acting.
- **Embeddings:** Confirm model, dimensions, and vector count before indexing. Query with the same
  model and dimension settings. A model or dimension change requires a compatible reindex plan;
  don't silently mix old and new vectors. Verify retrieval with a query and known relevant item.

Use `GET /models` to confirm that the selected alias advertises the required API and capabilities.
Keep the alias configurable and check it in an approved environment; don't discover models on
every request or silently fall back to another provider or contract.

## 2. Establish the data and credential boundary

- Authorize access to the input and destination before calling. Keep credentials, base URL,
  allowed models, and tool definitions in trusted server configuration, not caller input.
  Preserve existing request protections and validate bounds for prompt or document size,
  concurrency, output tokens where supported, and request time. Limit incoming bytes before
  parsing, not just individual fields afterward. Bound response bytes while reading even when
  the length header is absent or misleading. Use the fixed HTTPS origin;
  don't send the bearer key to a redirected or caller-selected URL.
- Confirm eligible data and token usage before live testing. Test keys still send real requests.
  Use the project's logging policy: record the request ID, endpoint, model, status, and approved
  usage metadata without including keys, prompts, tool arguments, or outputs. See [pricing](https://www.nutrient.io/guides/dws-ai-gateway/pricing.md)
  and [privacy](https://www.nutrient.io/guides/dws-ai-gateway/security-and-privacy.md).
- Treat supplied text, model output, and tool arguments as untrusted. Validate the response before
  using it. If the app executes a function, validate the tool name and arguments against a
  server-owned allowlist and recheck the user's authorization for the action. Don't execute partial
  streamed arguments or treat a model result as permission to act.
- Bound retries and know the existing client's defaults. A lost response or interrupted stream
  doesn't mean no work happened; a retry can generate and bill again. Don't automatically replay
  an ambiguous submission. Recover any validated result separately from the downstream write.
  See [errors and streaming](troubleshooting.md).

## 3. Worked example: route a ticket to an existing queue

An existing ticket worker authorizes and reads a ticket, sends its approved text to the decision
API, then uses its own queue identifiers and duplicate protection to apply a suggestion. The
example returns a suggestion only; it doesn't move a ticket. The worker supplies the key, an
available decision alias, the threshold calibrated for its evaluation data, and its request
deadline from trusted configuration. It bounds text at intake. Do not add a queue or change what
an existing queue means just to fit this example.

```js
const criteria = {
  billing: "A charge, invoice, or payment issue",
  bug: "A product defect or unexpected product behavior",
  other: "No clear match; send for human review"
};

export async function suggestTicketRoute({ text, apiKey, model, minConfidence, timeoutMs }) {
  if (!apiKey?.trim() || !model?.trim()) throw new Error("Gateway configuration missing");
  if (!Number.isFinite(minConfidence) || minConfidence < 0 || minConfidence > 1 ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs < 1) {
    throw new Error("Invalid routing configuration");
  }
  if (typeof text !== "string" || !text.trim()) throw new Error("Missing ticket text");

  const response = await fetch("https://api.nutrient.io/ai/v1/systemone", {
    method: "POST",
    headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model,
      state: text,
      questions: {
        route: { type: "choice", instructions: "Which queue best fits this ticket?", criteria }
      }
    }),
    redirect: "error",
    signal: AbortSignal.timeout(timeoutMs)
  });
  const answer = (await readDecision(response))?.answers?.route;
  const valid = n => Number.isFinite(n) && n >= 0 && n <= 1;
  const labels = Object.keys(criteria);
  const p = answer?.probabilities;
  if (answer?.type !== "choice" || typeof answer.choice !== "string" ||
      !Object.hasOwn(criteria, answer.choice) || !valid(answer.confidence) ||
      !p || typeof p !== "object" || Array.isArray(p) || Object.keys(p).length !== labels.length ||
      !labels.every(k => Object.hasOwn(p, k) && valid(p[k])) ||
      Math.abs(labels.reduce((sum, k) => sum + p[k], 0) - 1) > 0.0001 ||
      labels.some(k => p[k] > p[answer.choice])) {
    throw new Error("Unexpected Gateway decision response");
  }
  const tie = labels.some(k => k !== answer.choice && p[k] === p[answer.choice]);
  if (tie || answer.choice === "other" || answer.confidence < minConfidence) return { kind: "review" };
  return { kind: "route", label: answer.choice };
}

// Illustrative byte budget for this small decision, not a Gateway limit.
async function readDecision(response, maxBytes = 65536) {
  const mime = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
  if (!response.ok || mime !== "application/json" || !response.body) {
    await response.body?.cancel().catch(() => {});
    throw new Error(`Unexpected Gateway response: HTTP ${response.status}`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let bytes = 0, text = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > maxBytes) throw new Error("Decision too large");
      text += decoder.decode(value, { stream: true });
    }
    return JSON.parse(text + decoder.decode());
  } catch {
    await reader.cancel().catch(() => {});
    throw new Error("Invalid or interrupted Gateway decision");
  } finally {
    reader.releaseLock();
  }
}
```

This example uses a **confidence** rule. For a probability rule compare `p[answer.choice]`
to the configured probability cutoff instead. The tolerance on probability mass allows small
rounding differences; don't silently normalize a bad distribution or repair a conflicting label.

Map the returned label to a queue through server-owned configuration. On review, leave the ticket
in the existing review path. On a timeout, invalid answer, or provider error, leave its routing
unchanged and use the worker's existing failure handling. If a valid result could not be written,
recover it rather than submitting the ticket text again. Use the application's approved error
adapter to capture request IDs and status or to make a bounded retry decision; don't expose raw
provider errors to end users.

## 4. Verify and hand off

Record what you expect before testing. For example, “I was charged twice for this month's demo
subscription” should be labeled `billing` and sent to the billing queue only if it meets the
configured threshold; otherwise it should stay in review. Test ambiguity with a separate input.
For generation verify the accepted output shape and content, not exact phrasing. For streaming
verify a terminal event and assembled output, plus interruption without a partial side effect.

Trace each required stage: **answer → validated judgment → verified evidence (if required)
→ local rule → authorized action → delivered result**. Count misses and false actions, including
cases blocked at more than one stage. A workflow that always returns review hasn't demonstrated
its positive path. Bind results to the exact input revision and caller. Ignore late replies after
edits, recompute changed cutoffs locally and recheck eligibility on the server. Keep a validated
decision if later generation fails. Never substitute a partial draft for the completed result.

Choose verification with the user. Local work is a complete option. Mocks show how the code
handles assumed responses, not whether Gateway finds the intended evidence or uses the assumed
offset unit. Before proposing live work, describe the data, endpoints, expected calls, potential
charges and stopping point. Stay within explicit approval; a smoke test doesn't authorize a sweep.

| Evidence | What to exercise |
| --- | --- |
| Local, no Gateway calls | Run the host's relevant tests, type checks, and build. Mock the API. Assert path, model, and request shape with a dummy key. Unauthorized input or missing config must send no upstream request. Check the intended destination, low confidence, unknown labels, malformed output, timeouts, and no duplicate updates. |
| Local replay, if available | Use approved, sanitized input/response pairs. Preserve exact offsets when sanitizing. Check the real consumer; this verifies those examples, not current model quality. |
| API only, optional and approved | Use one approved synthetic input and suitable key to isolate the contract. Check the actual response; this does not verify the app. |
| Actual application, separately approved | Use the real entry point once. Verify the destination and permissions: queue or review state, stored or shown output, or retrieved item. Check for duplicate side effects and record what the app actually did. |
| Broader evaluation, only if approved | Compare labeled positives and hard negatives on a development set. Count every variant and repeat against the budget. Reserve unseen cases for confirmation. |

Report the verification mode, coverage, known usage and limits, code locations, configuration
**names**, commands and checks actually run, delivered result versus expectation, and gaps. Without data, credential, or usage permission, finish
local work and mark live checks not run. Don't infer production readiness from a mock or single
successful sample.
