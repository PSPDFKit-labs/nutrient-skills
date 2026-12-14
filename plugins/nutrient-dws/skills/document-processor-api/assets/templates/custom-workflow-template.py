# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///
"""Copy to a private directory. Set SKILL_DIR to the trusted installed skill root."""

import os
import sys
from pathlib import Path

root = (
    Path(os.environ["SKILL_DIR"])
    if os.getenv("SKILL_DIR")
    else Path(__file__).resolve().parent.parent.parent
)
if not root.is_absolute() or not (root / "scripts/lib/processor.py").is_file():
    sys.exit(
        "Set SKILL_DIR to the absolute path of the installed document-processor-api skill."
    )
sys.path.insert(0, str(root / "scripts"))

from lib.common import Parser, run
from lib.processor import build


def main() -> None:
    parser = Parser(description="Run one customized Processor Build.")
    parser.add_argument(
        "--input", required=True, help="Local path or approved HTTPS URL."
    )
    parser.add_argument("--out", required=True, help="New output path.")
    args = parser.parse_args()

    # Replace these examples in the copy. A part action affects its input only;
    # top-level actions run on the assembled document. Each operation can be billed.
    parts = [{"file": args.input, "actions": [{"type": "ocr", "language": "english"}]}]
    actions = [
        {
            "type": "watermark",
            "text": "DRAFT",
            "width": "90%",
            "height": "50%",
            "opacity": 0.55,
            "rotation": 45,
            "fontSize": 64,
        }
    ]
    build(parts, args.out, actions=actions)


if __name__ == "__main__":
    run(main)
