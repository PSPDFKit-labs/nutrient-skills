#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1"]
# ///
"""Parse a document using the Nutrient Data Extraction API (/extraction/parse).

This script is the single primitive for document understanding via /extraction/parse.
One call returns the full structural document model — typed elements with bounding boxes,
confidence scores, and reading order — or a whole-document Markdown string.

Use a key with Data Extraction access in NUTRIENT_EXTRACT_API_KEY, or a global key with
that access in NUTRIENT_API_KEY.

For per-page rates, see https://www.nutrient.io/guides/dws-data-extraction/pricing.md.

Output shapes:
  spatial  (default): response.output.elements — typed elements list
  markdown:           response.output.markdown — whole-document Markdown string

Usage examples:
  # Spatial elements (structure mode) — lowest-cost spatial extraction
  uv run scripts/parse.py --input doc.pdf --out out.json

  # Markdown for RAG / search indexing (text mode — cheapest)
  uv run scripts/parse.py --input doc.pdf --out out.md --output-format markdown --mode text

  # Form / invoice extraction (understand mode — typed elements with confidence)
  uv run scripts/parse.py --input doc.pdf --out out.json --mode understand

  # Deep visual understanding (agentic mode — VLM descriptions on pictures)
  uv run scripts/parse.py --input doc.pdf --out out.json --mode agentic --output-format spatial
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib.common import (
    assert_local_file,
    handle_error,
    parse_document,
    prepare_parse_output,
    write_parse_output,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Parse a document with the Nutrient Data Extraction API and write the result.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Per-page pricing: https://www.nutrient.io/guides/dws-data-extraction/pricing.md

Output shapes:
  spatial  (default): typed element list at output.elements
  markdown:           whole-document Markdown at output.markdown
""",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to the local input document (PDF, image, or Office file).",
    )
    parser.add_argument(
        "--out",
        required=True,
        help="Output file path. Receives the full JSON response for spatial output, "
        "or a .md file for markdown output.",
    )
    parser.add_argument(
        "--mode",
        choices=["text", "structure", "understand", "agentic"],
        default="structure",
        help="Processing mode controlling cost and extraction depth (default: structure).",
    )
    parser.add_argument(
        "--output-format",
        dest="output_format",
        choices=["spatial", "markdown"],
        default="spatial",
        help=(
            "Shape of the output. "
            "spatial: typed elements with bounds (default). "
            "markdown: whole-document Markdown string."
        ),
    )
    args = parser.parse_args()

    # This helper uses the local-file form of the Parse API.
    assert_local_file(args.input, "input")
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    out_path = Path(args.out)
    prepare_parse_output(out_path)

    response = parse_document(input_path, mode=args.mode, output_format=args.output_format)
    text = (
        response["output"]["markdown"]
        if args.output_format == "markdown"
        else json.dumps(response, indent=2, ensure_ascii=False)
    )
    write_parse_output(out_path, text)
    print(f"Wrote {args.out}")

    # Print usage summary so callers can see credit cost without opening the output file
    usage = response.get("usage") or {}
    credits_info = usage.get("data_extraction_credits") or {}
    cost = credits_info.get("cost")
    remaining = credits_info.get("remainingCredits")
    metrics = response.get("metrics", {})
    pages = metrics.get("pagesProcessed", "?")
    if cost is not None:
        remaining_str = f", remaining: {remaining}" if remaining is not None else ""
        print(
            f"Usage: {cost} extraction credits ({pages} page(s) at {args.mode} mode{remaining_str})"
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        handle_error(e)
