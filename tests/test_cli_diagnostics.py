"""Test both real CLI processes and controlled failures at the CLI boundary."""

from contextlib import redirect_stderr, redirect_stdout
import errno
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from auren import cli


ROOT = Path(__file__).resolve().parents[1]
JSON = "--diagnostics-format=json"
COMBAT = "function damage()\n    return 12 / 0\nend\nshow damage()\n"


class CliDiagnosticTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="auren tests ")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "combat.aur"

    def invoke(self, *args, stdout=subprocess.PIPE, **env):
        return subprocess.run(
            [sys.executable, "-m", "auren", "run", *args],
            cwd=self.folder, env={**os.environ, "PYTHONPATH": str(ROOT / "src"), **env},
            stdout=stdout, stderr=subprocess.PIPE, text=True, encoding="utf-8", timeout=10,
        )

    def record(self, result, code, phase, status=1):
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertTrue(result.stderr.isascii())
        self.assertTrue(result.stderr.endswith("\n"))
        self.assertEqual(result.stderr.count("\n"), 1)
        data = json.loads(result.stderr)
        self.assertEqual(set(data), {"schema_version", "diagnostics"})
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(len(data["diagnostics"]), 1)
        d = data["diagnostics"][0]
        self.assertEqual(set(d), {"code", "phase", "severity", "message", "path",
                                  "location", "details", "call_chain"})
        self.assertEqual((d["code"], d["phase"], d["severity"]), (code, phase, "error"))
        return d

    def embedded(self, *flags, stream=None):
        err = StringIO()
        out = StringIO() if stream is None else stream
        with redirect_stderr(err), redirect_stdout(out):
            status = cli.main(["run", str(self.path), *flags])
        return subprocess.CompletedProcess([], status, None if stream else out.getvalue(), err.getvalue())

    def test_normative_json_exactly(self):
        self.path.write_text(COMBAT, encoding="utf-8")
        result = self.invoke("combat.aur", "--diagnostics-format", "json")
        self.record(result, "AUR-RUN-DIVISION-BY-ZERO", "runtime")
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, (
            '{"schema_version":1,"diagnostics":[{"code":"AUR-RUN-DIVISION-BY-ZERO",'
            '"phase":"runtime","severity":"error","message":"Division by zero",'
            '"path":"combat.aur","location":{"line":2,"column":15},"details":{},'
            '"call_chain":[{"function":"damage","location":{"line":4,"column":12}}]}]}\n'
        ))

    def test_default_and_explicit_human_format(self):
        self.path.write_text(COMBAT, encoding="utf-8")
        for flags in ([], ["--diagnostics-format", "human"]):
            result = self.invoke("combat.aur", *flags)
            self.assertEqual((result.returncode, result.stdout), (1, ""))
            self.assertEqual(result.stderr, (
                "combat.aur: Division by zero at line 2, column 15.\n"
                "Auren call chain (outermost first):\n  damage at line 4, column 12.\n"
            ))

    def test_success_emits_only_program_output(self):
        self.path.write_text("show true", encoding="utf-8")
        result = self.invoke(JSON, self.path.name)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "true\n", ""))

    def test_arguments_keep_argparse_exit_and_text(self):
        for flags in (["--diagnostics-format=csv"], [JSON, "--max-steps", "0"]):
            result = self.invoke("missing.aur", *flags)
            self.assertEqual((result.returncode, result.stdout), (2, ""))
            self.assertIn("usage:", result.stderr.lower())
            self.assertNotIn("schema_version", result.stderr)

    def test_step_limit_preserves_output(self):
        self.path.write_text("show 7\nshow 8", encoding="utf-8")
        result = self.invoke(self.path.name, JSON, "--max-steps", "1")
        self.assertEqual(result.stdout, "7\n")
        d = self.record(result, "AUR-LIMIT-STEPS", "limits")
        self.assertEqual(d["details"], {"limit": 1})
        self.assertEqual(d["location"], {"line": 2, "column": 6})

    def test_first_error_and_no_rollback(self):
        for source, code, phase, output in [
            ("show 1\nshow @\n?", "AUR-LEX-INVALID-CHARACTER", "lexer", ""),
            ("show 1\nshow", "AUR-PARSE-EXPECTED-EXPRESSION", "parser", ""),
            ('show 1\nshow "PRIVATE" * 3\nshow z', "AUR-RUN-ARITHMETIC-TYPE", "runtime", "1\n"),
        ]:
            self.path.write_text(source, encoding="utf-8")
            result = self.invoke(self.path.name, JSON)
            self.record(result, code, phase)
            self.assertEqual(result.stdout, output)
            self.assertNotIn("PRIVATE", result.stderr)

    def test_path_and_character_escaping(self):
        name = "a ñ.aur" if os.name == "nt" else 'a\n"ñ.aur'
        (self.folder / name).write_bytes('show 1\r\n\t☃'.encode())
        result = self.invoke("./" + name, JSON)
        d = self.record(result, "AUR-LEX-INVALID-CHARACTER", "lexer")
        self.assertEqual(d["path"], "./" + name)
        self.assertEqual(d["location"], {"line": 2, "column": 2})
        self.assertEqual(d["details"], {"character": "☃"})

    def test_read_failure_and_invalid_bytes(self):
        missing = self.invoke(self.path.name, JSON)
        d = self.record(missing, "AUR-IO-READ-FAILED", "io")
        self.assertEqual(d["details"], {"errno": errno.ENOENT})
        self.assertIsNone(d["location"])
        self.assertEqual(d["call_chain"], [])
        self.path.write_bytes(b"PRIVATE\xff")
        result = self.invoke(self.path.name, JSON)
        d = self.record(result, "AUR-IO-INVALID-UTF8", "io")
        self.assertEqual(d["details"], {"encoding": "utf-8"})
        self.assertIsNone(d["location"])
        self.assertNotIn("PRIVATE", result.stderr)
        self.assertNotIn("0xff", result.stderr)

    def test_read_failure_does_not_copy_os_message_into_json(self):
        with patch.object(cli.Path, "read_text", side_effect=OSError("PRIVATE")):
            result = self.embedded(JSON)
        d = self.record(result, "AUR-IO-READ-FAILED", "io")
        self.assertEqual(d["details"], {"errno": None})
        self.assertNotIn("PRIVATE", result.stderr)

    def test_output_encoding_failure(self):
        self.path.write_text('show "ñ"', encoding="utf-8")
        result = self.invoke(self.path.name, JSON, PYTHONIOENCODING="ascii:strict")
        d = self.record(result, "AUR-IO-WRITE-FAILED", "io")
        self.assertIsNone(d["location"])
        self.assertEqual(d["details"], {"errno": None})

    def test_stream_write_short_write_and_flush_failures(self):
        self.path.write_text("show 12", encoding="utf-8")
        for method, effect, number in [
            ("write", BrokenPipeError(errno.EPIPE, "PRIVATE"), errno.EPIPE),
            ("write", ValueError("PRIVATE"), None), ("write", None, None),
            ("flush", OSError(errno.ENOSPC, "PRIVATE"), errno.ENOSPC),
        ]:
            out = StringIO()
            with patch.object(out, method, side_effect=effect, return_value=0):
                result = self.embedded(JSON, stream=out)
            self.assertFalse(out.closed)
            d = self.record(result, "AUR-IO-WRITE-FAILED", "io")
            self.assertEqual(d["details"], {"errno": number})
            self.assertNotIn("PRIVATE", result.stderr)

    @unittest.skipUnless(sys.platform.startswith("linux") and Path("/dev/full").is_char_device(),
                         "requires the Linux full device")
    def test_buffered_output_failure_has_no_shutdown_trace(self):
        self.path.write_text("show 7", encoding="utf-8")
        with open("/dev/full", "wb") as sink:
            result = self.invoke(self.path.name, JSON, stdout=sink)
        d = self.record(result, "AUR-IO-WRITE-FAILED", "io")
        self.assertEqual(d["details"], {"errno": errno.ENOSPC})

    def test_unexpected_errors_are_opaque_even_for_oserror(self):
        self.path.write_text("show 1", encoding="utf-8")
        for error in (OSError("PRIVATE"), RuntimeError("PRIVATE")):
            with patch.object(cli, "tokenize", side_effect=error):
                result = self.embedded(JSON)
                human = self.embedded()
            self.assertEqual((human.returncode, human.stdout, human.stderr),
                             (3, "", "Internal Auren error\n"))
            d = self.record(result, "AUR-INTERNAL-FAULT", "internal", 3)
            self.assertEqual(d["path"], str(self.path))
            self.assertEqual(d["message"], "Internal Auren error")
            self.assertEqual((d["details"], d["location"], d["call_chain"]), ({}, None, []))
            self.assertNotIn("PRIVATE", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_diagnostic_stream_failure_does_not_report_success(self):
        self.path.write_text("show 1 / 0", encoding="utf-8")
        closed = StringIO()
        closed.close()
        with redirect_stderr(closed), redirect_stdout(StringIO()) as out:
            self.assertEqual(cli.main(["run", str(self.path), JSON]), 1)
            self.assertEqual(out.getvalue(), "")

    def test_call_depth_is_distinct_from_host_recursion(self):
        self.path.write_text("function f()\nf()\nend\nf()", encoding="utf-8")
        d = self.record(self.invoke(self.path.name, JSON), "AUR-LIMIT-CALL-DEPTH", "limits")
        self.assertEqual(d["details"], {"limit": 64})
        self.assertEqual(len(d["call_chain"]), 64)

    def test_process_control_is_not_intercepted(self):
        self.path.write_text("show 1", encoding="utf-8")
        for signal in (KeyboardInterrupt, SystemExit):
            with patch.object(cli, "tokenize", side_effect=signal), self.assertRaises(signal):
                self.embedded(JSON)

    @unittest.skipUnless(hasattr(sys, "get_int_max_str_digits"), "requires integer conversion limit")
    def test_integer_conversion_limits(self):
        for expr, suffix in [("9" * 641, "LITERAL"), ("9" * 400 + " * " + "9" * 400, "OUTPUT")]:
            self.path.write_text("show " + expr, encoding="utf-8")
            result = self.invoke(self.path.name, JSON, PYTHONINTMAXSTRDIGITS="640")
            d = self.record(result, "AUR-LIMIT-INTEGER-" + suffix, "limits")
            self.assertEqual(d["details"], {})
            self.assertNotIn("99999", result.stderr)

    def test_host_recursion_at_different_boundaries(self):
        deep = "+".join(["1"] * 2000)
        for source, operation, output in [
            ("show " + "(" * 2000 + "1" + ")" * 2000, "parse", ""),
            ("show 42\nshow " + deep, "interpret", "42\n"),
            ("function f()\nreturn " + deep + "\nend\nshow f()", "call", ""),
        ]:
            with self.subTest(operation=operation):
                self.path.write_text(source, encoding="utf-8")
                result = self.invoke(self.path.name, JSON)
                self.assertEqual(result.stdout, output)
                d = self.record(result, "AUR-LIMIT-HOST-RECURSION", "limits")
                self.assertEqual(d["details"], {"operation": operation})
                if operation == "call":
                    self.assertEqual(d["location"], {"line": 4, "column": 7})
                    self.assertEqual(d["call_chain"], [{"function": "f", "location": d["location"]}])
                else:
                    self.assertIsNone(d["location"])
                    self.assertEqual(d["call_chain"], [])
