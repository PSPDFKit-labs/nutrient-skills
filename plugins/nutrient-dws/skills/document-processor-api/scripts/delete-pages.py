# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, fix_negative_args, parse_integer_csv, run
from lib.pages import delete


def main() -> None:
    parser = Parser(
        description="Delete specific pages from a PDF.",
        epilog="Example: uv run scripts/delete-pages.py --input doc.pdf --pages 0,2,-1 --out doc-without-pages.pdf",
    )
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input PDF."
    )
    parser.add_argument(
        "--pages",
        type=parse_integer_csv,
        required=True,
        help="Comma-separated 0-based page indices to delete.",
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument(
        "--page-count", type=int, help="Known page count for a remote PDF."
    )
    args = parser.parse_args(fix_negative_args())

    delete(args)


if __name__ == "__main__":
    run(main)
