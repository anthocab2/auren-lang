"""AUR-003: real programs, lexical scopes, exact budgets, and CLI processes."""

from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from auren.ast_nodes import AssignmentStatement, WhileStatement
from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import tokenize
from auren.parser import Parser, ParserError
from auren.tokens import TokenType


ROOT = Path(__file__).resolve().parents[1]


def parse(source):
    return Parser(tokenize(source)).parse()


def execute(source, max_steps=None):
    output = StringIO()
    Interpreter(output, max_steps=max_steps).run(parse(source))
    return output.getvalue()


class ObservingInterpreter(Interpreter):
    """Retain the real active scope only to inspect failed writes in tests."""

    def _execute(self, statement, environment, output):
        self.observed = environment
        super()._execute(statement, environment, output)


class LoopParserTests(unittest.TestCase):
    def test_while_keyword_boundaries(self):
        tokens = tokenize("while while_count meanwhile While")
        self.assertEqual(tokens[0].type, TokenType.WHILE)
        self.assertTrue(all(t.type == TokenType.IDENTIFIER for t in tokens[1:-1]))

    def test_assignment_and_while_ast(self):
        program = parse("let x = 1\nwhile x > 0\nx = x - 1\nend")
        loop = program.statements[1]
        self.assertIsInstance(loop, WhileStatement)
        assignment = loop.body[0]
        self.assertIsInstance(assignment, AssignmentStatement)
        self.assertEqual((assignment.name.lexeme, assignment.name.line,
                          assignment.name.column), ("x", 3, 1))

    def test_assignment_is_only_a_statement(self):
        for source in ("show x = 1", "let y = x = 1", "x = y = 1",
                       "if x = true\nend", "while x = true\nend"):
            with self.subTest(source=source):
                with self.assertRaises(ParserError):
                    parse(source)

    def test_while_and_assignment_syntax_diagnostics(self):
        cases = [
            ("x", "Expected '=' after assignment name", 1, 2),
            ("x =", "Expected an expression", 1, 4),
            ("while true", "Expected a newline after the while condition", 1, 11),
            ("while\nend", "Expected an expression", 1, 6),
            ("while false\nshow 1", "Expected 'end' after the while block", 2, 7),
            ("while false\nelse\nend", "Expected 'end' after the while block", 2, 1),
            ("while false\nshow 1 end", "Expected a newline after the statement", 2, 8),
            ("while false\nwhile false\nend", "Expected 'end' after the while block", 3, 4),
        ]
        for source, message, line, column in cases:
            with self.subTest(source=source):
                with self.assertRaises(ParserError) as raised:
                    parse(source)
                self.assertEqual(str(raised.exception),
                                 f"{message} at line {line}, column {column}.")

    def test_syntax_is_checked_in_unselected_and_zero_iteration_bodies(self):
        for source in ("while false\nlet = 1\nend",
                       "if false\nx =\nend",
                       "show 1\nwhile false\nx =\nend"):
            with self.subTest(source=source):
                output = StringIO()
                with self.assertRaises(ParserError):
                    Interpreter(output).run(parse(source))
                self.assertEqual(output.getvalue(), "")


class AssignmentAndLoopTests(unittest.TestCase):
    def test_reassignment_numeric_boolean_and_references(self):
        self.assertEqual(execute(
            "let x = 1\nx = x + 2\nshow x\nx = 7 / 2\nshow x\n"
            "x = x > 0\nshow x\nx = false\nshow x\nx = 9\nshow x"
        ), "3\n3.5\ntrue\nfalse\n9\n")

    def test_assignment_to_undefined_name_has_location(self):
        with self.assertRaises(AurenRuntimeError) as raised:
            execute("let x = 1\nmissing = 2")
        self.assertEqual(str(raised.exception),
                         "Undefined variable 'missing' at line 2, column 1.")

    def test_rhs_failure_keeps_the_previous_binding(self):
        cases = [
            ("1 / 0", "Division by zero"),
            ("missing", "Undefined variable"),
            ("true + 1", "Arithmetic requires numbers"),
        ]
        for expression, message in cases:
            with self.subTest(expression=expression):
                interpreter = ObservingInterpreter(StringIO())
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    interpreter.run(parse(f"let x = 7\nx = {expression}"))
                self.assertEqual(interpreter.observed["x"], 7)

    def test_assignment_updates_nearest_visible_scope(self):
        self.assertEqual(execute(
            "let x = 1\nif true\nx = 2\nlet x = 10\n"
            "if true\nx = x + 1\nend\nshow x\nend\nshow x"
        ), "11\n2\n")

    def test_let_shadowing_and_duplicate_rules_remain(self):
        self.assertEqual(execute(
            "let x = 5\nif true\nlet x = x + 1\nx = 9\nshow x\nend\nshow x"
        ), "9\n5\n")
        with self.assertRaisesRegex(AurenRuntimeError, "already declared"):
            execute("let x = 1\nx = 2\nlet x = 3")

    def test_health_loop_and_false_condition(self):
        source = (ROOT / "examples/health_loop.aur").read_text(encoding="utf-8")
        self.assertEqual(execute(source), "75\n50\n25\n0\n")
        self.assertEqual(execute("while false\nshow 1 / 0\nend\nshow 2"), "2\n")
        self.assertEqual(execute("while false\nend"), "")

    def test_new_local_scope_per_iteration_and_no_exports(self):
        source = (
            "let i = 0\nwhile i < 3\nlet local = i\nshow local\ni = i + 1\nend\n"
        )
        self.assertEqual(execute(source), "0\n1\n2\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'local'"):
            execute(source + "show local")
        with self.assertRaisesRegex(AurenRuntimeError, "already declared"):
            execute("while true\nlet local = 1\nlet local = 2\nend", max_steps=10)

    def test_iteration_shadow_does_not_update_the_outer_binding(self):
        self.assertEqual(execute(
            "let x = 10\nlet i = 0\nwhile i < 2\nlet x = x + 1\n"
            "x = x + 1\nshow x\ni = i + 1\nend\nshow x"
        ), "12\n12\n10\n")

    def test_nested_while_and_if_update_exterior_values(self):
        self.assertEqual(execute(
            "let total = 0\nlet outer = 0\nwhile outer < 2\nlet inner = 0\n"
            "while inner < 2\nif true\ntotal = total + 1\nend\ninner = inner + 1\nend\n"
            "outer = outer + 1\nend\nshow total\n"
            "if true\nlet active = true\nwhile active\nshow 9\nactive = false\nend\nend"
        ), "4\n9\n")

    def test_condition_is_rechecked_and_must_stay_boolean(self):
        self.assertEqual(execute(
            "let active = true\nwhile active\nshow 1\nactive = false\nend"
        ), "1\n")
        for condition in ("0", "1", "2 / 2"):
            with self.subTest(condition=condition):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute(f"while {condition}\nend")
                self.assertEqual(str(raised.exception),
                                 "While condition must be a boolean at line 1, column 1.")
        output = StringIO()
        with self.assertRaisesRegex(AurenRuntimeError, "While condition must be a boolean"):
            Interpreter(output).run(parse(
                "let active = true\nwhile active\nshow 1\nactive = 0\nend\nshow 999"
            ))
        self.assertEqual(output.getvalue(), "1\n")


class StepBudgetTests(unittest.TestCase):
    def test_false_loop_charges_entry_and_final_check(self):
        self.assertEqual(execute("while false\nend", max_steps=2), "")
        with self.assertRaises(AurenRuntimeError) as raised:
            execute("while false\nend", max_steps=1)
        self.assertEqual(str(raised.exception), "Step limit exceeded at line 1, column 1.")

    def test_health_loop_exact_sufficient_budget_includes_final_false(self):
        source = (ROOT / "examples/health_loop.aur").read_text()
        self.assertEqual(execute(source, max_steps=16), "75\n50\n25\n0\n")
        for limit, output in ((15, "75\n50\n25\n0\n"), (14, "75\n50\n25\n")):
            with self.subTest(limit=limit):
                stream = StringIO()
                with self.assertRaisesRegex(AurenRuntimeError, "Step limit exceeded"):
                    Interpreter(stream, max_steps=limit).run(parse(source))
                self.assertEqual(stream.getvalue(), output)

    def test_all_executed_statements_share_one_budget(self):
        # let, while entry, true check, assignment, if, show, false check = 7.
        source = "let active = true\nwhile active\nactive = false\nif true\nshow 1\nend\nend"
        self.assertEqual(execute(source, max_steps=7), "1\n")
        stream = StringIO()
        with self.assertRaises(AurenRuntimeError) as raised:
            Interpreter(stream, max_steps=6).run(parse(source))
        self.assertEqual(stream.getvalue(), "1\n")
        self.assertEqual((raised.exception.line, raised.exception.column), (2, 1))
        self.assertEqual(execute("if false\nshow 1\nelse\nshow 2\nend", max_steps=2), "2\n")

    def test_nested_loops_do_not_receive_separate_budgets(self):
        # outer entry/check, inner entry/false check, assignment, outer false check.
        source = "let active = true\nwhile active\nwhile false\nend\nactive = false\nend"
        self.assertEqual(execute(source, max_steps=7), "")
        with self.assertRaisesRegex(AurenRuntimeError, "Step limit exceeded"):
            execute(source, max_steps=6)

    def test_empty_infinite_loop_stops_at_while_keyword(self):
        for limit in (1, 2, 10):
            with self.subTest(limit=limit):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute("\nwhile true\nend", max_steps=limit)
                self.assertEqual(str(raised.exception),
                                 "Step limit exceeded at line 2, column 1.")

    def test_budget_resets_after_success_exhaustion_and_runtime_error(self):
        output = StringIO()
        runner = Interpreter(output, max_steps=2)
        pair = parse("show 1\nshow 2")
        runner.run(pair)
        runner.run(pair)
        with self.assertRaisesRegex(AurenRuntimeError, "Step limit exceeded"):
            runner.run(parse("show 3\nshow 4\nshow 999"))
        runner.run(pair)
        with self.assertRaisesRegex(AurenRuntimeError, "Division by zero"):
            runner.run(parse("show 1 / 0"))
        runner.run(pair)
        self.assertEqual(output.getvalue(), "1\n2\n1\n2\n3\n4\n1\n2\n1\n2\n")

    def test_budget_is_charged_before_assignment_and_print(self):
        runner = ObservingInterpreter(StringIO(), max_steps=1)
        with self.assertRaisesRegex(AurenRuntimeError, "Step limit exceeded"):
            runner.run(parse("let x = 1\nx = 2"))
        self.assertEqual(runner.observed["x"], 1)
        output = StringIO()
        with self.assertRaises(AurenRuntimeError) as raised:
            Interpreter(output, max_steps=1).run(parse("show 1\nshow 2"))
        self.assertEqual(output.getvalue(), "1\n")
        self.assertEqual((raised.exception.line, raised.exception.column), (2, 6))

    def test_default_has_no_limit_and_empty_program_consumes_nothing(self):
        self.assertEqual(execute(
            "let i = 0\nwhile i < 1000\ni = i + 1\nend\nshow i"
        ), "1000\n")
        self.assertEqual(execute("", max_steps=1), "")

    def test_invalid_interpreter_budgets(self):
        for value in (0, -1, True, False, 1.5, "2"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Interpreter(max_steps=value)


class LoopCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="auren-loops-", dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "program.aur"

    def run_cli(self, *arguments):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(ROOT / "src")
        return subprocess.run(
            [sys.executable, "-m", "auren", *arguments], env=environment, cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", timeout=5, check=False,
        )

    def source_cli(self, source, *options):
        self.path.write_text(source, encoding="utf-8")
        return self.run_cli("run", str(self.path), *options)

    def assert_failure(self, result, message, output=""):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, output)
        self.assertEqual(result.stderr, f"{self.path}: {message}\n")
        self.assertNotIn("Traceback", result.stderr)

    def test_health_loop_with_and_without_limit(self):
        for options in ((), ("--max-steps", "16")):
            with self.subTest(options=options):
                result = self.run_cli("run", "examples/health_loop.aur", *options)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, "75\n50\n25\n0\n", ""))

    def test_empty_infinite_loop_stops_with_timeout_protection(self):
        result = self.source_cli("while true\nend", "--max-steps", "5")
        self.assert_failure(result, "Step limit exceeded at line 1, column 1.")

    def test_budget_failure_keeps_prior_output_and_stops(self):
        result = self.source_cli("show 7\nwhile true\nend\nshow 999", "--max-steps", "3")
        self.assert_failure(result, "Step limit exceeded at line 2, column 1.", "7\n")

    def test_invalid_cli_budgets_are_argument_errors(self):
        for options in (("--max-steps", "0"), ("--max-steps", "-1"),
                        ("--max-steps", "1.5"), ("--max-steps", "true"),
                        ("--max-steps", "abc"), ("--max-steps",)):
            with self.subTest(options=options):
                result = self.run_cli("run", "examples/health_loop.aur", *options)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("--max-steps", result.stderr)
                self.assertIn("error:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_syntax_and_type_diagnostics_have_paths_and_locations(self):
        cases = [
            ("missing = 2", "Undefined variable 'missing' at line 1, column 1."),
            ("let x = 1\nx = true + 1",
             "Arithmetic requires numbers at line 2, column 10."),
            ("while 1\nend", "While condition must be a boolean at line 1, column 1."),
            ("show 7\nwhile false\nx =\nend", "Expected an expression at line 3, column 4."),
            ("while false\nshow 1", "Expected 'end' after the while block at line 2, column 7."),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                self.assert_failure(self.source_cli(source), message)

    def test_run_help_describes_budget(self):
        result = self.run_cli("run", "--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("--max-steps", result.stdout)
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
