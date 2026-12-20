"""Validate synchronous Processor results before publishing new private files."""

import json
import logging
import os
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

from .common import UserError

# Local CLI budgets, not DWS service limits. Stream binary data to disk, not RAM.
MAX_BINARY = 512 * 1024 * 1024
MAX_TEXT = 32 * 1024 * 1024
OFFICE = {
    "docx": ("wordprocessingml.document", "word/document.xml"),
    "xlsx": ("spreadsheetml.sheet", "xl/workbook.xml"),
    "pptx": ("presentationml.presentation", "ppt/presentation.xml"),
}
IMAGES = {"png": b"\x89PNG\r\n\x1a\n", "jpeg": b"\xff\xd8\xff", "webp": b"RIFF"}
TEXT = {
    "html": {"text/html"},
    "markdown": {"text/markdown", "text/plain", "text/x-markdown"},
    "json-content": {"application/json"},
}


def preflight(*paths: Path) -> None:
    """Check every target, including secondary outputs, before any paid operation."""
    seen = set()
    for path in paths:
        if path.is_symlink() or path.exists() or path.resolve() in seen:
            raise UserError(
                "Choose new, distinct output paths; existing files and symlinks are refused."
            )
        seen.add(path.resolve())
    # Probe each destination volume before billing, including any secondary output.
    for directory in dict.fromkeys(path.parent for path in paths):
        try:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            # A child directory can have different permissions from the output parent.
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as probe:
                source = Path(probe.name)
            try:
                link = source.with_name(source.name + ".link")
                os.link(source, link)
                link.unlink()  # Only remove a link we successfully created.
            finally:
                source.unlink()
        except (OSError, NotImplementedError, AttributeError):
            raise UserError("Output requires a writable filesystem with hard links.") from None


@contextmanager
def staging(target: Path):
    # A same-directory hard link publishes a fully written file without ever replacing
    # an existing name, including a symlink introduced after preflight.
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            staged = Path(tmp.name)
    except OSError:
        raise UserError("Cannot create a private output file.") from None
    try:
        yield staged
    except BaseException:
        # Never offer an incomplete or invalid response for recovery.
        staged.unlink(missing_ok=True)
        raise
    try:
        os.link(staged, target)
    except (OSError, NotImplementedError, AttributeError):
        raise UserError(
            f"Cannot publish output. Recover the completed file at {staged} instead of retrying."
        ) from None
    try:
        staged.unlink(missing_ok=True)
    except OSError:
        print(f"Warning: saved {target}; remove the leftover link at {staged}. Do not retry.",
              file=sys.stderr)
    print(f"Wrote {target}")


def pdf_count(path: Path, *, encrypted: bool = False) -> int | None:
    from pypdf import PdfReader

    # Parser warnings can include arbitrary fragments from the document.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError
            stream.seek(0)
            pdf = PdfReader(stream)
            if pdf.is_encrypted != encrypted:
                raise ValueError
            if encrypted:
                return None  # Do not require decryption credentials to save protected output.
            count = len(pdf.pages)
            if count < 1:
                raise ValueError
            return count
    except Exception:  # noqa: BLE001 - sanitize untrusted exceptions at the CLI boundary
        raise UserError(
            "Expected a readable PDF with the requested encryption state."
        ) from None


def check_media(kind: str, media: str, target: Path) -> None:
    if kind in OFFICE:
        allowed = {"application/vnd.openxmlformats-officedocument." + OFFICE[kind][0]}
    elif kind in IMAGES:
        # The public schema lists application/<format>; accept standard image/* too.
        allowed = (
            {"application/zip"}
            if target.suffix.lower() == ".zip"
            else {f"image/{kind}", f"application/{kind}"}
        )
    elif kind in TEXT:
        allowed = TEXT[kind]
    elif kind in {"pdf", "pdfa", "pdfua"}:
        allowed = {"application/pdf"}
    else:
        raise UserError("Unsupported output format.")
    if media not in allowed:
        raise UserError(
            "Unexpected response type. Check the requested format and image/ZIP destination."
        )


def check_binary(path: Path, kind: str, media: str, encrypted: bool) -> None:
    if kind in OFFICE or media == "application/zip":
        try:
            with zipfile.ZipFile(path) as archive:
                names = {
                    entry.filename for entry in archive.infolist() if not entry.is_dir()
                }
                if kind in OFFICE:
                    if not {"[Content_Types].xml", OFFICE[kind][1]} <= names:
                        raise ValueError
                else:
                    extensions = (".jpg", ".jpeg") if kind == "jpeg" else ("." + kind,)
                    if not names or not all(
                        n.lower().endswith(extensions) for n in names
                    ):
                        raise ValueError
        except (ValueError, zipfile.BadZipFile):
            raise UserError("Unexpected Office package or image archive.") from None
    elif kind in IMAGES:
        with path.open("rb") as stream:
            header = stream.read(12)
        if not header.startswith(IMAGES[kind]) or (
            kind == "webp" and header[8:12] != b"WEBP"
        ):
            raise UserError("Invalid image signature.")
    else:
        pdf_count(path, encrypted=encrypted)


def check_text(path: Path, kind: str, fields: set[str]) -> list[dict]:
    from nutrient_dws import BuildResponseJsonContents

    try:
        text = path.read_text(encoding="utf-8-sig")
        if not text.strip() or "\0" in text:
            raise ValueError
        if kind != "json-content":
            return []
        payload = json.loads(text)
        BuildResponseJsonContents.model_validate(payload, strict=True)
        pages = payload.get("pages")
        if not pages:
            raise ValueError
        seen = set()
        for page in pages:
            index = page.get("pageIndex")
            if index is None or index < 0 or index in seen:
                raise ValueError
            seen.add(index)
            if any(page.get(field) is None for field in fields):
                raise ValueError
        return pages
    except (TypeError, ValueError):
        raise UserError("Invalid text or JSON content response.") from None


def save(
    response,
    path: Path,
    *,
    kind: str,
    encrypted=False,
    plain: Path | None = None,
    fields=(),
):
    media = response.headers.get("content-type", "").partition(";")[0].strip().lower()
    check_media(kind, media, path)
    limit = MAX_TEXT if kind in TEXT else MAX_BINARY
    with staging(path) as staged:
        size = 0
        with staged.open("wb") as stream:
            for chunk in response.data:
                size += len(chunk)
                if size > limit:
                    raise UserError("Response exceeded the local output limit.")
                stream.write(chunk)
        if not size:
            raise UserError("Empty Processor result.")
        if kind in TEXT:
            pages = check_text(staged, kind, set(fields))
        else:
            check_binary(staged, kind, media, encrypted)
    # Publish the primary JSON first so a sidecar failure never loses the paid result.
    if plain is not None and kind == "json-content":
        with staging(plain) as dest:
            dest.write_text(
                "\n\n".join(p["plainText"] for p in pages if p.get("plainText")),
                encoding="utf-8",
            )
