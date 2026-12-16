# Verify a Processor workflow

## Local checks without an API call

Set `SKILL_DIR` to the absolute directory containing [SKILL.md](../SKILL.md). With Python
3.10+ and uv, check the installed command and its flags:

```bash
uv run "$SKILL_DIR/scripts/merge.py" --help
```

Expect `--inputs` and `--out`. Help checks argument parsing, not SDK dispatch. With cached
dependencies, `uv run --offline` prevents downloads, **not** API calls.

To check overwrite protection, use a temporary directory and an empty API key. Expect the
merge to refuse the existing destination and the final check to print `File unchanged`.
The inputs are placeholders: the helper checks the destination first.

```bash
(
  WORK=$(mktemp -d) || exit 1
  trap 'rm -f "$WORK/keep.txt"; rmdir "$WORK"' EXIT
  printf 'keep me\n' > "$WORK/keep.txt"
  NUTRIENT_API_KEY='' uv run "$SKILL_DIR/scripts/merge.py" \
    --inputs "$WORK/a.pdf,$WORK/b.pdf" --out "$WORK/keep.txt" && exit 1
  grep -qx 'keep me' "$WORK/keep.txt" && echo 'File unchanged'
)
```

For an application, [mock the service in the host project's tests](../references/integration.md#verify-and-hand-off).
Check that a timeout doesn't trigger a second submission and a `200 text/html` response
cannot be delivered as a PDF.

## Check the result of an authorized request

Only with approval for the data, processing and spend, choose **one** [one-shot command](../SKILL.md#run-a-one-shot-task).
Use synthetic files with recognizable page labels and a new private destination. Open the
result independently; a successful exit alone doesn't establish correctness.

| Operation | Expected result |
| --- | --- |
| Merge a one-page cover and a two-page report | Three pages: cover, report page 1, report page 2. |
| Split five pages with `--ranges '0:2,-2:-1' --prefix section` | Two requests. `section-01.pdf` contains pages 1–3 and `section-02.pdf` contains pages 4–5. |
| OCR a scan | A known phrase is searchable on the expected page. |
| Extract text | `pages[].plainText` matches the source; check the optional plain-text file too. |

Record which checks ran. If a request may have completed, keep any saved files and
[reconcile the outcome](../references/troubleshooting.md) before considering another submission.
