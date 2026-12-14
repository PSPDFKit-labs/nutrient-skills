# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, UserError, run
from lib.processor import build


def main() -> None:
    parser = Parser(description="Add a text watermark to a document.")
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input document."
    )
    parser.add_argument("--text", required=True, help="Watermark text.")
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument("--opacity", type=float, help="Watermark opacity (0.0–1.0).")
    parser.add_argument(
        "--font-size", dest="font_size", type=int, help="Font size in points."
    )
    parser.add_argument(
        "--rotation", type=int, help="Rotation angle in degrees (integer)."
    )
    args = parser.parse_args()

    if not args.text.strip() or (
        args.opacity is not None and not 0 <= args.opacity <= 1
    ):
        raise UserError("Supply watermark text and an opacity between 0 and 1.")
    if args.font_size is not None and args.font_size < 1:
        raise UserError("Font size must be positive.")
    action = {"type": "watermark", "text": args.text, "width": "100%", "height": "100%"}
    for key, value in (
        ("opacity", args.opacity),
        ("fontSize", args.font_size),
        ("rotation", args.rotation),
    ):
        if value is not None:
            action[key] = value
    build([{"file": args.input}], args.out, actions=[action])


if __name__ == "__main__":
    run(main)
