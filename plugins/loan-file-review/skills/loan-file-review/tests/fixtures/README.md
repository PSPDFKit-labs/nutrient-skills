# Test fixtures

- `loan-file.pdf`: a fictional three-page loan file (pay stub, bank statement, appraisal
  summary). Every person, employer, institution, and property in it is made up.
- `manifest.json`, `split-loan-file.json`, `classify-loan-file-pN-N.json`,
  `extract-loan-file-pN-N.json`: real Data Extraction API responses for that file, saved by the
  script itself with `usage` and request ids removed.
- `extract-appraisal-misread-checkbox.json`: an earlier real `auto`-mode response, from an older
  schema, that read the "subject to completion" checkbox as "as is" with groundedness 0.995. Kept
  as the case for routing checkboxes to a person.

To regenerate after changing a schema or label (needs a Data Extraction key):

```bash
uv run scripts/review_loan_file.py --input "$PWD/tests/fixtures/loan-file.pdf" \
  --out /tmp/loan-review.json --overwrite --save-responses "$PWD/tests/fixtures"
```

Never save responses for real borrower documents here.
