# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

from lib.common import Parser, run
from lib.processor import build


def main() -> None:
    parser = Parser(description="Convert a document to another format.")
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input document."
    )
    parser.add_argument(
        "--format",
        type=str.lower,
        choices=(
            "pdf",
            "pdfa",
            "pdfua",
            "docx",
            "xlsx",
            "pptx",
            "png",
            "jpeg",
            "jpg",
            "webp",
            "html",
            "markdown",
        ),
        required=True,
        help="Target format: pdf, pdfa, pdfua, docx, xlsx, pptx, png, jpeg, jpg, webp, html, markdown",
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    args = parser.parse_args()

    fmt = args.format
    if fmt in {"png", "jpeg", "jpg", "webp"}:
        output = {
            "type": "image",
            "format": "jpeg" if fmt == "jpg" else fmt,
            "dpi": 300,
        }
    elif fmt == "html":
        output = {"type": "html", "layout": "page"}
    else:
        output = {"type": fmt}
    build([{"file": args.input}], args.out, output=output)


if __name__ == "__main__":
    run(main)
