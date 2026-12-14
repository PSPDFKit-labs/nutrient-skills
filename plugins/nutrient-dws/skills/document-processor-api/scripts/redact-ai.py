# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, UserError, fix_negative_args, parse_page_range, run
from lib.processor import redact


def main() -> None:
    parser = Parser(
        description="Create AI redactions and optionally apply them.",
        epilog='Example: uv run scripts/redact-ai.py --input policy.pdf --criteria "Remove all emails" --mode stage --out redacted.pdf',
    )
    parser.add_argument("--input", required=True, help="Local PDF path.")
    parser.add_argument(
        "--criteria", required=True, help="Natural-language redaction criteria."
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument(
        "--mode",
        default="stage",
        choices=["stage", "apply"],
        help="Redaction mode: stage (default) or apply.",
    )
    parser.add_argument(
        "--pages", type=parse_page_range, help="Nonnegative inclusive start:end range."
    )
    args = parser.parse_args(fix_negative_args())

    if not args.criteria.strip():
        raise UserError("Supply nonempty redaction criteria.")
    redact(args)


if __name__ == "__main__":
    run(main)
