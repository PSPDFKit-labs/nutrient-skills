# /// script
# requires-python = ">=3.10"
# dependencies = ["nutrient-dws>=5.0.6,<6", "httpx>=0.27,<1", "pypdf>=7.1.1,<8"]
# ///
"""Offline CLI-to-wire tests: real SDK serialization, fake HTTP transport, no sockets."""

import io
import json
import os
import runpy
import shutil
import sys
import tempfile
import unittest
import zipfile
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch

import httpx
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
TEMPLATE = ROOT / "assets/templates/custom-workflow-template.py"
sys.path.insert(0, str(SCRIPTS))

from lib import output


def pdf(encrypted=False):
    writer = PdfWriter()
    for _ in range(5):
        writer.add_blank_page(100, 100)
    if encrypted:
        writer.encrypt("user-secret", "owner-secret")
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


def unpack(request):
    mime = request.headers["content-type"]
    if mime == "application/json":
        return json.loads(request.read()), {}
    raw = f"Content-Type: {mime}\r\n\r\n".encode() + request.read()
    parts = BytesParser(policy=policy.default).parsebytes(raw).iter_parts()
    fields = {p.get_param("name", header="content-disposition"): p for p in parts}
    data = fields.pop("instructions" if request.url.path == "/build" else "data")
    if data.get_content_type() != "application/json":
        raise AssertionError("Expected a JSON multipart field")
    return json.loads(data.get_payload(decode=True)), {
        k: v.get_payload(decode=True) for k, v in fields.items()
    }


class ProcessorTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.source = self.directory / "source file.pdf"
        self.data = pdf()
        self.source.write_bytes(self.data)
        self.out = self.directory / "result.pdf"
        self.requests = []
        self.response = lambda: httpx.Response(
            200, headers={"Content-Type": "application/pdf"}, content=self.data
        )
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "NUTRIENT_API_KEY": "test-secret",
                    "SKILL_DIR": str(ROOT),
                    "NUTRIENT_PDF_USER_PASSWORD": "user-secret",
                    "NUTRIENT_PDF_OWNER_PASSWORD": "owner-secret",
                },
            )
        )
        stack.enter_context(
            patch(
                "socket.socket.connect", side_effect=AssertionError("Network forbidden")
            )
        )
        stack.enter_context(
            patch.object(
                httpx.Client,
                "_transport_for_url",
                return_value=httpx.MockTransport(self.handle),
            )
        )

    def handle(self, request):
        self.requests.append(request)
        return self.response()

    def respond(self, mime, content, status=200):
        self.response = lambda: httpx.Response(
            status, headers={"Content-Type": mime}, content=content
        )

    def cli(self, name, *args, fail=False):
        path = name if isinstance(name, Path) else SCRIPTS / f"{name}.py"
        log = io.StringIO()
        code = 0
        with (
            patch.object(sys, "argv", [str(path), *map(str, args)]),
            patch.object(sys, "path", sys.path.copy()),
            redirect_stdout(log),
            redirect_stderr(log),
        ):
            try:
                runpy.run_path(str(path), run_name="__main__")
            except SystemExit as exc:
                code = exc.code
                if isinstance(code, str):
                    log.write(code)
        self.assertEqual(bool(code), fail, log.getvalue())
        self.assertNotIn("-secret", log.getvalue())
        for request in self.requests:
            self.assertEqual(request.method, "POST")
            self.assertEqual(
                str(request.url).split(request.url.path)[0], "https://api.nutrient.io"
            )
            self.assertEqual(request.headers["authorization"], "Bearer test-secret")
        return log.getvalue()

    def single(self, name, *args, fail=False):
        return self.cli(
            name, "--input", self.source, "--out", self.out, *args, fail=fail
        )

    def wire(self, path="/build"):
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].url.path, path)
        return unpack(self.requests[0])

    def test_merge_order_and_reuse(self):
        other = self.directory / "other.pdf"
        other.write_bytes(b"second document")
        self.cli(
            "merge",
            "--inputs",
            f"{self.source},{other},{self.source}",
            "--out",
            self.out,
        )
        body, files = self.wire()
        self.assertEqual(
            [p["file"] for p in body["parts"]], ["file1", "file2", "file1"]
        )
        self.assertEqual(files, {"file1": self.data, "file2": other.read_bytes()})
        self.assertEqual(self.out.read_bytes(), self.data)
        if os.name == "posix":
            self.assertEqual(self.out.stat().st_mode & 0o077, 0)

    def test_url_build(self):
        url = "https://example.org/input.pdf"
        self.cli("convert", "--input", url, "--out", self.out, "--format", "pdf")
        self.assertEqual(
            self.wire(),
            ({"parts": [{"file": {"url": url}}], "output": {"type": "pdf"}}, {}),
        )

    def test_page_edits(self):
        for name, args, expected in [
            ("duplicate-pages", ["--pages", "-1,0,0"], [(-1, -1), (0, 0), (0, 0)]),
            ("delete-pages", ["--pages", "-1,1"], [(0, 0), (2, 3)]),
            ("rotate", ["--angle", 90, "--pages", "1:2"], [(0, 0), (1, 2), (3, 4)]),
            ("add-pages", ["--index", 1, "--count", 2], [(0, 0), None, (1, 4)]),
        ]:
            with self.subTest(name=name):
                self.requests.clear()
                self.out = self.directory / (name + ".pdf")
                self.single(name, *args)
                data, files = self.wire()
                self.assertEqual(list(files), ["file1"])
                parts = data["parts"]
                self.assertEqual(
                    [
                        (p["pages"]["start"], p["pages"]["end"])
                        if "pages" in p
                        else None
                        for p in parts
                    ],
                    expected,
                )
                if name == "rotate":
                    self.assertEqual(
                        parts[1]["actions"], [{"type": "rotate", "rotateBy": 90}]
                    )
                    self.assertNotIn("actions", parts[0])
                if name == "add-pages":
                    self.assertEqual(parts[1], {"page": "new", "pageCount": 2})

    def test_split_stops_after_failure(self):
        def reply():
            if len(self.requests) == 1:
                return httpx.Response(
                    200, headers={"Content-Type": "application/pdf"}, content=self.data
                )
            return httpx.Response(503)

        self.response = reply
        self.cli(
            "split",
            "--input",
            self.source,
            "--ranges",
            "-2:-1,0:1,2:2",
            "--out-dir",
            self.directory,
            fail=True,
        )
        self.assertEqual(
            [unpack(req)[0]["parts"][0]["pages"] for req in self.requests],
            [{"start": -2, "end": -1}, {"start": 0, "end": 1}],
        )
        self.assertEqual(
            list(self.directory.glob("split-*")), [self.directory / "split-01.pdf"]
        )

    def test_split_preflights_every_range_and_name(self):
        for ranges, prefix in [
            ("0:1,5:6", "good"),
            ("0:1,2:3", "../escape"),
            ("0:1,2:3", "split"),
        ]:
            (self.directory / "split-02.pdf").touch()
            self.cli(
                "split",
                "--input",
                self.source,
                "--ranges",
                ranges,
                "--out-dir",
                self.directory,
                "--prefix",
                prefix,
                fail=True,
            )
        self.assertFalse(self.requests)

    def test_ocr(self):
        self.single("ocr", "--languages", "english,german")
        self.assertEqual(
            self.wire()[0]["parts"][0]["actions"],
            [{"type": "ocr", "language": ["english", "german"]}],
        )

    def test_watermark(self):
        self.single(
            "watermark-text", "--text", "DRAFT", "--font-size", 48, "--opacity", 0.5
        )
        action = self.wire()[0]["actions"][0]
        self.assertEqual(
            (action["text"], action["opacity"], action["fontSize"]), ("DRAFT", 0.5, 48)
        )

    def test_optimize(self):
        self.single("optimize", "--options-json", '{"linearize":true}')
        self.assertEqual(
            self.wire()[0]["output"], {"type": "pdf", "optimize": {"linearize": True}}
        )

    def test_password(self):
        self.respond("application/pdf", pdf(encrypted=True))
        self.single("password-protect", "--permissions", "printing,extract")
        self.assertEqual(
            self.wire()[0]["output"],
            {
                "type": "pdf",
                "user_password": "user-secret",
                "owner_password": "owner-secret",
                "user_permissions": ["printing", "extract"],
            },
        )

    def test_unprotected_result_is_rejected(self):
        self.single("password-protect", fail=True)
        self.assertFalse(self.out.exists())

    def test_sign(self):
        image = self.directory / "mark.png"
        image.write_bytes(b"image")
        self.single("sign", "--image", image, "--graphic-image", image)
        self.assertEqual(
            self.wire("/sign"),
            ({}, {"file": self.data, "image": b"image", "graphicImage": b"image"}),
        )

    def test_redact_default_is_stage(self):
        self.single("redact-ai", "--criteria", "email", "--pages", "0:1")
        self.assertEqual(
            self.wire("/ai/redact"),
            (
                {
                    "documents": [{"file": "file", "pages": {"start": 0, "end": 1}}],
                    "criteria": "email",
                    "redaction_state": "stage",
                },
                {"file": self.data},
            ),
        )

    def test_extraction(self):
        for suffix, feature in [
            ("text", "plainText"),
            ("table", "tables"),
            ("key-value-pairs", "keyValuePairs"),
        ]:
            with self.subTest(feature=feature):
                self.requests.clear()
                self.out = self.directory / (suffix + ".json")
                text = self.directory / "plain.txt"
                args = ["--plain-out", text] if suffix == "text" else []
                data = {"pages": [{"pageIndex": 0, feature: "Hello" if args else []}]}
                self.respond(
                    "application/json; charset=utf-8", json.dumps(data).encode()
                )
                self.single("extract-" + suffix, "--pages", "0:0", *args)
                options = self.wire()[0]["output"]
                self.assertEqual(options["type"], "json-content")
                self.assertEqual(
                    [k for k, v in options.items() if v is True], [feature]
                )
                self.assertEqual(json.loads(self.out.read_bytes()), data)
                if args:
                    self.assertEqual(text.read_text(), "Hello")

    def test_text_formats(self):
        for fmt, content in [("html", b"<p>Text</p>"), ("markdown", b"# Title")]:
            self.requests.clear()
            self.out = self.directory / ("output." + fmt)
            self.respond("text/" + fmt + "; charset=utf-8", content)
            self.single("convert", "--format", fmt)
            self.assertEqual(self.wire()[0]["output"]["type"], fmt)
            self.assertEqual(self.out.read_bytes(), content)

    def test_image_archive(self):
        self.out = self.directory / "pages.zip"
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("page1.png", b"\x89PNG\r\n\x1a\ncontent")
        self.respond("application/zip", data.getvalue())
        self.single("convert", "--format", "png")
        self.assertEqual(
            self.wire()[0]["output"], {"type": "image", "format": "png", "dpi": 300}
        )
        self.assertEqual(self.out.read_bytes(), data.getvalue())

    def test_relocated_template(self):
        copied = Path(shutil.copy(TEMPLATE, self.directory / "custom.py"))
        with (
            patch.object(sys, "path", [p for p in sys.path if p != str(SCRIPTS)]),
            patch.dict(sys.modules),
        ):
            for k in list(sys.modules):
                if k == "lib" or k.startswith("lib."):
                    del sys.modules[k]
            self.single(copied)
        body, _ = self.wire()
        self.assertEqual(body["parts"][0]["actions"][0]["type"], "ocr")
        self.assertEqual(body["actions"][0]["type"], "watermark")

    def test_invalid_inputs_before_dispatch(self):
        self.single("delete-pages", "--pages", "0,1,2,3,4", fail=True)
        self.single("rotate", "--angle", 90, "--pages", "2:1", fail=True)
        self.single("redact-ai", "--criteria", "test", "--pages", "0:-1", fail=True)
        self.single("optimize", "--options-json", "not-json-secret", fail=True)
        self.single(
            "optimize", "--options-json", '{"imageOptimizationQuality":7}', fail=True
        )
        self.single("sign", "--signature-json", '{"unknown-secret":true}', fail=True)
        self.single("password-protect", "--permissions", "unknown-secret", fail=True)
        self.single("convert", "--format", "unknown-secret", fail=True)
        self.single("extract-text", "--plain-out", self.out, fail=True)
        self.single("extract-text", "--plain-out", self.source, fail=True)
        self.cli(
            "merge",
            "--inputs",
            f"{self.source},https://user:password-secret@example.org/input",
            "--out",
            self.out,
            fail=True,
        )
        self.cli(
            "merge",
            "--inputs",
            ",".join(str(i) for i in range(11)),
            "--out",
            self.out,
            fail=True,
        )
        with patch.dict(os.environ, {"NUTRIENT_API_KEY": ""}):
            self.single("convert", "--format", "pdf", fail=True)
        self.assertFalse(self.requests)

    def test_no_overwrite(self):
        self.out.write_bytes(b"original")
        self.single("convert", "--format", "pdf", fail=True)
        self.assertEqual(self.out.read_bytes(), b"original")
        self.assertFalse(self.requests)

    def test_symlink(self):
        try:
            self.out.symlink_to(self.directory / "absent.pdf")
        except OSError:
            self.skipTest("Symlinks not available on this runner")
        self.single("convert", "--format", "pdf", fail=True)
        self.assertFalse(self.requests)
        self.assertFalse(self.out.exists())

    def test_publish_race(self):
        def reply():
            self.out.write_bytes(b"other writer")
            return httpx.Response(
                200, headers={"Content-Type": "application/pdf"}, content=self.data
            )

        self.response = reply
        self.single("convert", "--format", "pdf", fail=True)
        self.wire()
        self.assertEqual(self.out.read_bytes(), b"other writer")

    def test_invalid_artifacts(self):
        for media, content in [
            ("text/html", b"error"),
            ("application/pdf", b"<html>"),
            ("application/pdf", b"%PDF-1.7 truncated"),
            ("application/pdf", b""),
        ]:
            self.respond(media, content)
            self.single("convert", "--format", "pdf", fail=True)
        for data in [
            b"not json",
            b"{}",
            b'{"pages":[{"pageIndex":false}]}',
            b'{"pages":[{"pageIndex":1,"plainText":42}]}',
            b'{"pages":[{"pageIndex":0}]}',
            b'{"pages":[{"pageIndex":1,"plainText":"ok","tables":[{}]}]}',
        ]:
            self.respond("application/json", data)
            self.single("extract-text", fail=True)
        self.assertEqual(len(self.requests), 10)
        self.assertEqual(list(self.directory.iterdir()), [self.source])

    def test_json_survives_sidecar_race(self):
        sidecar = self.directory / "text.txt"
        self.out = self.directory / "text.json"
        data = {"pages": [{"pageIndex": 0, "plainText": "retained"}]}

        def reply():
            sidecar.write_bytes(b"other writer")
            return httpx.Response(200, json=data)

        self.response = reply
        self.single("extract-text", "--plain-out", sidecar, fail=True)
        self.assertEqual(json.loads(self.out.read_bytes()), data)
        self.assertEqual(sidecar.read_bytes(), b"other writer")
        self.wire()

    def test_office_and_image_outputs(self):
        package = io.BytesIO()
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("[Content_Types].xml", b"<Types/>")
            archive.writestr("word/document.xml", b"<document/>")
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        for fmt, media, content in [
            ("docx", mime, package.getvalue()),
            ("jpg", "image/jpeg", b"\xff\xd8\xffimage"),
        ]:
            self.out = self.directory / ("converted." + fmt)
            self.respond(media, content)
            self.single("convert", "--format", fmt)
            self.assertEqual(self.out.read_bytes(), content)
        self.out = self.directory / "wrong.docx"
        self.respond(mime, b"not an office package")
        self.single("convert", "--format", "docx", fail=True)
        self.assertFalse(self.out.exists())

    def test_request_id_sanitization(self):
        for body in [
            b'{"requestId":"unsafe\\nvalue-secret"}',
            b"<html>provider-secret</html>",
            b" " * 8193 + b'{"requestId":"body-secret"}',
        ]:
            self.respond("application/json", body, 500)
            self.assertIn(
                "HTTP 500", self.single("convert", "--format", "pdf", fail=True)
            )
        self.assertEqual(len(self.requests), 3)

    def test_limit(self):
        with patch.object(output, "MAX_BINARY", 4):
            self.single("convert", "--format", "pdf", fail=True)
        self.assertEqual(list(self.directory.iterdir()), [self.source])

    def test_http_errors_no_replay_or_leaks(self):
        for status in (201, 202, 307, 400, 429, 503):
            self.requests.clear()
            self.respond(
                "application/json",
                b'{"error":{"requestId":"safe-123","message":"body-secret"}}',
                status,
            )
            log = self.single("convert", "--format", "pdf", fail=True)
            self.assertIn(f"HTTP {status}", log)
            self.assertIn("safe-123", log)
            self.wire()
        self.assertFalse(self.out.exists())

    def test_no_timeout_retry(self):
        def timeout():
            raise httpx.ReadTimeout("provider-secret")

        self.response = timeout
        self.assertIn(
            "Do not retry", self.single("convert", "--format", "pdf", fail=True)
        )
        self.wire()
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
