# Walkthrough: the whole pipeline without an API key

This walkthrough runs the script on the bundled fictional loan file, using the saved API
responses in `tests/fixtures/`. It makes no API calls and needs no key, so you can see every step
of the integration before you send a real file. Run the commands from this skill's directory.

## 1. Run it

```bash
uv run scripts/review_loan_file.py --input "$PWD/tests/fixtures/loan-file.pdf" \
  --from-responses "$PWD/tests/fixtures" --out /tmp/loan-review.json --overwrite
echo "exit code: $?"
```

The summary lists 3 documents, 50 fields, 18 to check by hand and no cross-document
differences, and the exit code is `0`. The first document starts like this:

```text
- pay_stub (page 1, type score 0.86, next: other 0.80)
    no flag employee_name (p.1)
```

## 2. Follow one field: net pay on the pay stub

**Split.** `split-loan-file.json` puts page 1 in its own document.

**Classify.** `classify-loan-file-p1-1.json` scores every label. `pay_stub` wins with 0.86, and
the runner-up is `other` at 0.80. The report keeps both:

```bash
jq '.documents[0] | {type, type_score, runner_up, type_margin}' /tmp/loan-review.json
```

```json
{
  "type": "pay_stub",
  "type_score": 0.86161536,
  "runner_up": { "type": "other", "score": 0.80114806 },
  "type_margin": 0.0605
}
```

Each label gets its own score, so the scores don't add up to 1 and `other` can score close behind
the winner. A type below 0.6 is "unclear" and isn't extracted. To have a person confirm the type
when the margin is small, pass `--min-type-margin`. It's off by default: pick the value from
packets that represent your own documents.

**Choose the schema.** The type picks `scripts/schemas/pay_stub.json` (see `DOC_TYPES` in the
script). Change a schema there, not in the script logic.

**Extract.** `extract-loan-file-p1-1.json` returns the value with its citation. The report keeps
the value, its page, its position for highlighting, and the review flag:

```bash
jq '.documents[0].fields.net_pay_current' /tmp/loan-review.json
```

```json
{
  "value": 2939.41,
  "page": 1,
  "regions": [
    { "page": 1, "bbox": { "x": 948.65, "y": 1051.74, "width": 152.33, "height": 41.58 } }
  ],
  "groundedness": 0.9997,
  "flag": null
}
```

(Numbers shortened here.) `flag: null` means no rule flagged the value, not that it's verified.

**Compare with a flagged field.** On the same page, `earnings[1].type` reads "Overtime" with
groundedness 0.02, so its `flag` is `"groundedness 0.02 below 0.9"` and it appears in the
document's `review` list. That list is what a person works through.

**Cross-check.** The same net pay is compared with the bank statement on page 2:

```bash
jq '.cross_checks[] | select(.check == "pay stub net pay vs payroll deposit")' /tmp/loan-review.json
```

```json
{
  "check": "pay stub net pay vs payroll deposit",
  "result": "match",
  "detail": "a payroll deposit has the net pay amount, posted on the pay date",
  "pages": [1, 2]
}
```

## 3. Handle an incomplete result

Make a copy of the responses with a split that returns no documents, and run it again:

```bash
mkdir -p /tmp/loan-incomplete && cp tests/fixtures/*.json /tmp/loan-incomplete/
echo '{"output": {"segments": []}}' > /tmp/loan-incomplete/split-loan-file.json
uv run scripts/review_loan_file.py --input "$PWD/tests/fixtures/loan-file.pdf" \
  --from-responses /tmp/loan-incomplete --out /tmp/loan-incomplete.json --overwrite
echo "exit code: $?"
jq '{incomplete, incomplete_reasons}' /tmp/loan-incomplete.json
```

The exit code is `3` and the summary says `REVIEW INCOMPLETE`. The report still gets
written, with the reasons:

```json
{
  "incomplete": true,
  "incomplete_reasons": [
    "the split failed or was malformed, so the document boundaries are a guess",
    "no document returned extracted values"
  ]
}
```

A caller should branch on the exit code and never treat code 3 as a result:

```python
import json
import subprocess

pdf, report_path = "/abs/loan-file.pdf", "/abs/loan-review.json"
run = subprocess.run(["uv", "run", "scripts/review_loan_file.py", "--input", pdf,
                      "--out", report_path, "--overwrite"])
if run.returncode == 2:
    ...  # cost gate: ask the user, then rerun with --yes
elif run.returncode == 4:
    ...  # api.nutrient.io unreachable: use the connector path in SKILL.md
elif run.returncode in (0, 3):
    report = json.load(open(report_path))
    if report["incomplete"]:
        ...  # show report["incomplete_reasons"]; send the file to a person
    else:
        for doc in report["documents"]:
            for item in doc["review"]:
                ...  # queue item["field"], item["page"], item["reason"] for a person
else:
    ...  # code 1: nothing was processed
```

## Next

To run a real file, set up a key as described in `SKILL.md`, and use fictional or authorized
test documents only.
