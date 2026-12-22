#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pytest>=8.0"]
# ///

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import common


def _clear_keys(monkeypatch):
    monkeypatch.delenv("NUTRIENT_EXTRACT_API_KEY", raising=False)
    monkeypatch.delenv("NUTRIENT_API_KEY", raising=False)


def test_resolve_extract_key_prefers_extract_key(monkeypatch):
    monkeypatch.setenv("NUTRIENT_EXTRACT_API_KEY", "extract-key")
    monkeypatch.setenv("NUTRIENT_API_KEY", "fallback-key")

    assert common.resolve_extract_key() == "extract-key"


def test_resolve_extract_key_uses_fallback(monkeypatch):
    _clear_keys(monkeypatch)
    monkeypatch.setenv("NUTRIENT_API_KEY", "fallback-key")

    assert common.resolve_extract_key() == "fallback-key"


def test_resolve_extract_key_raises_when_both_unset(monkeypatch):
    _clear_keys(monkeypatch)

    with pytest.raises(RuntimeError, match="NUTRIENT_EXTRACT_API_KEY is not set"):
        common.resolve_extract_key()


def test_resolve_extract_key_raises_when_extract_key_is_empty(monkeypatch):
    monkeypatch.setenv("NUTRIENT_EXTRACT_API_KEY", "")
    monkeypatch.setenv("NUTRIENT_API_KEY", "fallback-key")

    with pytest.raises(RuntimeError, match="is set but empty"):
        common.resolve_extract_key()


def test_create_client_uses_resolved_key(monkeypatch):
    calls = []

    class FakeNutrientClient:
        def __init__(self, **kwargs):
            calls.append(kwargs)

    fake_module = types.ModuleType("nutrient_dws")
    fake_module.NutrientClient = FakeNutrientClient
    monkeypatch.setitem(sys.modules, "nutrient_dws", fake_module)
    monkeypatch.setenv("NUTRIENT_EXTRACT_API_KEY", "extract-key")
    monkeypatch.setenv("NUTRIENT_API_KEY", "fallback-key")

    http = object()
    common.create_client(http)

    assert calls == [{"api_key": "extract-key", "httpx_client": http, "max_retries": 0}]


def test_create_client_raises_when_extract_key_is_empty(monkeypatch):
    monkeypatch.setenv("NUTRIENT_EXTRACT_API_KEY", "")
    monkeypatch.setenv("NUTRIENT_API_KEY", "fallback-key")

    with pytest.raises(RuntimeError, match="is set but empty"):
        common.create_client()


def test_output_recovery_on_failed_link(tmp_path, monkeypatch):
    out = tmp_path / "parse.md"
    common.prepare_output(out)

    def fail_link(*args):
        raise OSError("quota exceeded")

    monkeypatch.setattr(common.os, "link", fail_link)
    with pytest.raises(RuntimeError) as exc:
        common.write_output(out, "private document")
    [saved] = tmp_path.iterdir()
    assert saved != out and str(saved) in str(exc.value)
    assert saved.read_text(encoding="utf-8") == "private document"
    assert "private document" not in str(exc.value)
    with pytest.raises(ValueError, match="hard links"):
        common.prepare_output(out)
    assert list(tmp_path.iterdir()) == [saved]


def test_preflight_checks_actual_destination_and_preserves_collision(tmp_path, monkeypatch):
    existing = []

    def collide(source, dest):
        assert source.parent == dest.parent == tmp_path
        dest.write_bytes(b"someone else's file")
        existing.append(dest)
        raise FileExistsError

    monkeypatch.setattr(common.os, "link", collide)
    with pytest.raises(ValueError, match="hard links"):
        common.prepare_output(tmp_path / "result.json")
    assert list(tmp_path.iterdir()) == existing
    assert existing[0].read_bytes() == b"someone else's file"


def test_cleanup_error_after_success_warns_without_failing(tmp_path, monkeypatch, capsys):
    out = tmp_path / "parse.md"

    def deny_cleanup(path):
        raise PermissionError

    monkeypatch.setattr(common.os, "unlink", deny_cleanup)
    common.write_output(out, "complete")
    [leftover] = set(tmp_path.iterdir()) - {out}
    assert leftover.samefile(out) and out.read_text(encoding="utf-8") == "complete"
    warning = capsys.readouterr().err
    assert str(out) in warning and str(leftover) in warning and "Do not retry" in warning


def test_incomplete_output_is_removed(tmp_path, monkeypatch):
    def fail_sync(fd):
        raise OSError("disk full")

    monkeypatch.setattr(common.os, "fsync", fail_sync)
    with pytest.raises(OSError, match="disk full"):
        common.write_output(tmp_path / "parse.md", "partial")
    assert not list(tmp_path.iterdir())


def test_successful_output_removes_staging_file(tmp_path):
    out = tmp_path / "parse.md"
    common.prepare_output(out)
    common.write_output(out, "complete")
    assert list(tmp_path.iterdir()) == [out]
    assert out.read_text(encoding="utf-8") == "complete"


def test_redact_replaces_key_everywhere():
    assert (
        common.redact("key-secret then key-secret again", "key-secret")
        == "[REDACTED] then [REDACTED] again"
    )


@pytest.mark.parametrize("key", [None, "not-present"])
def test_redact_is_noop_when_key_is_none_or_absent(key):
    text = "safe error text"

    assert common.redact(text, key) == text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
