import os
import sys
import tempfile
from pathlib import Path
from typing import NoReturn


def resolve_extract_key() -> str:
    """Return the bearer key used by the DWS Data Extraction API."""
    extract_api_key = os.environ.get("NUTRIENT_EXTRACT_API_KEY")
    if extract_api_key is not None:
        if extract_api_key == "":
            raise RuntimeError(
                "NUTRIENT_EXTRACT_API_KEY is set but empty. Export a non-empty "
                "DWS Extract API key before running this skill's scripts."
            )
        return extract_api_key

    fallback_key = os.environ.get("NUTRIENT_API_KEY")
    if fallback_key:
        return fallback_key

    raise RuntimeError(
        "NUTRIENT_EXTRACT_API_KEY is not set. DWS Extract requires its own "
        "API key (separate from the DWS Processor key). Export it before "
        "running this skill's scripts."
    )


def create_client(httpx_client=None):
    """Use the Extraction key as the SDK 5 bearer. Never replay a billable Parse."""
    key = resolve_extract_key()
    from nutrient_dws import NutrientClient

    return NutrientClient(api_key=key, httpx_client=httpx_client, max_retries=0)


def parse_document(path: Path, *, mode: str, output_format: str) -> dict:
    """Submit one local document and preserve the original API field names for RAG."""
    import httpx
    from nutrient_dws import ParseExtractionRequestInstructions
    from nutrient_dws.core import ApiError, ParsingError

    if mode == "text" and output_format != "markdown":
        raise ValueError("Text mode requires --output-format markdown.")
    if not path.is_file() or not path.stat().st_size:
        raise ValueError("Parse requires a nonempty local file.")
    instructions = ParseExtractionRequestInstructions(mode=mode, output={"format": output_format})
    with httpx.Client(timeout=660, follow_redirects=False) as http, path.open("rb") as source:
        client = create_client(http)
        try:
            result = client.extraction.with_raw_response.parse(
                file=source, instructions=instructions
            )
            # Keep the complete wire envelope (including optional fields and explicit nulls).
            data = result.response.json()
        except ApiError as exc:
            raise RuntimeError(
                f"Parse failed (HTTP {exc.status_code}). Check usage before retrying."
            ) from None
        except httpx.HTTPError:
            raise RuntimeError(
                "Parse transport failed. Processing may have occurred; do not retry automatically."
            ) from None
        except (ParsingError, ValueError):
            # SDK validation errors can contain the document or upstream response.
            raise RuntimeError("Invalid Parse response. Check usage before retrying.") from None

    media = result.headers.get("content-type", "").partition(";")[0].strip().lower()
    if result.status_code != 200 or media != "application/json" or data.get("status") != 200:
        raise RuntimeError("Expected a completed JSON Parse response. Check usage before retrying.")
    output = data.get("output") or {}
    field, expected = ("elements", list) if output_format == "spatial" else ("markdown", str)
    if not isinstance(output.get(field), expected):
        raise TypeError(f"Parse response lacks output.{field}. Check usage before retrying.")
    return data


def prepare_parse_output(path: Path) -> None:
    """Reject unsafe destinations before submitting a billable request."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.exists() or not os.access(path.parent, os.W_OK):
        raise ValueError("Choose a new, writable --out path distinct from the input.")


def write_parse_output(path: Path, text: str) -> None:
    """Publish sensitive Parse or JSONL results from a private temporary file."""
    fd, staged = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.link(staged, path)  # Do not replace a destination created during processing.
    finally:
        os.unlink(staged)


def redact(text: str, key) -> str:
    """Replace every occurrence of a bearer key in text."""
    if key and key in text:
        return text.replace(key, "[REDACTED]")
    return text


def assert_local_file(value: str, arg: str) -> str:
    """Raise if value looks like a URL; otherwise return the path."""
    v = str(value).strip()
    if v.startswith(("http://", "https://")):
        raise ValueError(f"--{arg} must be a local file path for this operation.")
    return v


def handle_error(e: Exception) -> NoReturn:
    """Print the error message and exit with code 1."""
    print(str(e), file=sys.stderr)
    sys.exit(1)
