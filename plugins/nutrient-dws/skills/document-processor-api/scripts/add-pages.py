# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, UserError, fix_negative_args, run
from lib.pages import insert


def main() -> None:
    parser = Parser(description="Add blank pages to a PDF.")
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input PDF."
    )
    parser.add_argument(
        "--count", required=True, type=int, help="Number of blank pages to add."
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument(
        "--index", type=int, help="Insertion index (0-based; default: end)."
    )
    parser.add_argument(
        "--page-count", type=int, help="Known page count for a remote PDF."
    )
    args = parser.parse_args(fix_negative_args())

    if args.count < 1:
        raise UserError("--count must be a positive integer.")
    insert(args)


if __name__ == "__main__":
    run(main)
