"""Translate file-oriented CLI arguments to the synchronous DWS v5 Processor API."""

import ipaddress
import json
import mimetypes
import os
import re
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from .common import UserError
from .output import IMAGES, preflight, save


def remote(source: str) -> bool:
    """Remote handles are fetched by Processor, never by this CLI."""
    if "://" not in source:
        return False
    try:
        url = urlsplit(source)
        host = (url.hostname or "").rstrip(".")
        if (
            url.scheme != "https"
            or not host
            or url.username is not None
            or url.port not in (443, None)
            or host == "localhost"
            or host.endswith(".localhost")
            or any(c.isspace() for c in source)
        ):
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return True
        if not address.is_global:
            raise ValueError
    except ValueError:
        raise UserError(
            "Use a local file or an approved public HTTPS URL without credentials."
        ) from None
    return True


def upload(stack: ExitStack, source: str, name: str):
    if remote(source):
        raise UserError("This operation requires local input files.")
    path = Path(source)
    if not path.is_file() or not path.stat().st_size:
        raise UserError("Input must be an existing, nonempty file.")
    stream = stack.enter_context(path.open("rb"))
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return (name + path.suffix, stream, mime)


def _check_status(response):
    # HTTPX hook runs before the SDK buffers or formats an upstream error body.
    if response.status_code == 200:
        return
    request_id = ""
    body = bytearray()
    for chunk in response.iter_bytes():
        if len(body) + len(chunk) > 8192:
            break
        body.extend(chunk)
    else:
        try:
            obj = json.loads(body)
            error = obj.get("error")
            ident = error.get("requestId") if isinstance(error, dict) else None
            if ident is None:
                ident = obj.get("requestId")
            if isinstance(ident, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", ident):
                request_id = f" (request ID: {ident})"
        except (ValueError, AttributeError):
            pass
    raise UserError(
        f"Processor HTTP {response.status_code}{request_id}. Check the request before retrying."
    )


@contextmanager
def processor():
    import httpx
    from nutrient_dws import NutrientClient
    from pydantic import ValidationError

    key = os.environ.get("NUTRIENT_API_KEY", "").strip()
    if not re.fullmatch(r"[!-~]+", key):
        raise UserError("Set a valid NUTRIENT_API_KEY in the process environment.")
    try:
        with httpx.Client(
            timeout=660,
            follow_redirects=False,
            event_hooks={"response": [_check_status]},
        ) as http:
            client = NutrientClient(api_key=key, httpx_client=http, max_retries=0)
            yield client.processor.with_raw_response
    except httpx.HTTPError:
        raise UserError(
            "Transport failed; processing and billing may have occurred. Do not retry automatically."
        ) from None
    except ValidationError:
        raise UserError(
            "Invalid Processor options. Check field names, types and allowed values."
        ) from None


def build(parts: list[dict], dest: str, *, actions=None, output=None, plain_out=None):
    """Take ordered parts with local paths/HTTPS URLs in `file`, or blank page parts."""
    from nutrient_dws import BuildInstructions

    target = Path(dest)
    plain = Path(plain_out) if plain_out is not None else None
    targets = [target] if plain is None else [target, plain]
    preflight(*targets)
    output = output or {"type": "pdf"}
    kind = output["format"] if output["type"] == "image" else output["type"]
    if kind not in {
        *IMAGES,
        "pdf",
        "pdfa",
        "pdfua",
        "docx",
        "xlsx",
        "pptx",
        "markdown",
        "html",
        "json-content",
    }:
        raise UserError("Unsupported output type.")
    handles = {}
    ordered = []
    for part in parts:
        if "file" not in part:
            ordered.append(part)
            continue
        source = part["file"]
        handle = (
            {"url": source}
            if remote(source)
            else handles.setdefault(source, f"file{len(handles) + 1}")
        )
        ordered.append({**part, "file": handle})
    if not ordered:
        raise UserError("At least one document part is required.")
    if len(handles) > 10:
        raise UserError(
            "The SDK supports ten distinct local files per Build. Use the direct API for larger packets."
        )
    with processor() as api, ExitStack() as stack:
        instructions = BuildInstructions(
            parts=ordered, output=output, **({"actions": actions} if actions else {})
        )
        if handles:
            files = {name: upload(stack, src, name) for src, name in handles.items()}
            request = api.build(instructions=instructions, **files)
        else:
            request = api.build_json(
                parts=instructions.parts,
                output=instructions.output,
                **({"actions": instructions.actions} if actions else {}),
            )
        with request as response:
            save(
                response,
                target,
                kind=kind,
                encrypted=bool(output.get("user_password")),
                plain=plain,
                fields={key for key, value in output.items() if value is True},
            )


def extract(args, feature: str):
    part = {"file": args.input}
    if args.pages:
        part["pages"] = args.pages
    output = {
        "type": "json-content",
        "plainText": False,
        "tables": False,
        "keyValuePairs": False,
    }
    output[feature] = True
    build([part], args.out, output=output, plain_out=getattr(args, "plain_out", None))


def sign(args, options: dict):
    from nutrient_dws import CreateDigitalSignature

    target = Path(args.out)
    preflight(target)
    with processor() as api, ExitStack() as stack:
        files = {"file": upload(stack, args.input, "document")}
        if args.image:
            files["image"] = upload(stack, args.image, "background")
        if args.graphic_image:
            files["graphic_image"] = upload(stack, args.graphic_image, "signature")
        data = CreateDigitalSignature.model_validate(options, strict=True)
        if data.model_extra:
            raise UserError(
                "Unknown signature option. Check CreateDigitalSignature in the API reference."
            )
        with api.sign(data=data, **files) as response:
            save(response, target, kind="pdf")


def redact(args):
    from nutrient_dws import RedactData

    target = Path(args.out)
    preflight(target)
    document = {"file": "file"}
    if args.pages:
        if min(args.pages.values()) < 0:
            raise UserError(
                "AI redaction requires explicit nonnegative bounds in this helper."
            )
        document["pages"] = args.pages
    with processor() as api, ExitStack() as stack:
        file = upload(stack, args.input, "document")
        data = RedactData(
            documents=[document], criteria=args.criteria, redaction_state=args.mode
        )
        with api.ai_redact(file=file, data=data) as response:
            save(response, target, kind="pdf")
