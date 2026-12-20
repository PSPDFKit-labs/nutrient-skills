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


def prepare_output(path: Path) -> None:
    """Reject unsafe or unsupported destinations before submitting a billable request."""
    if path.is_symlink():
        raise ValueError("Refusing to follow symlink for --out.")
    if path.is_dir():
        raise ValueError("--out must be a file, not a directory.")
    if path.exists():
        raise ValueError("--out already exists; choose a new path.")
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # A child directory can have different permissions from the actual output parent.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as probe:
            source = Path(probe.name)
        try:
            link = source.with_name(source.name + ".link")
            os.link(source, link)
            link.unlink()  # Only remove a link we successfully created.
        finally:
            source.unlink()
    except (OSError, NotImplementedError, AttributeError):
        raise ValueError("--out requires a writable filesystem with hard links.") from None


def write_output(path: Path, text: str) -> None:
    """Publish private Extract, Parse or JSONL results without replacing another file."""
    fd, staged = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        os.unlink(staged)
        raise
    # The complete result is recoverable even if a concurrent writer claimed the path.
    try:
        os.link(staged, path)
    except (OSError, NotImplementedError, AttributeError):
        raise RuntimeError(
            f"Cannot publish output. Recover the completed file at {staged} instead of retrying."
        ) from None
    # Publication succeeded. A leftover hard link is not a failed paid request.
    try:
        os.unlink(staged)
    except FileNotFoundError:
        pass
    except OSError:
        print(f"Warning: saved {path}; remove the leftover link at {staged}. Do not retry.",
              file=sys.stderr)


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
