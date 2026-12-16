# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, fix_negative_args, run
from lib.pages import split


def main() -> None:
    parser = Parser(
        description="Split one PDF into multiple PDFs by page ranges.",
        epilog="Example: uv run scripts/split.py --input report.pdf --ranges 0:2,3:5,-2:-1 --out-dir out --prefix section",
    )
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input PDF."
    )
    parser.add_argument(
        "--ranges",
        required=True,
        help="Comma-separated inclusive ranges; one request each, in order.",
    )
    parser.add_argument(
        "--out-dir", dest="out_dir", required=True, help="Output directory."
    )
    parser.add_argument(
        "--prefix",
        default="split",
        help="Filename prefix for output files (default: split).",
    )
    parser.add_argument(
        "--page-count", type=int, help="Known page count for a remote PDF."
    )
    args = parser.parse_args(fix_negative_args())

    split(args)


if __name__ == "__main__":
    run(main)
