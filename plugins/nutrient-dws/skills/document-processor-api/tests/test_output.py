"""Offline Processor publication checks. Run with python tests/test_output.py."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.lib.output import UserError, preflight, staging


class OutputTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = Path(directory.name) / "result.pdf"

    def test_competing_writer_keeps_both_files(self):
        preflight(self.target)
        with self.assertRaises(UserError) as error:
            with staging(self.target) as staged:
                staged.write_bytes(b"paid result")
                self.target.write_bytes(b"other writer")
        self.assertIn(str(staged), str(error.exception))
        self.assertEqual(staged.read_bytes(), b"paid result")
        self.assertEqual(self.target.read_bytes(), b"other writer")
        if os.name == "posix":
            self.assertEqual(staged.stat().st_mode & 0o077, 0)

    def test_success_removes_staging_file(self):
        with staging(self.target) as staged:
            staged.write_bytes(b"paid result")
        self.assertFalse(staged.exists())
        self.assertEqual(self.target.read_bytes(), b"paid result")

    def test_validation_failure_removes_invalid_file(self):
        with self.assertRaisesRegex(UserError, "invalid"):
            with staging(self.target) as staged:
                staged.write_bytes(b"invalid")
                raise UserError("invalid response")
        self.assertFalse(staged.exists())
        self.assertFalse(self.target.exists())

    def test_preflight_checks_secondary_volume(self):
        secondary = self.target.parent / "other" / "plain.txt"
        with patch.object(os, "link", side_effect=[None, OSError("unsupported")]):
            with self.assertRaisesRegex(UserError, "hard links"):
                preflight(self.target, secondary)
        self.assertEqual(list(secondary.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
