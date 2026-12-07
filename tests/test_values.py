"""AUR-005 literals, strict boolean logic, short circuit, and real CLI tests."""

from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from auren.ast_nodes import Binary, Call, Number, String, Unary
from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import LexerError, tokenize
from auren.parser import Parser, ParserError
from auren.tokens import TokenType


ROOT = Path(__file__).resolve().parents[1]


def parse(source):
    return Parser(tokenize(source)).parse()


def execute(source, **options):
    output = StringIO()
    Interpreter(output, **options).run(parse(source))
    return output.getvalue()


class ValueLexerTests(unittest.TestCase):
    def test_decimal_lexemes_signs_and_positions(self):
        tokens = tokenize("show -12.5 + 0.5\nshow 100.0")
        self.assertEqual(
            [(t.type, t.lexeme, t.line, t.column) for t in tokens],
            [(TokenType.SHOW, "show", 1, 1),
             (TokenType.MINUS, "-", 1, 6),
             (TokenType.NUMBER, "12.5", 1, 7),
             (TokenType.PLUS, "+", 1, 12),
             (TokenType.NUMBER, "0.5", 1, 14),
             (TokenType.NEWLINE, "\n", 1, 17),
             (TokenType.SHOW, "show", 2, 1),
             (TokenType.NUMBER, "100.0", 2, 6),
             (TokenType.EOF, "", 2, 11)],
        )

    def test_invalid_decimal_formats_have_locations(self):
        cases = [
            (".5", "Unexpected character '.' at line 1, column 6."),
            ("1.", "Expected digits after decimal point at line 1, column 8."),
            ("1.a", "Expected digits after decimal point at line 1, column 8."),
            ("1..0", "Expected digits after decimal point at line 1, column 8."),
            ("1.2.3", "Unexpected character '.' at line 1, column 9."),
            ("1e2", "Exponents are not supported at line 1, column 7."),
            ("1.0E-2", "Exponents are not supported at line 1, column 9."),
            ("١.٥", "Unexpected character '١' at line 1, column 6."),
            ("1.٥", "Expected digits after decimal point at line 1, column 8."),
        ]
        for literal, expected in cases:
            with self.subTest(literal=literal):
                with self.assertRaises(LexerError) as raised:
                    tokenize("show " + literal)
                self.assertEqual(str(raised.exception), expected)

    def test_logic_keywords_only_match_whole_names(self):
        tokens = tokenize('and or not candy origin nothing AND or2 _not "and or not #"')
        self.assertEqual([t.type for t in tokens[:3]],
                         [TokenType.AND, TokenType.OR, TokenType.NOT])
        self.assertTrue(all(t.type == TokenType.IDENTIFIER for t in tokens[3:9]))
        self.assertEqual(tokens[9].type, TokenType.STRING)
        self.assertEqual(tokens[9].lexeme, '"and or not #"')
        self.assertEqual([(t.line, t.column) for t in tokens[:3]], [(1, 1), (1, 5), (1, 8)])

    def test_unicode_string_keeps_original_lexeme_and_source_columns(self):
        literal = r'"骑士#\n\"ok\""'
        line = "let label = " + literal
        tokens = tokenize(line + "\nshow label")
        token = tokens[3]
        self.assertEqual((token.type, token.lexeme, token.line, token.column),
                         (TokenType.STRING, literal, 1, 13))
        self.assertEqual((tokens[4].line, tokens[4].column), (1, len(line) + 1))
        self.assertEqual((tokens[5].line, tokens[5].column), (2, 1))

    def test_hash_inside_string_does_not_start_comment(self):
        tokens = tokenize('show "# not a comment" # actual comment\r\nshow "é"')
        self.assertEqual([t.lexeme for t in tokens],
                         ["show", '"# not a comment"', "\n", "show", '"é"', ""])
        self.assertEqual((tokens[4].line, tokens[4].column), (2, 6))

    def test_unknown_escapes_point_to_backslash(self):
        for escape in ("q", "u", "0", "'"):
            with self.subTest(escape=escape):
                with self.assertRaises(LexerError) as raised:
                    tokenize('show "a\\' + escape + '"')
                self.assertEqual(str(raised.exception),
                                 f"Unknown string escape {escape!r} at line 1, column 8.")

    def test_unterminated_strings_point_to_opening_quote(self):
        for source in ('show "abc', 'show "abc\\', 'show "abc\\"'):
            with self.subTest(source=source):
                with self.assertRaises(LexerError) as raised:
                    tokenize(source)
                self.assertEqual(str(raised.exception),
                                 "Unterminated string at line 1, column 6.")

    def test_physical_newlines_in_strings_are_rejected(self):
        for ending in ("\n", "\r\n", "\r"):
            for slash, column in (("", 8), ("\\", 9)):
                with self.subTest(ending=ending, slash=slash):
                    with self.assertRaises(LexerError) as raised:
                        tokenize('show "a' + slash + ending + 'b"')
                    self.assertEqual(str(raised.exception),
                                     f"Physical newline in string at line 1, column {column}.")


class ValueParserTests(unittest.TestCase):
    def test_new_literals_use_existing_number_and_new_string_nodes(self):
        statements = parse('let x = 1.25\nshow "ok"').statements
        self.assertIsInstance(statements[0].value, Number)
        self.assertEqual(statements[0].value.token.lexeme, "1.25")
        self.assertIsInstance(statements[1].expression, String)
        self.assertEqual(statements[1].expression.token.lexeme, '"ok"')

    def test_precedence_ast_from_or_down_to_calls(self):
        root = parse("show true or false and not 1 + 2 * -3 == f()").statements[0].expression
        self.assertIsInstance(root, Binary)
        self.assertEqual(root.operator.type, TokenType.OR)
        self.assertEqual(root.right.operator.type, TokenType.AND)
        negation = root.right.right
        self.assertIsInstance(negation, Unary)
        self.assertEqual(negation.operator.type, TokenType.NOT)
        comparison = negation.operand
        self.assertEqual(comparison.operator.type, TokenType.EQUAL_EQUAL)
        self.assertEqual(comparison.left.operator.type, TokenType.PLUS)
        self.assertEqual(comparison.left.right.operator.type, TokenType.STAR)
        self.assertEqual(comparison.left.right.right.operator.type, TokenType.MINUS)
        self.assertIsInstance(comparison.right, Call)

    def test_comparison_chains_still_fail_inside_logic(self):
        for source in ("show not 1 < 2 < 3", "show true and 1 == 2 == false",
                       "show false or 1 < 2 >= 3"):
            with self.subTest(source=source):
                with self.assertRaisesRegex(ParserError, "Chained comparisons are not supported"):
                    parse(source)

    def test_missing_operands_and_non_call_statements(self):
        cases = [
            ("show true and", "Expected an expression at line 1, column 14."),
            ("show false or", "Expected an expression at line 1, column 14."),
            ("show not", "Expected an expression at line 1, column 9."),
            ('show "x" +', "Expected an expression at line 1, column 11."),
            ('"x"', "Only calls may be used as expression statements at line 1, column 1."),
            ("not true", "Only calls may be used as expression statements at line 1, column 1."),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                with self.assertRaises(ParserError) as raised:
                    parse(source)
                self.assertEqual(str(raised.exception), expected)

    def test_skipped_operands_still_parse_before_any_execution(self):
        output = StringIO()
        for source in ("show 7\nshow false and (1 + )",
                       'show 7\nshow true or "bad\\q"'):
            with self.subTest(source=source):
                with self.assertRaises((ParserError, LexerError)):
                    Interpreter(output).run(parse(source))
                self.assertEqual(output.getvalue(), "")


class ValueExecutionTests(unittest.TestCase):
    def test_basic_values_example(self):
        source = (ROOT / "examples/basic_values.aur").read_text(encoding="utf-8")
        self.assertEqual(execute(source), "Knight: ready\n87.5\ntrue\n")

    def test_decimal_arithmetic_mixes_numbers_and_preserves_float_output(self):
        self.assertEqual(execute(
            "show 100.0 - 12.5\nshow -0.5 * 2 + 3\nshow 1 + 0.25\n"
            "show 1.0 == 1\nshow 00.50\nshow +8.0 / 2\nshow 2 * 3"
        ), "87.5\n2.0\n1.25\ntrue\n0.5\n4.0\n6\n")

    def test_decimal_float_precision_and_range_follow_host(self):
        self.assertEqual(execute("show 0.1 + 0.2"), "0.30000000000000004\n")
        self.assertEqual(execute("show " + "9" * 400 + ".0"), "inf\n")

    def test_all_string_escapes_unicode_and_raw_output(self):
        self.assertEqual(execute(r'show "Ñ骑士🗡#\"\\\n\r\t"'), 'Ñ骑士🗡#"\\\n\r\t\n')
        self.assertEqual(execute(r'show "\\n"'), "\\n\n")
        self.assertEqual(execute('show ""'), "\n")

    def test_string_concatenation_equality_and_no_unicode_normalization(self):
        self.assertEqual(execute(
            'let label = "Knight"\nshow label + ": " + "ready"\n'
            'show "" + "é"\nshow "骑士" == "骑士"\nshow "A" != "a"\n'
            'show "é" == "é"'
        ), "Knight: ready\né\ntrue\ntrue\nfalse\n")

    def test_string_arithmetic_order_and_mixed_addition_are_errors(self):
        prefix = "function f()\nend\n"
        expressions = ['+"x"', '-"x"']
        for operator in ("-", "*", "/", "<", "<=", ">", ">="):
            expressions.append(f'"x" {operator} "y"')
        for value in ("1", "1.0", "true", "null", "f"):
            expressions.extend((f'"x" + {value}', f'{value} + "x"'))
        for expression in expressions:
            with self.subTest(expression=expression):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute(prefix + "show " + expression)
                self.assertEqual(raised.exception.line, 3)
                self.assertNotIn("FunctionValue", str(raised.exception))
                self.assertNotIn("Traceback", str(raised.exception))

    def test_string_equality_rejects_all_other_types_in_both_orders(self):
        for operator in ("==", "!="):
            for value in ("1", "1.0", "true", "false", "null", "f"):
                for expression in (f'"x" {operator} {value}', f'{value} {operator} "x"'):
                    with self.subTest(expression=expression):
                        with self.assertRaises(AurenRuntimeError) as raised:
                            execute("function f()\nend\nshow " + expression)
                        self.assertEqual(raised.exception.token.lexeme, operator)
                        self.assertEqual(raised.exception.line, 3)
                        self.assertNotIn("FunctionValue", str(raised.exception))

    def test_boolean_logic_truth_tables(self):
        for left in (False, True):
            for right in (False, True):
                for operator, expected in (("and", left and right), ("or", left or right)):
                    with self.subTest(left=left, right=right, operator=operator):
                        source = f"show {str(left).lower()} {operator} {str(right).lower()}"
                        self.assertEqual(execute(source), str(expected).lower() + "\n")

    def test_logic_precedence_repeated_not_and_calls(self):
        self.assertEqual(execute(
            "function number()\nreturn 1.5\nend\n"
            "show true or false and false\nshow not 1 < 2\n"
            "show not not true\nshow not not not false\n"
            "show 1 + 2 * 3 == 7 and 8 / 2 >= 4 or false\n"
            "show not false and false or true\nshow not -number() == -1.5"
        ), "true\nfalse\ntrue\ntrue\ntrue\ntrue\nfalse\n")

    def test_short_circuit_skips_undefined_names_and_division_by_zero(self):
        self.assertEqual(execute(
            "show false and missing\nshow true or missing\n"
            "show false and (1 / 0 == 0)\nshow true or (1 / 0 == 0)\n"
            'show false and "not boolean"\nshow true or null'
        ), "false\ntrue\nfalse\ntrue\nfalse\ntrue\n")
        for source, message in [
            ("show true and missing", "Undefined variable 'missing'"),
            ("show false or (1 / 0 == 0)", "Division by zero"),
        ]:
            with self.subTest(source=source):
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    execute(source)

    def test_side_effects_are_once_left_to_right_and_only_when_selected(self):
        self.assertEqual(execute(
            "let trace = 0\nfunction mark(value, digit)\n"
            "trace = trace * 10 + digit\nreturn value\nend\n"
            "show mark(false, 1) and mark(true, 2)\n"
            "show mark(true, 3) or mark(false, 4)\n"
            "show mark(true, 5) and mark(false, 6)\n"
            "show mark(false, 7) or mark(true, 8)\nshow trace"
        ), "false\ntrue\nfalse\ntrue\n135678\n")

    def test_invalid_left_boolean_fails_before_right_side_effects(self):
        for operator in ("and", "or"):
            for value in ("0", "1", "0.0", '""', '"x"', "null", "f"):
                with self.subTest(operator=operator, value=value):
                    output = StringIO()
                    runner = Interpreter(output)
                    source = (
                        "let trace = 0\nfunction f()\ntrace = 99\nshow 999\nreturn true\nend\n"
                        f"show {value} {operator} f()"
                    )
                    with self.assertRaises(AurenRuntimeError) as raised:
                        runner.run(parse(source))
                    self.assertIn(f"Logical '{operator}' requires booleans", str(raised.exception))
                    self.assertEqual(raised.exception.token.lexeme, operator)
                    self.assertEqual(runner._globals["trace"], 0)
                    self.assertEqual(output.getvalue(), "")

    def test_evaluated_right_and_not_require_actual_booleans(self):
        for value in ("0", "1.0", '""', '"x"', "null", "f"):
            for expression in (f"true and {value}", f"false or {value}", f"not {value}"):
                with self.subTest(expression=expression):
                    with self.assertRaisesRegex(AurenRuntimeError, "Logical"):
                        execute("function f()\nend\nshow " + expression)
        for source in ('if ""\nend', 'while "x"\nend', "if 1.0\nend"):
            with self.subTest(source=source):
                with self.assertRaisesRegex(AurenRuntimeError, "condition must be a boolean"):
                    execute(source)

    def test_logical_type_failure_retains_rhs_function_effects_without_rollback(self):
        runner = Interpreter(StringIO())
        with self.assertRaisesRegex(AurenRuntimeError, "Logical 'and' requires booleans"):
            runner.run(parse(
                "let x = 7\nfunction change()\nx = 99\nreturn 1.0\nend\n"
                "x = true and change()"
            ))
        self.assertEqual(runner._globals["x"], 99)
        self.assertEqual(runner._call_stack, [])

    def test_new_values_pass_through_functions_and_scoped_control_flow(self):
        self.assertEqual(execute(
            'function append(label, n)\nreturn label + ": ready"\nend\n'
            'let label = "Knight"\nlet n = 0.0\n'
            "while n < 2.0 and not false\n"
            'let label = "Local"\nif n == 0 or false\nshow append(label, n)\nend\n'
            "n = n + 1.0\nend\nshow label\nshow n"
        ), "Local: ready\nKnight\n2.0\n")

    def test_runs_remain_isolated_after_new_value_errors(self):
        output = StringIO()
        runner = Interpreter(output)
        runner.run(parse('let label = "Knight"\nshow label'))
        with self.assertRaisesRegex(AurenRuntimeError, "Arithmetic requires numbers"):
            runner.run(parse('let label = "Other"\nshow label - "x"'))
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'label'"):
            runner.run(parse("show label"))
        runner.run(parse('show "Clean"'))
        self.assertEqual(output.getvalue(), "Knight\nClean\n")


class LogicBudgetTests(unittest.TestCase):
    def test_operators_and_skipped_calls_add_no_expression_steps(self):
        for source, expected in [
            ("show not not true", "true\n"),
            ("show false and missing()", "false\n"),
            ("show true or missing()", "true\n"),
            ("show 1.0 + 2.0 == 3 and not false", "true\n"),
        ]:
            with self.subTest(source=source):
                self.assertEqual(execute(source, max_steps=1), expected)

    def test_only_executed_invocations_and_their_bodies_consume_steps(self):
        prefix = "function f()\nreturn true\nend\n"
        self.assertEqual(execute(prefix + "show false and f()\nshow true or f()", max_steps=3),
                         "false\ntrue\n")
        source = prefix + "show true and f()\nshow false or f()"
        self.assertEqual(execute(source, max_steps=7), "true\ntrue\n")
        output = StringIO()
        with self.assertRaises(AurenRuntimeError) as raised:
            Interpreter(output, max_steps=6).run(parse(source))
        self.assertEqual(output.getvalue(), "true\n")
        self.assertEqual(str(raised.exception),
                         "Step limit exceeded at line 2, column 1.\n"
                         "Auren call chain (outermost first):\n  f at line 5, column 16.")

    def test_step_budget_restarts_after_logical_errors_and_exhaustion(self):
        output = StringIO()
        runner = Interpreter(output, max_steps=1)
        for source in ('show 0 and missing()', 'show "a"\nshow "b"'):
            with self.subTest(source=source):
                with self.assertRaises(AurenRuntimeError):
                    runner.run(parse(source))
                runner.run(parse("show true or missing()"))
                self.assertEqual(runner._call_stack, [])
        self.assertEqual(output.getvalue(), "true\na\ntrue\n")


class ValueCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="auren-values-", dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "values.aur"

    def run_cli(self, path, *options):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(ROOT / "src")
        return subprocess.run(
            [sys.executable, "-m", "auren", "run", str(path), *options],
            cwd=ROOT, env=environment, capture_output=True, timeout=5, check=False,
        )

    def source_cli(self, source, *options):
        self.path.write_text(source, encoding="utf-8")
        return self.run_cli(self.path, *options)

    def test_basic_values_exact_output_and_sufficient_budget(self):
        for options in ((), ("--max-steps", "7")):
            with self.subTest(options=options):
                result = self.run_cli(ROOT / "examples/basic_values.aur", *options)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, b"Knight: ready\n87.5\ntrue\n", b""))

    def test_unicode_and_escape_bytes_are_not_quoted_or_normalized(self):
        result = self.source_cli(r'show "骑士#\"\\\n\r\t"')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, '骑士#"\\\n\r\t\n'.encode("utf-8"), b""))

    def test_short_circuit_does_not_enter_infinite_function(self):
        result = self.source_cli(
            "function forever()\nwhile true\nend\nend\n"
            "show false and forever()\nshow true or forever()",
            "--max-steps", "3",
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, b"false\ntrue\n", b""))

    def test_lexer_and_runtime_errors_have_exact_paths_and_locations(self):
        cases = [
            ('show 7\nshow 1.', "Expected digits after decimal point at line 2, column 8.", b""),
            ('show 7\nshow "a\\q"', "Unknown string escape 'q' at line 2, column 8.", b""),
            ('show 7\nshow "a" - "b"', "Arithmetic requires numbers at line 2, column 10.", b"7\n"),
            ('show 7\nshow "a" == 1', "String equality requires two strings at line 2, column 10.", b"7\n"),
            ("show 7\nshow not 1", "Logical 'not' requires a boolean at line 2, column 6.", b"7\n"),
            ("show 7\nshow 1 and missing()", "Logical 'and' requires booleans at line 2, column 8.", b"7\n"),
            ("show 7\nshow false or 0", "Logical 'or' requires booleans at line 2, column 12.", b"7\n"),
        ]
        for source, message, stdout in cases:
            with self.subTest(source=source):
                result = self.source_cli(source)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (1, stdout, f"{self.path}: {message}\n".encode("utf-8")))
                self.assertNotIn(b"Traceback", result.stderr)

    def test_function_string_error_preserves_call_chain(self):
        result = self.source_cli('function f()\nreturn "hi" - "x"\nend\nshow f()')
        expected = (f"{self.path}: Arithmetic requires numbers at line 2, column 13.\n"
                    "Auren call chain (outermost first):\n  f at line 4, column 7.\n")
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, b"", expected.encode("utf-8")))

    def test_skipped_rhs_syntax_is_checked_before_execution(self):
        result = self.source_cli("show 7\nshow true or (1 + )")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr.startswith(str(self.path).encode("utf-8") + b": "))
        self.assertIn(b"Expected an expression at line 2, column 19.", result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
