"""AUR-002 behavior through real source and CLI subprocesses."""

from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from auren.ast_nodes import Boolean, IfStatement
from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import LexerError, tokenize
from auren.parser import Parser, ParserError
from auren.tokens import TokenType


ROOT = Path(__file__).resolve().parents[1]


def parse(source):
    return Parser(tokenize(source)).parse()


def execute(source):
    output = StringIO()
    Interpreter(output).run(parse(source))
    return output.getvalue()


class ConditionalLexerTests(unittest.TestCase):
    def test_keywords_and_identifier_boundaries(self):
        tokens = tokenize("true false if else end true_value falsehood iffy elsewhere ending True")
        self.assertEqual([token.type for token in tokens[:5]], [
            TokenType.TRUE, TokenType.FALSE, TokenType.IF, TokenType.ELSE, TokenType.END,
        ])
        self.assertTrue(all(token.type == TokenType.IDENTIFIER for token in tokens[5:-1]))

    def test_longest_comparison_tokens_and_locations(self):
        tokens = tokenize("show 1 <= 2\nshow 3 != 4")
        self.assertEqual((tokens[2].lexeme, tokens[2].line, tokens[2].column), ("<=", 1, 8))
        self.assertEqual((tokens[7].lexeme, tokens[7].line, tokens[7].column), ("!=", 2, 8))
        self.assertEqual([token.type for token in tokenize("== != < <= > >=")[:-1]], [
            TokenType.EQUAL_EQUAL, TokenType.BANG_EQUAL, TokenType.LESS,
            TokenType.LESS_EQUAL, TokenType.GREATER, TokenType.GREATER_EQUAL,
        ])

    def test_bare_bang_is_not_an_operator(self):
        with self.assertRaisesRegex(LexerError, "line 1, column 6"):
            tokenize("show !true")


class ConditionalParserTests(unittest.TestCase):
    def test_nested_ast_and_optional_else(self):
        statement = parse("if true\nif false\nshow 1\nelse\nshow 2\nend\nend").statements[0]
        self.assertIsInstance(statement, IfStatement)
        self.assertIsInstance(statement.condition, Boolean)
        self.assertEqual(statement.else_branch, ())
        inner = statement.then_branch[0]
        self.assertIsInstance(inner, IfStatement)
        self.assertEqual(len(inner.then_branch), 1)
        self.assertEqual(len(inner.else_branch), 1)

    def test_syntax_diagnostics(self):
        cases = [
            ("if true", "Expected a newline after the if condition", 1, 8),
            ("if\nend", "Expected an expression", 1, 3),
            ("if true\nshow 1", "Expected 'end' after the if block", 2, 7),
            ("if true\nelse show 1\nend", "Expected a newline after 'else'", 2, 6),
            ("if true\nshow 1 end", "Expected a newline after the statement", 2, 8),
            ("if true\nelse\nelse\nend", "Expected 'end' after the if block", 3, 1),
            ("if true\nif false\nend", "Expected 'end' after the if block", 3, 4),
            ("else", "Expected 'let', 'show', 'if', 'while', 'function', 'return', an assignment, or a call", 1, 1),
            ("end", "Expected 'let', 'show', 'if', 'while', 'function', 'return', an assignment, or a call", 1, 1),
            ("if true\nend show 1", "Expected a newline after the statement", 2, 5),
        ]
        for source, message, line, column in cases:
            with self.subTest(source=source):
                with self.assertRaises(ParserError) as raised:
                    parse(source)
                self.assertEqual(str(raised.exception),
                                 f"{message} at line {line}, column {column}.")

    def test_unparenthesized_chains_are_rejected(self):
        for first in ("==", "!=", "<", "<=", ">", ">="):
            for second in ("==", "!=", "<", "<=", ">", ">="):
                with self.subTest(first=first, second=second):
                    with self.assertRaisesRegex(ParserError, "Chained comparisons are not supported"):
                        parse(f"show 1 {first} 2 {second} 3")

    def test_both_branches_are_parsed_even_when_not_selected(self):
        with self.assertRaises(ParserError):
            parse("if true\nshow 1\nelse\nlet = 2\nend")


class ConditionalInterpreterTests(unittest.TestCase):
    def test_boolean_literals_and_declarations(self):
        self.assertEqual(execute("let alive = true\nshow alive\nshow false"), "true\nfalse\n")

    def test_all_numeric_comparisons_including_float_results(self):
        for operator, results in [
            ("==", ("false", "true", "false")),
            ("!=", ("true", "false", "true")),
            ("<", ("true", "false", "false")),
            ("<=", ("true", "true", "false")),
            (">", ("false", "false", "true")),
            (">=", ("false", "true", "true")),
        ]:
            for left, right, expected in zip((1, 2, 3), (2, 2, 2), results):
                with self.subTest(operator=operator, left=left):
                    self.assertEqual(execute(f"show {left} {operator} (4 / 2)"), expected + "\n")

    def test_arithmetic_precedes_comparison_on_both_sides(self):
        self.assertEqual(execute(
            "show 2 + 3 * 4 == 7 * 2\n"
            "show (2 + 3) * 4 > 18 + 1\n"
            "let depleted = 100 - 25 <= 0\nshow depleted"
        ), "true\ntrue\nfalse\n")

    def test_boolean_equality_and_explicitly_grouped_comparisons(self):
        self.assertEqual(execute(
            "show true == true\nshow true != false\n"
            "show false == true\nshow false != false\nshow (1 < 2) == true"
        ), "true\ntrue\nfalse\nfalse\ntrue\n")

    def test_both_health_example_paths(self):
        source = (ROOT / "examples/health_check.aur").read_text(encoding="utf-8")
        self.assertEqual(execute(source), "true\n")
        self.assertEqual(execute(source.replace("damage = 25", "damage = 100")), "false\n")

    def test_if_without_else_and_empty_branches(self):
        self.assertEqual(execute(
            "if false\nshow 999\nend\nif true\nshow 5\nend\n"
            "if true\nelse\nend\nshow 6"
        ), "5\n6\n")

    def test_nested_conditions_and_visual_indentation(self):
        self.assertEqual(execute(
            "if true\nshow 1\n   if false\nshow 999\n"
            "else\nshow 2\nend\nelse\nshow 999\nend\nshow 3"
        ), "1\n2\n3\n")
        self.assertEqual(execute(
            "if false\nshow 999\nelse\nif true\nshow 4\nend\nend"
        ), "4\n")

    def test_unselected_branches_have_no_runtime_effects(self):
        self.assertEqual(execute(
            "if true\nshow 1\nelse\nshow 1 / 0\nend\n"
            "if false\nshow missing\nshow 1 / 0\nelse\nshow 2\nend"
        ), "1\n2\n")
        self.assertEqual(execute("if false\nshow true + 1\nend"), "")

    def test_shadowing_reads_outer_initializer_and_restores_outer_name(self):
        self.assertEqual(execute(
            "let health = 100\nif true\nlet health = health - 25\n"
            "show health\nif true\nlet health = health - 5\nshow health\nend\n"
            "show health\nend\nshow health"
        ), "75\n70\n75\n100\n")

    def test_each_branch_can_shadow_the_same_outer_name(self):
        for condition, expected in (("true", "2\n1\n"), ("false", "3\n1\n")):
            with self.subTest(condition=condition):
                self.assertEqual(execute(
                    f"let x = 1\nif {condition}\nlet x = 2\nshow x\n"
                    "else\nlet x = 3\nshow x\nend\nshow x"
                ), expected)

    def test_branch_locals_are_not_exported(self):
        for condition in ("true", "false"):
            with self.subTest(condition=condition):
                source = f"if {condition}\nlet x = 1\nelse\nlet x = 2\nend\nshow x"
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute(source)
                self.assertEqual(str(raised.exception),
                                 "Undefined variable 'x' at line 6, column 6.")
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'inner'"):
            execute("if true\nif true\nlet inner = 1\nend\nshow inner\nend")

    def test_duplicate_let_is_rejected_in_its_own_block(self):
        for source, line in [
            ("if true\nlet x = 1\nlet x = 2\nend", 3),
            ("if false\nelse\nlet x = 1\nlet x = 2\nend", 4),
        ]:
            with self.subTest(source=source):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute(source)
                self.assertEqual(str(raised.exception),
                                 f"Variable 'x' is already declared at line {line}, column 5.")

    def test_if_rejects_integer_and_float_conditions(self):
        for condition in ("1", "0", "2 / 2"):
            with self.subTest(condition=condition):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute(f"if {condition}\nshow 999\nend")
                self.assertEqual(str(raised.exception),
                                 "If condition must be a boolean at line 1, column 1.")

    def test_booleans_are_not_numbers_in_arithmetic_or_ordering(self):
        for operator in ("+", "-", "*", "/", "<", "<=", ">", ">="):
            for left, right in (("true", "1"), ("1", "false"), ("true", "false")):
                with self.subTest(operator=operator, left=left, right=right):
                    with self.assertRaises(AurenRuntimeError) as raised:
                        execute(f"show {left} {operator} {right}")
                    message = ("Arithmetic requires numbers" if operator in "+-*/"
                               else "Ordering requires numbers")
                    self.assertEqual(str(raised.exception),
                                     f"{message} at line 1, column {7 + len(left)}.")
        for sign in ("+", "-"):
            with self.assertRaisesRegex(AurenRuntimeError,
                                        "Arithmetic requires numbers at line 1, column 6"):
                execute(f"show {sign}true")

    def test_equality_does_not_coerce_booleans_to_numbers(self):
        for operator in ("==", "!="):
            for left, right in (("true", "1"), ("0", "false"), ("1 / 1", "true")):
                with self.subTest(operator=operator, left=left):
                    with self.assertRaisesRegex(AurenRuntimeError,
                                                "Equality requires two numbers or two booleans"):
                        execute(f"show {left} {operator} {right}")

    def test_branch_failure_stops_program_and_does_not_leak_run_state(self):
        output = StringIO()
        interpreter = Interpreter(output)
        with self.assertRaises(AurenRuntimeError):
            interpreter.run(parse("if true\nlet x = 1\nshow x\nshow 1 / 0\nshow 999\nend\nshow 999"))
        self.assertEqual(output.getvalue(), "1\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'x'"):
            interpreter.run(parse("show x"))
        interpreter.run(parse("if true\nlet x = 2\nshow x\nend"))
        self.assertEqual(output.getvalue(), "1\n2\n")


class ConditionalCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="auren-conditionals-")
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "conditionals.aur"

    def run_cli(self, path):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(ROOT / "src")
        return subprocess.run([sys.executable, "-m", "auren", "run", str(path)],
                              cwd=ROOT, env=environment, text=True, encoding="utf-8",
                              capture_output=True, timeout=10, check=False)

    def test_health_check_example_and_damage_100(self):
        example = ROOT / "examples/health_check.aur"
        result = self.run_cli(example)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "true\n", ""))
        self.path.write_text(example.read_text().replace("damage = 25", "damage = 100"))
        result = self.run_cli(self.path)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "false\n", ""))

    def test_unselected_division_by_zero_succeeds(self):
        self.path.write_text("if false\nshow 1 / 0\nelse\nshow true\nend\n")
        result = self.run_cli(self.path)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "true\n", ""))

    def test_type_and_syntax_errors_include_path_and_location(self):
        cases = [
            ("if 1\nend", "If condition must be a boolean at line 1, column 1."),
            ("show true + 1", "Arithmetic requires numbers at line 1, column 11."),
            ("show true < false", "Ordering requires numbers at line 1, column 11."),
            ("show true == 1", "Equality requires two numbers or two booleans at line 1, column 11."),
            ("show 1 < 2 < 3", "Chained comparisons are not supported at line 1, column 12."),
            ("if true\nshow 1", "Expected 'end' after the if block at line 2, column 7."),
            ("if true\nlet x = 1\nend\nshow x", "Undefined variable 'x' at line 4, column 6."),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                self.path.write_text(source, encoding="utf-8")
                result = self.run_cli(self.path)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, f"{self.path}: {message}\n")
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
