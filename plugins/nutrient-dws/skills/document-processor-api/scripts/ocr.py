# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, parse_csv, run
from lib.processor import build


def main() -> None:
    parser = Parser(
        description="Run OCR on a document.",
        epilog="Example: uv run scripts/ocr.py --input scan.pdf --languages english --out scan-ocr.pdf",
    )
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input document."
    )
    parser.add_argument(
        "--languages",
        required=True,
        help="Comma-separated language(s) for OCR (e.g. english,german).",
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    args = parser.parse_args()

    languages = parse_csv(args.languages)
    action = {
        "type": "ocr",
        "language": languages[0] if len(languages) == 1 else languages,
    }
    build([{"file": args.input, "actions": [action]}], args.out)


if __name__ == "__main__":
    run(main)
