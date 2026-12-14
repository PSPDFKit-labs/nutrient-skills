# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, parse_csv, run
from lib.processor import build


def main() -> None:
    parser = Parser(description="Merge multiple documents into one PDF.")
    parser.add_argument(
        "--inputs",
        required=True,
        help="Comma-separated list of input file paths or URLs (at least 2).",
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    args = parser.parse_args()

    inputs = parse_csv(args.inputs)
    if len(inputs) < 2:
        parser.error("--inputs requires two files")
    build([{"file": source} for source in inputs], args.out)


if __name__ == "__main__":
    run(main)
