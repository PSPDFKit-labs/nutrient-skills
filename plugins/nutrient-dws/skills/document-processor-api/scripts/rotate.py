# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, fix_negative_args, parse_page_range, run
from lib.pages import rotate


def main() -> None:
    parser = Parser(description="Rotate pages in a PDF.")
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input PDF."
    )
    parser.add_argument(
        "--angle",
        required=True,
        type=int,
        choices=[90, 180, 270],
        help="Rotation angle in degrees (90, 180, or 270).",
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument(
        "--pages", type=parse_page_range, help="Inclusive zero-based start:end range."
    )
    parser.add_argument(
        "--page-count", type=int, help="Known page count for a remote PDF."
    )
    args = parser.parse_args(fix_negative_args())

    rotate(args)


if __name__ == "__main__":
    run(main)
