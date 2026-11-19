"""Execute real Auren source through the lexer, parser, and interpreter."""

from io import StringIO
from pathlib import Path
import sys
import unittest

from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import tokenize
from auren.parser import Parser


ROOT = Path(__file__).resolve().parents[1]


def parse_source(source: str):
    return Parser(tokenize(source)).parse()


def run_source(source: str) -> str:
    output = StringIO()
    Interpreter(output).run(parse_source(source))
    return output.getvalue()


class InterpreterTests(unittest.TestCase):
    def test_health_example(self):
        source = (ROOT / "examples" / "health.aur").read_text(encoding="utf-8")
        self.assertEqual(run_source(source), "75\n")

    def test_precedence_grouping_and_left_association(self):
        cases = [
            ("2 + 3 * 4", "14\n"),
            ("(2 + 3) * 4", "20\n"),
            ("10 - 3 - 2", "5\n"),
            ("24 / 3 / 2", "4.0\n"),
        ]
        for expression, expected in cases:
            with self.subTest(expression=expression):
                self.assertEqual(run_source(f"show {expression}"), expected)

    def test_integer_operations_preserve_integer_output(self):
        self.assertEqual(
            run_source("show 2 + 3\nshow 2 - 8\nshow -3 * 4"),
            "5\n-6\n-12\n",
        )

    def test_real_division_and_later_float_arithmetic(self):
        self.assertEqual(
            run_source(
                "show 7 / 2\n"
                "show 8 / 2\n"
                "let half = 7 / 2\n"
                "show half + 1\n"
                "show half - 1\n"
                "show half * 2\n"
                "show half / 2\n"
                "show -half\n"
                "show +half"
            ),
            "3.5\n4.0\n4.5\n2.5\n7.0\n1.75\n-3.5\n3.5\n",
        )

    def test_unary_signs_and_negative_values(self):
        self.assertEqual(
            run_source(
                "show -5 * +2\nshow -(2 + 3)\nshow --5\n"
                "show 7 / -2\nshow +(-4)"
            ),
            "-10\n-5\n5\n-3.5\n-4\n",
        )

    def test_declarations_can_reference_previous_values(self):
        self.assertEqual(
            run_source(
                "let health = 100\nlet damage = 25\n"
                "let remaining = health - damage\nshow remaining"
            ),
            "75\n",
        )

    def test_runtime_errors_report_the_relevant_token(self):
        cases = [
            (
                "show 1\nshow 7 / (2 - 2)",
                "Division by zero at line 2, column 8.",
                "/", 2, 8,
            ),
            (
                "let zero = 0 / 2\nshow 1 / zero",
                "Division by zero at line 2, column 8.",
                "/", 2, 8,
            ),
            (
                "let health = 100\nshow health + missing",
                "Undefined variable 'missing' at line 2, column 15.",
                "missing", 2, 15,
            ),
            (
                "let health = 100\nlet health = 25",
                "Variable 'health' is already declared at line 2, column 5.",
                "health", 2, 5,
            ),
            (
                "let health = health + 1",
                "Undefined variable 'health' at line 1, column 14.",
                "health", 1, 14,
            ),
        ]
        for source, message, lexeme, line, column in cases:
            with self.subTest(source=source):
                with self.assertRaises(AurenRuntimeError) as raised:
                    run_source(source)
                error = raised.exception
                self.assertEqual(str(error), message)
                self.assertEqual(error.token.lexeme, lexeme)
                self.assertEqual((error.line, error.column), (line, column))

    def test_float_conversion_overflow_has_source_location(self):
        for operator in ("/", "+", "-", "*"):
            with self.subTest(operator=operator):
                source = f"let large = {'9' * 400}\nshow large {operator} (1 / 2)"
                with self.assertRaises(AurenRuntimeError) as raised:
                    run_source(source)
                self.assertEqual(str(raised.exception),
                    "Numeric operation exceeds the floating-point range "
                    "at line 2, column 12.")

    @unittest.skipUnless(hasattr(sys, "set_int_max_str_digits"),
                         "Python has no integer string conversion limit")
    def test_integer_literal_conversion_limit_has_source_location(self):
        previous = sys.get_int_max_str_digits()
        self.addCleanup(sys.set_int_max_str_digits, previous)
        sys.set_int_max_str_digits(640)
        with self.assertRaises(AurenRuntimeError) as raised:
            run_source(f"show {'9' * 641}")
        self.assertEqual(str(raised.exception),
            "Integer literal exceeds the conversion limit at line 1, column 6.")

    @unittest.skipUnless(hasattr(sys, "set_int_max_str_digits"),
                         "Python has no integer string conversion limit")
    def test_integer_output_conversion_limit_has_source_location(self):
        previous = sys.get_int_max_str_digits()
        self.addCleanup(sys.set_int_max_str_digits, previous)
        sys.set_int_max_str_digits(640)
        declaration = f"let large = {'9' * 400}\n"
        self.assertEqual(
            run_source(declaration + "show large * large - large * large"), "0\n"
        )
        with self.assertRaises(AurenRuntimeError) as raised:
            run_source(declaration + "show large * large")
        self.assertEqual(str(raised.exception),
            "Integer result exceeds the output conversion limit "
            "at line 2, column 12.")

    def test_empty_source_comments_and_blank_lines_have_no_output(self):
        for source in ("", "\n\n", "# comment", "\r\n# comment\r\n  \t\r\n"):
            with self.subTest(source=source):
                self.assertEqual(run_source(source), "")

    def test_reusing_interpreter_starts_with_a_clean_environment(self):
        output = StringIO()
        interpreter = Interpreter(output)
        program = parse_source("let health = 100\nshow health")
        interpreter.run(program)
        interpreter.run(program)
        self.assertEqual(output.getvalue(), "100\n100\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'health'"):
            interpreter.run(parse_source("show health"))

    def test_runtime_failure_stops_remaining_statements(self):
        output = StringIO()
        interpreter = Interpreter(output)
        with self.assertRaises(AurenRuntimeError):
            interpreter.run(parse_source(
                "let health = 100\nshow health\nshow 1 / 0\nshow 999"
            ))
        self.assertEqual(output.getvalue(), "100\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'health'"):
            interpreter.run(parse_source("show health"))
        interpreter.run(parse_source("let health = 25\nshow health"))
        self.assertEqual(output.getvalue(), "100\n25\n")


if __name__ == "__main__":
    unittest.main()
