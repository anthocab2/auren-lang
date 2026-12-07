"""Exercise the actual python -m auren process and its output channels."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="auren cli ")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def run_cli(
        self, *args: str, cwd: Path = ROOT,
        env_overrides: dict[str, str] | None = None,
    ):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(ROOT / "src")
        if env_overrides:
            environment.update(env_overrides)
        return subprocess.run(
            [sys.executable, "-m", "auren", *args],
            cwd=cwd,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )

    def write_source(self, source: str) -> Path:
        path = self.directory / "program with spaces.aur"
        path.write_text(source, encoding="utf-8")
        return path

    def assert_source_error(self, result, path, message, stdout=""):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, stdout)
        self.assertEqual(result.stderr, f"{path}: {message}\n")
        self.assertNotIn("Traceback", result.stderr)

    def test_health_example_from_checkout(self):
        result = self.run_cli("run", "examples/health.aur")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "75\n")
        self.assertEqual(result.stderr, "")

    def test_help(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage:", result.stdout)
        self.assertIn("run", result.stdout)
        self.assertEqual(result.stderr, "")

    def test_relative_utf8_path_from_another_working_directory(self):
        path = self.write_source("# vida: corazón, daño\r\nshow 7 / 2\r\n")
        result = self.run_cli("run", path.name, cwd=self.directory)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "3.5\n")
        self.assertEqual(result.stderr, "")

    def test_empty_and_comment_only_files(self):
        for source in ("", "\n# comment\n\n"):
            with self.subTest(source=source):
                result = self.run_cli("run", str(self.write_source(source)))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, "")

    def test_input_failures(self):
        invalid = self.directory / "invalid.aur"
        invalid.write_bytes(b"show 1\n\xff")
        cases = [self.directory / "missing.aur", self.directory, invalid]
        for path in cases:
            with self.subTest(path=path):
                result = self.run_cli("run", str(path))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith(
                    f"{path}: cannot read UTF-8 source: "
                ))
                self.assertTrue(result.stderr.endswith("\n"))
                self.assertNotIn("Traceback", result.stderr)
                self.assertNotRegex(result.stderr, r"at line \d+, column \d+")

    def test_lexer_error(self):
        path = self.write_source("show 1\nshow @")
        result = self.run_cli("run", str(path))
        self.assert_source_error(
            result, path, "Unexpected character '@' at line 2, column 6."
        )

    def test_parser_errors_and_unsupported_syntax(self):
        cases = [
            ("show 1\nlet hp =", "Expected an expression at line 2, column 9."),
            ("let hp = 1\n= 2", "Expected 'let', 'show', 'if', 'while', 'function', 'return', an assignment, or a call at line 2, column 1."),
            ("show 1.5.0", "Unexpected character '.' at line 1, column 9."),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                path = self.write_source(source)
                self.assert_source_error(self.run_cli("run", str(path)), path, message)

    def test_runtime_errors(self):
        cases = [
            ("show 1 / 0", "Division by zero at line 1, column 8."),
            ("show missing", "Undefined variable 'missing' at line 1, column 6."),
            (
                "let hp = 1\nlet hp = 2",
                "Variable 'hp' is already declared at line 2, column 5.",
            ),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                path = self.write_source(source)
                self.assert_source_error(self.run_cli("run", str(path)), path, message)

    def test_float_conversion_overflow_is_a_source_error(self):
        path = self.write_source(f"let large = {'9' * 400}\nshow large / 1")
        self.assert_source_error(
            self.run_cli("run", str(path)), path,
            "Numeric operation exceeds the floating-point range "
            "at line 2, column 12.",
        )

    @unittest.skipUnless(hasattr(sys, "set_int_max_str_digits"),
                         "Python has no integer string conversion limit")
    def test_integer_conversion_limits_are_source_errors(self):
        cases = [
            (
                f"show {'9' * 641}",
                "Integer literal exceeds the conversion limit at line 1, column 6.",
            ),
            (
                f"let large = {'9' * 400}\nshow large * large",
                "Integer result exceeds the output conversion limit "
                "at line 2, column 12.",
            ),
        ]
        for source, message in cases:
            with self.subTest(message=message):
                path = self.write_source(source)
                result = self.run_cli(
                    "run", str(path), env_overrides={"PYTHONINTMAXSTRDIGITS": "640"}
                )
                self.assert_source_error(result, path, message)

    def test_runtime_failure_preserves_previous_output_and_stops(self):
        path = self.write_source("show 75\nshow 1 / 0\nshow 999")
        self.assert_source_error(
            self.run_cli("run", str(path)), path,
            "Division by zero at line 2, column 8.", stdout="75\n",
        )

    def test_argument_errors_exit_nonzero(self):
        for args in ((), ("run",), ("unknown",)):
            with self.subTest(args=args):
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("usage:", result.stderr)
                self.assertIn("error:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
