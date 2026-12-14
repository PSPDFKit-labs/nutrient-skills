# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, fix_negative_args, parse_integer_csv, run
from lib.pages import section
from lib.processor import build


def main() -> None:
    parser = Parser(
        description="Create a new PDF from specific page indices (supports duplicates/reordering).",
        epilog="Example: uv run scripts/duplicate-pages.py --input doc.pdf --pages 2,0,1,1 --out reordered.pdf",
    )
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input PDF."
    )
    parser.add_argument(
        "--pages",
        type=parse_integer_csv,
        required=True,
        help="Comma-separated 0-based page indices to include.",
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    args = parser.parse_args(fix_negative_args())

    build([section(args.input, i, i) for i in args.pages], args.out)


if __name__ == "__main__":
    run(main)
