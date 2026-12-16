# Lending guardrails

Wording to use when describing this skill's output to a user or in anything the user publishes.

| Instead of | Say |
| --- | --- |
| Accurate, verified, correct | Each value is shown with the page and position it came from |
| Income verified, employment verified, deposit verified | Values a reviewer can confirm against the source. Not a verification of employment (VOE) or of deposit (VOD) |
| Automated underwriting, decisions | Document review support for a person who decides |
| Compliant, examiner-ready, defensible | A record of which values were checked and where they came from |
| Mismatch, discrepancy, red flag | Differs: a prompt for a person to look, often a timing, formatting, or split-deposit difference |
| Flood zone determination | The appraiser's answer to the FEMA special flood hazard area question |
| Fraud or tamper detection | (not claimed; this skill doesn't do it) |

- Don't give accuracy percentages, time saved, or cost savings.
- Don't say documents never leave the institution: Data Extraction is a hosted API, and extract
  may run some AI inference in the US.
- A name difference must never count against a borrower. Names differ for many legitimate
  reasons (middle names, order, hyphenation, transliteration, co-borrowers); the skill reports
  them for a person to check, not as a negative signal.
- Lenders may treat the skill as a model or tool under their model-risk program. The report's
  sources, groundedness, parse mode, and run-to-run variation support that validation.
- Checkbox and yes/no fields always go to a person: extraction can misread them with a high
  groundedness score, and results can vary between runs.
