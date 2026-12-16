# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, fix_negative_args, parse_page_range, run
from lib.processor import extract


def main() -> None:
    parser = Parser(
        description="Extract text from a document as JSON, with optional plain-text export."
    )
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input document."
    )
    parser.add_argument("--out", required=True, help="Output JSON file path.")
    parser.add_argument(
        "--pages", type=parse_page_range, help="Inclusive zero-based start:end range."
    )
    parser.add_argument(
        "--plain-out", dest="plain_out", help="Optional plain-text output file."
    )
    args = parser.parse_args(fix_negative_args())

    extract(args, "plainText")


if __name__ == "__main__":
    run(main)
