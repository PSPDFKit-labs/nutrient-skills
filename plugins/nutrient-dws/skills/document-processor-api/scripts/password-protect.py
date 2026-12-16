# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///

import os

from lib.common import Parser, UserError, parse_csv, run
from lib.processor import build


def main() -> None:
    parser = Parser(description="Protect a PDF with user/owner passwords.")
    parser.add_argument(
        "--input", required=True, help="Path or HTTPS URL to the input PDF."
    )
    parser.add_argument(
        "--user-password",
        dest="user_password",
        help="Prefer NUTRIENT_PDF_USER_PASSWORD to avoid command-line disclosure.",
    )
    parser.add_argument(
        "--owner-password",
        dest="owner_password",
        help="Prefer NUTRIENT_PDF_OWNER_PASSWORD to avoid command-line disclosure.",
    )
    parser.add_argument("--out", required=True, help="Output file path.")
    parser.add_argument("--permissions", help="Comma-separated list of permissions.")
    args = parser.parse_args()

    user = (
        args.user_password
        if args.user_password is not None
        else os.getenv("NUTRIENT_PDF_USER_PASSWORD")
    )
    owner = (
        args.owner_password
        if args.owner_password is not None
        else os.getenv("NUTRIENT_PDF_OWNER_PASSWORD")
    )
    if not user or not owner:
        raise UserError(
            "Set both NUTRIENT_PDF_USER_PASSWORD and NUTRIENT_PDF_OWNER_PASSWORD privately."
        )
    output = {"type": "pdf", "user_password": user, "owner_password": owner}
    if args.permissions is not None:
        permissions = parse_csv(args.permissions)
        allowed = {
            "printing",
            "modification",
            "extract",
            "annotations_and_forms",
            "fill_forms",
            "extract_accessibility",
            "assemble",
            "print_high_quality",
        }
        if not set(permissions) <= allowed:
            raise UserError(
                "Unknown PDF permission. Check PDFUserPermission in the API reference."
            )
        output["user_permissions"] = permissions
    build([{"file": args.input}], args.out, output=output)


if __name__ == "__main__":
    run(main)
