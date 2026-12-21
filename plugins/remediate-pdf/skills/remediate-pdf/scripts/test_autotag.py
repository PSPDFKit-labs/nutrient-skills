#!/usr/bin/env python3
"""Unit + CLI error-path tests for autotag.py (no API key or network needed).

Pure-function tests cover input validation, anti-SSRF URL validation, the quota gate, key
redaction, and the build-stats quota note. CLI tests run the script via plain `python3` (error
paths exit before httpx/pypdf import) to confirm fail-fast behavior.

Run: `python3 test_autotag.py`
"""

import asyncio
import base64
import io
import os
import re
import subprocess
import sys
import tempfile
import zlib
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx

sys.path.insert(0, str(Path(__file__).parent))
import autotag as A  # noqa: E402

SCRIPT = Path(__file__).parent / "autotag.py"
FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "sample.pdf"
REAL_BUILD_STATS = (
    '{"output":{"type":"pdfua","format":"pdf","page_count":1,"size_bytes":17728},'
    '"required_license_features":{"pdf_to_pdfua_api":{"units":1}}}'
)


# --- input validation (R6, R9) --------------------------------------------------------------
def test_validate_input_missing():
    try:
        A.validate_input(Path("/nope/missing.pdf"))
        assert False, "expected ValueError"
    except ValueError as e:
        assert "not found" in str(e)


def test_validate_input_non_pdf():
    with tempfile.NamedTemporaryFile(suffix=".txt") as f:
        try:
            A.validate_input(Path(f.name))
            assert False
        except ValueError as e:
            assert ".pdf" in str(e)


def test_validate_input_ok_and_oversize():
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(b"%PDF-1.4 hi")
        f.flush()
        A.validate_input(Path(f.name))            # ok
        orig = A.MAX_BYTES
        A.MAX_BYTES = 5
        try:
            A.validate_input(Path(f.name))
            assert False, "expected oversize ValueError"
        except ValueError as e:
            assert "limit" in str(e)
        finally:
            A.MAX_BYTES = orig


# --- anti-SSRF URL validation (R18) ---------------------------------------------------------
def test_url_requires_https():
    for bad in ["http://example.com/x.pdf", "ftp://example.com/x.pdf"]:
        try:
            A.validate_remote_url(bad)
            assert False, bad
        except ValueError as e:
            assert "https" in str(e)


def test_url_rejects_localhost_and_private():
    for bad in ["https://localhost/x.pdf", "https://127.0.0.1/x.pdf", "https://10.0.0.1/x.pdf"]:
        try:
            A.validate_remote_url(bad)
            assert False, bad
        except ValueError:
            pass


def test_url_accepts_public_ip_literal():
    A.validate_remote_url("https://8.8.8.8/x.pdf")  # public, should not raise


# --- quota gate (R16 / KD6) -----------------------------------------------------------------
def test_quota_gate():
    assert A.quota_gate(30, 20, yes=False, interactive=False)[0] is False
    assert A.quota_gate(30, 20, yes=True, interactive=False)[0] is True
    assert A.quota_gate(5, 20, yes=False, interactive=False)[0] is True
    assert A.quota_gate(30, 100, yes=False, interactive=False)[0] is True


def test_quota_gate_unknown_pages_requires_confirmation():
    # Unknown page count (remote --url / unreadable file) must NOT auto-proceed without --yes.
    blocked, msg = A.quota_gate(None, 20, yes=False, interactive=False)
    assert blocked is False and "unknown" in msg.lower()
    assert A.quota_gate(None, 20, yes=True, interactive=False)[0] is True


# --- redaction ------------------------------------------------------------------------------
def test_redact_removes_key():
    out = A.redact("oops key=pdf_live_secret in body", "pdf_live_secret")
    assert "pdf_live_secret" not in out and "[REDACTED]" in out


def _shift_xref(original):
    shifted = re.sub(rb"(startxref\s+)(\d+)",
                     lambda match: match[1] + str(int(match[2]) + 1).encode(), original)
    assert shifted != original
    return shifted


def test_recoverable_xref_offset_is_accepted_only_on_input():
    original = FIXTURE.read_bytes()
    shifted = _shift_xref(original)
    assert A.check_response_pdf(shifted) is A.PdfCheck.UNVERIFIED
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "scanner.pdf"
        pdf.write_bytes(shifted)
        output = Path(d) / "tagged.pdf"
        client = AsyncMock()
        post = client.__aenter__.return_value.post
        post.return_value = httpx.Response(200, content=original)
        with (
            patch.dict(os.environ, {"NUTRIENT_ACCESSIBILITY_API_KEY": "review_dummy"}),
            patch.object(sys, "argv", ["autotag.py", "--input", str(pdf), "--output", str(output)]),
            patch.object(httpx, "AsyncClient", return_value=client),
        ):
            asyncio.run(A.main())
        post.assert_awaited_once()
        assert post.await_args.kwargs["files"]["file"][1] == shifted
        assert output.read_bytes() == original


def _run_response(output, data, *, expect_success=False):
    client = AsyncMock()
    post = client.__aenter__.return_value.post
    post.return_value = httpx.Response(200, content=data, headers={"Content-Type": "application/pdf"})
    argv = ["autotag.py", "--input", str(FIXTURE), "--output", str(output), "--overwrite"]
    stderr = io.StringIO()
    with (
        patch.dict(os.environ, {"NUTRIENT_ACCESSIBILITY_API_KEY": "review_dummy"}),
        patch.object(sys, "argv", argv),
        patch.object(httpx, "AsyncClient", return_value=client),
        redirect_stderr(stderr),
    ):
        try:
            asyncio.run(A.main())
            assert expect_success, "unexpected publication of an unchecked response"
        except SystemExit as exc:
            assert not expect_success and exc.code == A.EXIT_ERROR, stderr.getvalue()
    post.assert_awaited_once()
    if expect_success:
        assert output.read_bytes() == data
    return stderr.getvalue()


def _assert_recovered(data):
    with tempfile.TemporaryDirectory() as d:
        output = Path(d) / "tagged.pdf"
        output.write_bytes(b"previous result")
        message = _run_response(output, data)
        assert output.read_bytes() == b"previous result"
        [copy] = set(Path(d).iterdir()) - {output}
        assert copy.read_bytes() == data
        assert "Unverified" in message and str(copy) in message and "do not resubmit" in message
        assert "private-data" not in message
        if os.name == "posix":
            assert copy.stat().st_mode & 0o077 == 0


def test_recoverable_response_kept_private_and_separate_from_requested_output():
    _assert_recovered(_shift_xref(FIXTURE.read_bytes()))


def _pdf_with_streams(*pages, ascii85=False):
    """Each page has one or more already-compressed content streams."""
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, EncodedStreamObject, NameObject

    writer = PdfWriter()
    for streams in pages:
        page = writer.add_blank_page(72, 72)
        refs = ArrayObject()
        for data in streams:
            stream = EncodedStreamObject()
            stream[NameObject("/Filter")] = NameObject("/FlateDecode")
            if ascii85:
                stream[NameObject("/Filter")] = ArrayObject([
                    NameObject("/ASCII85Decode"), NameObject("/FlateDecode")
                ])
                data = base64.a85encode(data) + b"~>"
            stream._data = data  # Already encoded; set_data would compress it again.
            refs.append(writer._add_object(stream))
        page[NameObject("/Contents")] = refs[0] if len(refs) == 1 else refs
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_blank_pages_accept_direct_and_indirect_null_but_not_null_array_entries():
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, NameObject, NullObject

    writer = PdfWriter()
    writer.append(FIXTURE)
    writer.add_blank_page(72, 72)
    writer.add_blank_page(72, 72)[NameObject("/Contents")] = NullObject()
    page = writer.add_blank_page(72, 72)
    blank = writer._add_object(NullObject())
    page[NameObject("/Contents")] = blank
    buf = io.BytesIO()
    writer.write(buf)
    with tempfile.TemporaryDirectory() as d:
        _run_response(Path(d) / "result.pdf", buf.getvalue(), expect_success=True)
    page[NameObject("/Contents")] = ArrayObject([blank])
    buf = io.BytesIO()
    writer.write(buf)
    assert A.check_response_pdf(buf.getvalue()) is A.PdfCheck.INVALID


def test_damaged_flate_never_published_even_in_arrays_or_filter_chains():
    good = zlib.compress(b"BT (Invoice) Tj ET")
    for damaged in (b"not compressed", b"", good[:12], good[:-1], good[:-1] + bytes([good[-1] ^ 1])):
        _assert_recovered(_pdf_with_streams([damaged]))
        _assert_recovered(_pdf_with_streams([good], [good, damaged], ascii85=True))


def test_complete_and_empty_flate_streams_publish_without_caching_decoded_pages():
    from pypdf import PdfReader

    empty = zlib.compress(b"")
    good = zlib.compress(b"q Q\n" * 40000)
    data = _pdf_with_streams([good], [good, empty])
    with tempfile.TemporaryDirectory() as d:
        _run_response(Path(d) / "result.pdf", data, expect_success=True)
    reader = PdfReader(io.BytesIO(data), strict=True)
    A.check_page_contents(reader.pages)
    assert reader.pages[0]["/Contents"].decoded_self is None
    assert all(ref.get_object().decoded_self is None for ref in reader.pages[1]["/Contents"])


def test_filter_references_match_reader_decoding():
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject, NullObject

    for case in ("null", "indirect null", "indirect name in array", "indirect array"):
        writer = PdfWriter()
        writer.append(FIXTURE)
        stream = writer.pages[0]["/Contents"]
        key = NameObject("/Filter")
        if case == "null":
            stream[key] = NullObject()
        elif case == "indirect null":
            stream[key] = writer._add_object(NullObject())
        elif case == "indirect name in array":
            stream[key][1] = writer._add_object(NameObject("/FlateDecode"))
        else:
            stream[key] = writer._add_object(stream[key])
        buf = io.BytesIO()
        writer.write(buf)
        data = buf.getvalue()
        if case == "indirect array":
            assert A.check_response_pdf(data) is A.PdfCheck.VERIFIED
            assert PdfReader(io.BytesIO(data), strict=True).pages[0].extract_text().strip()
        else:
            _assert_recovered(data)


def test_filter_parameters_must_match_each_decoding_step():
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NullObject

    # The sample uses ASCII85 followed by Flate. pypdf pairs filters and parameters
    # with zip(), so a short array leaves compressed bytes where text should be.
    matching = ArrayObject([NullObject(), NullObject()])
    for params, verified in (
        (None, True), (matching, True), (ArrayObject(), False),
        (ArrayObject([NullObject()]), False), (ArrayObject([NullObject()] * 3), False),
        (DictionaryObject(), False), (NullObject(), False), ("indirect", False),
    ):
        writer = PdfWriter()
        writer.append(FIXTURE)
        stream = writer.pages[0]["/Contents"]
        assert stream["/Filter"] == ["/ASCII85Decode", "/FlateDecode"]
        if params == "indirect":
            params = writer._add_object(ArrayObject([NullObject(), NullObject()]))
        if params is not None:
            stream[NameObject("/DecodeParms")] = params
        buf = io.BytesIO()
        writer.write(buf)
        data = buf.getvalue()
        if verified:
            assert A.check_response_pdf(data) is A.PdfCheck.VERIFIED
            assert PdfReader(io.BytesIO(data), strict=True).pages[0].extract_text().strip()
        else:
            _assert_recovered(data)


def test_unsupported_and_oversized_wrappers_are_preserved_not_published():
    data = _pdf_with_streams([zlib.compress(b"q Q")], ascii85=True)
    assert A.check_response_pdf(data) is A.PdfCheck.VERIFIED
    with patch.object(A, "MAX_ASCII_BYTES", 4):
        _assert_recovered(data)
    _assert_recovered(data.replace(b"/ASCII85Decode", b"/UnknownFilter"))
    _assert_recovered(data.replace(b"~>", b"!!"))


def test_plain_and_hex_wrapped_streams_respect_the_same_decoded_limit():
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DecodedStreamObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(72, 72)
    plain = DecodedStreamObject()
    plain.set_data(b"q ")
    wrapped = DecodedStreamObject()
    wrapped.set_data(zlib.compress(b"Q ").hex().encode() + b">")
    wrapped[NameObject("/Filter")] = ArrayObject([NameObject("/ASCIIHexDecode"), NameObject("/FlateDecode")])
    page[NameObject("/Contents")] = ArrayObject([writer._add_object(plain), writer._add_object(wrapped)])
    buf = io.BytesIO()
    writer.write(buf)
    data = buf.getvalue()
    assert A.check_response_pdf(data) is A.PdfCheck.VERIFIED
    with patch.object(A, "MAX_CONTENT_BYTES", 3):
        _assert_recovered(data)


def test_per_stream_and_document_limits_preserve_unverified_response():
    data = zlib.compress(b"q Q\n" * 4)
    with patch.object(A, "MAX_STREAM_BYTES", 15):
        _assert_recovered(_pdf_with_streams([data]))
    with patch.object(A, "MAX_CONTENT_BYTES", 32):
        assert A.check_response_pdf(_pdf_with_streams([data, data])) is A.PdfCheck.VERIFIED
        _assert_recovered(_pdf_with_streams([data, data], [data]))


def test_parser_limit_is_not_a_reason_to_discard_a_paid_pdf():
    from pypdf.errors import LimitReachedError

    with patch.object(A, "check_page_contents", side_effect=LimitReachedError("private-data")):
        _assert_recovered(FIXTURE.read_bytes())


def test_owner_restricted_pdf_refused_before_upload_and_recovered_on_response():
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.append(FIXTURE)
    writer.encrypt(user_password="", owner_password="synthetic-owner")
    buf = io.BytesIO()
    writer.write(buf)
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "protected.pdf"
        pdf.write_bytes(buf.getvalue())
        stderr = io.StringIO()
        with (
            patch.dict(os.environ, {"NUTRIENT_ACCESSIBILITY_API_KEY": "review_dummy"}),
            patch.object(sys, "argv", ["autotag.py", "--input", str(pdf), "--allow-no-text"]),
            patch.object(httpx, "AsyncClient", side_effect=AssertionError("unexpected HTTP client")),
            redirect_stderr(stderr),
        ):
            try:
                asyncio.run(A.main())
                assert False, "expected rejection before upload"
            except SystemExit as exc:
                assert exc.code == A.EXIT_ERROR and "even if" in stderr.getvalue()
    _assert_recovered(buf.getvalue())


def test_unreadable_response_is_not_saved_or_logged():
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, IndirectObject, NameObject

    with tempfile.TemporaryDirectory() as d:
        output = Path(d) / "tagged.pdf"
        for as_array in (False, True):
            writer = PdfWriter()
            writer.add_blank_page(72, 72)  # Check every page, not just the first.
            page = writer.add_blank_page(72, 72)
            missing = IndirectObject(987, 0, writer)
            page[NameObject("/Contents")] = ArrayObject([missing]) if as_array else missing
            buf = io.BytesIO()
            writer.write(buf)
            assert "not a readable PDF" in _run_response(output, buf.getvalue())
        assert "private-data" not in _run_response(output, b"<html>private-data</html>")
        assert not list(Path(d).iterdir())


def test_invalid_pdf_rejected_even_when_text_check_is_disabled():
    from pypdf import PdfWriter

    writer = PdfWriter()
    empty = io.BytesIO()
    writer.write(empty)
    writer.add_blank_page(612, 792)
    writer.encrypt("not-a-real-password")
    encrypted = io.BytesIO()
    writer.write(encrypted)
    for data in (b"%PDF-1.7\n...", b"<html>gateway</html>", empty.getvalue(), encrypted.getvalue()):
        assert A.check_response_pdf(data) is A.PdfCheck.INVALID
        try:
            A.check_input_pdf(data, allow_no_text=True)
            assert False, "expected unreadable, empty or encrypted input to be refused"
        except ValueError as exc:
            assert "readable, unencrypted PDF" in str(exc)


# --- quota note from build stats (R14 / OQ2) ------------------------------------------------
def test_quota_note_from_header():
    note = A.quota_note(REAL_BUILD_STATS, None)
    assert "1 page" in note and "1 quota unit" in note


def test_quota_note_fallback():
    assert "estimated" in A.quota_note(None, 7)
    assert "complete" in A.quota_note(None, None)


# --- shared helpers: keys, addresses, output paths ------------------------------------------
def test_normalize_key_strips_and_rejects_bad_characters():
    assert A.normalize_key(" pdf_live_abc\r\n") == "pdf_live_abc"
    assert A.normalize_key("") is None and A.normalize_key("  ") is None
    assert A.normalize_key(None) is None
    for bad in ("pdf live", "pdf_live_\u00e4", "pdf_live\x00x"):
        try:
            A.normalize_key(bad)
            assert False, repr(bad)
        except ValueError as e:
            assert bad not in str(e)  # the error never echoes the key


def test_redact_handles_several_secrets():
    out = A.redact("key k1 and password p@ss", "k1", "p@ss", None)
    assert "k1" not in out and "p@ss" not in out


def test_is_public_ip_looks_inside_nat64_and_mapped():
    assert A.is_public_ip("93.184.216.34")
    assert not A.is_public_ip("10.0.0.1")
    assert not A.is_public_ip("64:ff9b::7f00:1")      # NAT64 of 127.0.0.1
    assert not A.is_public_ip("::ffff:192.168.1.1")    # IPv4-mapped private
    assert A.is_public_ip("64:ff9b::5db8:d822")        # NAT64 of a public address


def test_url_rejects_non_default_port():
    for bad in ("https://93.184.216.34:8443/x.pdf", "https://93.184.216.34:22/x.pdf"):
        try:
            A.validate_remote_url(bad)
            assert False, bad
        except ValueError as e:
            assert "443" in str(e)


def test_check_output_path_refuses_overwrite_input_and_existing():
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "doc.pdf"
        src.write_bytes(b"%PDF-1.4")
        for target, overwrite in ((src, True), (src, False)):
            try:
                A.check_output_path(target, src, overwrite)
                assert False
            except ValueError as e:
                assert "input" in str(e)
        existing = Path(d) / "out.pdf"
        existing.write_bytes(b"x")
        try:
            A.check_output_path(existing, src, False)
            assert False
        except ValueError as e:
            assert "--overwrite" in str(e)
        A.check_output_path(existing, src, True)            # allowed with --overwrite
        A.check_output_path(Path(d) / "new" / "o.pdf", src, False)  # creates the directory


def test_check_output_path_refuses_alias_of_input():
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "doc.pdf"
        src.write_bytes(b"%PDF-1.4")
        alias = Path(d) / "other-name.pdf"
        os.link(src, alias)
        try:
            A.check_output_path(alias, src, overwrite=True)
            assert False, "expected rejection for another name for the same input"
        except ValueError as e:
            assert "would overwrite the input" in str(e)


def test_write_private_resets_mode_and_refuses_existing():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "o.pdf"
        out.write_bytes(b"old")
        os.chmod(out, 0o644)
        try:
            A.write_private(out, b"new", overwrite=False)
            assert False, "expected FileExistsError"
        except FileExistsError:
            pass
        A.write_private(out, b"new", overwrite=True)
        assert out.read_bytes() == b"new"
        if os.name != "nt":
            assert (out.stat().st_mode & 0o777) == 0o600


def test_write_private_without_unix_only_file_apis():
    portable_os = SimpleNamespace(**{
        name: value for name, value in vars(os).items()
        if name not in {"O_NOFOLLOW", "fchmod"}
    })
    with tempfile.TemporaryDirectory() as d, patch.object(A, "os", portable_os):
        out = Path(d) / "output.pdf"
        A.write_private(out, b"first\r\n", overwrite=False)
        assert out.read_bytes() == b"first\r\n"
        A.write_private(out, b"second\r\n", overwrite=True)
        assert out.read_bytes() == b"second\r\n"


def test_write_private_preserves_existing_output_if_replace_fails():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "output.pdf"
        out.write_bytes(b"original")
        with patch.object(os, "replace", side_effect=PermissionError("destination is busy")):
            try:
                A.write_private(out, b"replacement", overwrite=True)
                assert False, "expected PermissionError"
            except PermissionError:
                pass
        assert out.read_bytes() == b"original"
        assert list(Path(d).iterdir()) == [out]


# --- CLI error paths (subprocess, plain python3) --------------------------------------------
def _run(args, env_extra=None):
    env = dict(os.environ)
    env.pop("NUTRIENT_ACCESSIBILITY_API_KEY", None)
    env.pop("NUTRIENT_API_KEY", None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True, env=env)


def test_help_exits_zero():
    r = _run(["--help"])
    assert r.returncode == 0 and "auto-tag" in r.stdout.lower()


def test_missing_key_exits_nonzero():
    r = _run(["--input", "x.pdf"])
    assert r.returncode != 0 and "NUTRIENT_ACCESSIBILITY_API_KEY" in r.stderr


def test_empty_key_exits_nonzero():
    # An empty key must fail fast like a missing one (else it sends "Authorization: Bearer ").
    r = _run(["--input", "x.pdf"], env_extra={"NUTRIENT_ACCESSIBILITY_API_KEY": ""})
    assert r.returncode != 0 and "NUTRIENT_ACCESSIBILITY_API_KEY" in r.stderr


def test_missing_file_exits_nonzero():
    r = _run(["--input", "/nope/missing.pdf"], {"NUTRIENT_ACCESSIBILITY_API_KEY": "k"})
    assert r.returncode != 0 and "not found" in r.stderr


def test_non_pdf_exits_nonzero():
    with tempfile.NamedTemporaryFile(suffix=".txt") as f:
        r = _run(["--input", f.name], {"NUTRIENT_ACCESSIBILITY_API_KEY": "k"})
        assert r.returncode != 0 and ".pdf" in r.stderr


def test_url_http_rejected():
    r = _run(["--url", "http://example.com/x.pdf"], {"NUTRIENT_ACCESSIBILITY_API_KEY": "k"})
    assert r.returncode != 0 and "https" in r.stderr


def test_input_and_url_mutually_exclusive():
    r = _run(["--input", "a.pdf", "--url", "https://x/y.pdf"],
             {"NUTRIENT_ACCESSIBILITY_API_KEY": "k"})
    assert r.returncode != 0  # argparse rejects


def test_key_with_inner_space_fails_without_echoing_it():
    r = _run(["--input", "x.pdf"], {"NUTRIENT_ACCESSIBILITY_API_KEY": "pdf_live secret"})
    assert r.returncode == 1 and "secret" not in r.stderr


def test_nutrient_api_key_fallback_is_accepted():
    r = _run(["--input", "/nope/missing.pdf"], {"NUTRIENT_API_KEY": "k"})
    assert r.returncode == 1 and "not found" in r.stderr


def test_scan_without_text_layer_exits_4():
    from pypdf import PdfWriter

    with tempfile.TemporaryDirectory() as d:
        scan = Path(d) / "scan.pdf"
        output = Path(d) / "new" / "tagged.pdf"
        for pages in (A.DEFAULT_CONFIRM_OVER + 1, 1):
            writer = PdfWriter()
            for _ in range(pages):
                writer.add_blank_page(612, 792)
            writer.write(scan)
            argv = ["autotag.py", "--input", str(scan), "--output", str(output)]
            stderr = io.StringIO()
            with (
                patch.dict(os.environ, {"NUTRIENT_ACCESSIBILITY_API_KEY": "review_dummy"}),
                patch.object(sys, "argv", argv),
                patch.object(sys.stdin, "isatty", return_value=False),
                patch.object(httpx, "AsyncClient", side_effect=AssertionError("unexpected HTTP client")),
                redirect_stderr(stderr),
            ):
                try:
                    asyncio.run(A.main())
                    assert False, "expected a CLI exit"
                except SystemExit as e:
                    assert e.code == 4 and "ocr.py" in stderr.getvalue()
            assert not output.parent.exists()


def test_pdf_with_text_after_blank_front_matter_does_not_require_ocr():
    from pypdf import PdfWriter

    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "late-text.pdf"
        writer = PdfWriter()
        for _ in range(3):
            writer.add_blank_page(612, 792)
        writer.append(FIXTURE)
        writer.write(pdf)
        assert A.has_text_layer(pdf) is True


def test_downloaded_scan_is_rejected_before_upload():
    from pypdf import PdfWriter

    scan = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(612, 792)
    writer.write(scan)
    url = "https://93.184.216.34/scan.pdf"
    fetch = AsyncMock(return_value=(scan.getvalue(), "scan.pdf"))
    with tempfile.TemporaryDirectory() as d:
        output = Path(d) / "tagged.pdf"
        argv = ["autotag.py", "--url", url, "--output", str(output), "--yes"]
        client = AsyncMock()
        with (
            patch.dict(os.environ, {"NUTRIENT_ACCESSIBILITY_API_KEY": "review_dummy"}),
            patch.object(sys, "argv", argv),
            patch.object(A, "fetch_remote_pdf", fetch),
            patch.object(httpx, "AsyncClient", return_value=client),
            redirect_stderr(io.StringIO()),
        ):
            try:
                asyncio.run(A.main())
                assert False, "expected a CLI exit"
            except SystemExit as e:
                assert e.code == 4
        fetch.assert_awaited_once()
        client.__aenter__.return_value.post.assert_not_awaited()
        assert not output.exists()


def test_existing_output_refused_before_any_call():
    try:
        from pypdf import PdfWriter  # noqa: F401
    except ImportError:
        print("SKIP test_existing_output_refused_before_any_call (pypdf not installed)")
        return
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "o.pdf"
        out.write_bytes(b"x")
        r = _run(["--input", str(FIXTURE), "--output", str(out), "--yes"],
                 {"NUTRIENT_ACCESSIBILITY_API_KEY": "k"})
        assert r.returncode == 1 and "--overwrite" in r.stderr


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
