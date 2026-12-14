# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, UserError, json_options, run
from lib.processor import build


def main() -> None:
    parser = Parser(
        description="Optimize PDF size and quality.",
        epilog="Example: uv run scripts/optimize.py --input large.pdf --out optimized.pdf --options-json '{\"mrcCompression\":true}'",
    )
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input PDF."
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument(
        "--options-json-file",
        dest="options_json_file",
        help="Path to JSON file with optimization options.",
    )
    parser.add_argument(
        "--options-json",
        dest="options_json",
        help="JSON string with optimization options.",
    )
    args = parser.parse_args()

    options = json_options(args.options_json_file, args.options_json)
    from nutrient_dws import OptimizePdf

    if not options:
        options = {"imageOptimizationQuality": 2}
    try:
        validated = OptimizePdf.model_validate(options, strict=True)
    except ValueError:
        raise UserError("Check the types of the PDF optimization options.") from None
    quality = validated.image_optimization_quality
    if validated.model_extra or (quality is not None and not 1 <= quality <= 4):
        raise UserError(
            "Use OptimizePdf fields only; imageOptimizationQuality ranges from 1 to 4."
        )
    build([{"file": args.input}], args.out, output={"type": "pdf", "optimize": options})


if __name__ == "__main__":
    run(main)
