# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, json_options, run
from lib.processor import sign


def main() -> None:
    parser = Parser(
        description="Digitally sign a PDF.",
        epilog="Note: sign() only supports local file inputs for the main PDF.",
    )
    parser.add_argument("--input", required=True, help="Local path to the input PDF.")
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument(
        "--signature-json-file",
        dest="signature_json_file",
        help="Path to JSON file with signature data.",
    )
    parser.add_argument(
        "--signature-json",
        dest="signature_json",
        help="JSON string with signature data.",
    )
    parser.add_argument("--image", help="Local path to a signature image.")
    parser.add_argument(
        "--graphic-image", dest="graphic_image", help="Local path to a graphic image."
    )
    args = parser.parse_args()

    sign(args, json_options(args.signature_json_file, args.signature_json))


if __name__ == "__main__":
    run(main)
