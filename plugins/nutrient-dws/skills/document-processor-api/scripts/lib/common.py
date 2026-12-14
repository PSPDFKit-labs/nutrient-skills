"""CLI conventions shared by the standalone Processor scripts."""

import argparse
import json
import re
import sys
from pathlib import Path


class UserError(Exception):
    """Only use for messages safe to display without exposing inputs or credentials."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse can include secret values in an invalid argument or unknown option.
        self.print_usage(sys.stderr)
        if message.startswith("the following arguments are required:"):
            self.exit(2, f"{message}\n")
        self.exit(2, "Invalid arguments. See --help for the expected options.\n")


def run(main):
    try:
        main()
    except UserError as exc:
        sys.exit(f"Error: {exc}")
    except Exception:  # noqa: BLE001 - sanitize untrusted exceptions at the CLI boundary
        # SDK validation errors, provider bodies and paths can all contain secrets.
        sys.exit(
            "Error: Processor failed. Check inputs and saved outputs before retrying."
        )


def parse_page_range(value: str) -> dict:
    """Build ranges are inclusive. Empty bounds default to first and last."""
    if not re.fullmatch(r"(?:-?\d+)?:(?:-?\d+)?", value) or value == ":":
        raise UserError("Expected an inclusive page range such as 0:2 or -2:-1.")
    first, last = value.split(":")
    start, end = int(first or 0), int(last or -1)
    if (start < 0) == (end < 0) and start > end:
        raise UserError("Page range starts after its end.")
    return {"start": start, "end": end}


def parse_csv(value: str) -> list[str]:
    items = [item.strip() for item in value.split(",")]
    if not all(items):
        raise UserError("Expected a comma-separated list without empty entries.")
    return items


def parse_integer_csv(value: str) -> list[int]:
    try:
        return [int(item) for item in parse_csv(value)]
    except ValueError:
        raise UserError("Expected comma-separated integer page indices.") from None


def json_options(path: str | None, inline: str | None) -> dict:
    if path is not None and inline is not None:
        raise UserError("Supply either a JSON file or inline JSON, not both.")
    try:
        text = Path(path).read_text(encoding="utf-8") if path is not None else inline
        value = json.loads(text) if text is not None else {}
        if not isinstance(value, dict):
            raise TypeError
        return value
    except (OSError, TypeError, ValueError):
        raise UserError("Expected a readable JSON object.") from None


def fix_negative_args() -> list[str]:
    """Keep argparse from interpreting negative page selections as flags."""
    result = []
    for arg in sys.argv[1:]:
        if result and result[-1] in ("--pages", "--ranges") and re.match(r"^-\d", arg):
            result[-1] += "=" + arg
        else:
            result.append(arg)
    return result
