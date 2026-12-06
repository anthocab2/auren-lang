"""AUR-004 contracts through real source, scoped calls, and CLI processes."""

from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from auren.ast_nodes import Call, CallStatement, FunctionStatement, Null, ReturnStatement
from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import tokenize
from auren.parser import Parser, ParserError
from auren.tokens import TokenType


ROOT = Path(__file__).resolve().parents[1]


def parse(source):
    return Parser(tokenize(source)).parse()


def execute(source, **options):
    output = StringIO()
    Interpreter(output, **options).run(parse(source))
    return output.getvalue()


CHAIN_SOURCE = (
    "function leaf()\nreturn 1 / 0\nend\n"
    "function outer()\nreturn leaf()\nend\nshow outer()"
)
CHAIN_ERROR = (
    "Division by zero at line 2, column 10.\n"
    "Auren call chain (outermost first):\n"
    "  outer at line 7, column 11.\n"
    "  leaf at line 5, column 12."
)


class FunctionParserTests(unittest.TestCase):
    def test_new_keywords_commas_and_identifier_boundaries(self):
        tokens = tokenize("function return null function_name returned nullable")
        self.assertEqual([t.type for t in tokens[:3]],
                         [TokenType.FUNCTION, TokenType.RETURN, TokenType.NULL])
        self.assertTrue(all(t.type == TokenType.IDENTIFIER for t in tokens[3:-1]))
        comma = tokenize("f(1, 2)")[3]
        self.assertEqual((comma.type, comma.line, comma.column), (TokenType.COMMA, 1, 4))

    def test_declaration_return_call_and_null_ast(self):
        program = parse("function f(x)\nreturn x\nend\nf(null)\nshow f(1)")
        self.assertIsInstance(program.statements[0], FunctionStatement)
        self.assertIsInstance(program.statements[0].body[0], ReturnStatement)
        call = program.statements[1]
        self.assertIsInstance(call, CallStatement)
        self.assertIsInstance(call.expression, Call)
        self.assertIsInstance(call.expression.arguments[0], Null)

    def test_return_outside_function_and_nested_declarations_are_syntax_errors(self):
        cases = [
            ("return 1", "Return is only allowed inside a function", 1, 1),
            ("if false\nreturn\nend", "Return is only allowed inside a function", 2, 1),
            ("function f()\nreturn\nend\nreturn", "Return is only allowed inside a function", 4, 1),
            ("if true\nfunction f()\nend\nend", "Function declarations are only allowed at top level", 2, 1),
            ("while false\nfunction f()\nend\nend", "Function declarations are only allowed at top level", 2, 1),
            ("function f()\nfunction g()\nend\nend", "Function declarations are only allowed at top level", 2, 1),
        ]
        for source, message, line, column in cases:
            with self.subTest(source=source):
                with self.assertRaises(ParserError) as raised:
                    parse(source)
                self.assertEqual(str(raised.exception),
                                 f"{message} at line {line}, column {column}.")

    def test_duplicate_parameters_defaults_named_arguments_and_missing_end(self):
        cases = [
            ("function f(x, x)\nend", "Duplicate parameter 'x' at line 1, column 15."),
            ("function f(x = 1)\nend", "Expected ')' after parameters at line 1, column 14."),
            ("show f(x = 1)", "Expected ')' after arguments at line 1, column 10."),
            ("function f()\nreturn 1", "Expected 'end' after the function body at line 2, column 9."),
            ("show f(1,)", "Expected an expression at line 1, column 10."),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                with self.assertRaises(ParserError) as raised:
                    parse(source)
                self.assertEqual(str(raised.exception), expected)

    def test_all_function_bodies_parse_before_any_execution(self):
        for source in ("show 7\nfunction never()\nlet = 1\nend",
                       "function f()\nreturn 1\nshow @\nend"):
            with self.subTest(source=source):
                output = StringIO()
                from auren.lexer import LexerError
                with self.assertRaises((ParserError, LexerError)):
                    Interpreter(output).run(parse(source))
                self.assertEqual(output.getvalue(), "")


class FunctionExecutionTests(unittest.TestCase):
    def test_damage_example_and_early_negative_damage(self):
        source = (ROOT / "examples/damage_function.aur").read_text(encoding="utf-8")
        self.assertEqual(execute(source), "75\n")
        self.assertEqual(execute(source.replace("take_damage(health, 25)",
                                                "take_damage(health, -1)")), "100\n")

    def test_zero_and_multiple_arguments_and_call_precedence(self):
        self.assertEqual(execute(
            "function zero()\nreturn 7\nend\n"
            "function sum(a, b, c)\nreturn a + b + c\nend\n"
            "show zero()\nshow sum(1, 2, 3)\nshow -sum(1, 2, 3) * 2\n"
            "show sum(1, 2, 3) == 2 * 3"
        ), "7\n6\n-12\ntrue\n")

    def test_aliases_functions_as_arguments_and_returned_function_values(self):
        self.assertEqual(execute(
            "function subtract(a, b)\nreturn a - b\nend\n"
            "function apply(fn, a, b)\nreturn fn(a, b)\nend\n"
            "function identity(value)\nreturn value\nend\n"
            "let alias = subtract\nshow apply(alias, 9, 2)\n"
            "show identity(subtract)(20, 5)\n(alias)(1, 1)"
        ), "7\n15\n")

    def test_callee_then_arguments_are_evaluated_once_left_to_right(self):
        self.assertEqual(execute(
            "let order = 0\n"
            "function target(a, b)\nreturn a + b\nend\n"
            "function choose()\norder = order * 10 + 1\nreturn target\nend\n"
            "function arg(value)\norder = order * 10 + value\nreturn value\nend\n"
            "show choose()(arg(2), arg(3))\nshow order"
        ), "5\n123\n")
        self.assertEqual(execute(
            "function first(x)\nreturn 1\nend\n"
            "function second(x)\nreturn 2\nend\nlet target = first\n"
            "function change()\ntarget = second\nreturn 0\nend\n"
            "show target(change())\nshow target(0)"
        ), "1\n2\n")

    def test_arguments_run_before_callable_and_arity_validation(self):
        prefix = "function tag(value)\nshow value\nreturn value\nend\n"
        for source, message in [
            (prefix + "let target = 1\ntarget(tag(1), tag(2))", "Value is not callable"),
            (prefix + "function target(a)\nreturn a\nend\ntarget(tag(1), tag(2))",
             "Expected 1 arguments but got 2"),
        ]:
            with self.subTest(message=message):
                output = StringIO()
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    Interpreter(output).run(parse(source))
                self.assertEqual(output.getvalue(), "1\n2\n")
        failing_arguments = (
            "function fail()\nreturn 1 / 0\nend\n"
            "function next()\nshow 999\nreturn 1\nend\n"
        )
        for target in ("let target = 0\n", "function target(x)\nend\n"):
            with self.subTest(target=target):
                output = StringIO()
                with self.assertRaisesRegex(AurenRuntimeError, "Division by zero"):
                    Interpreter(output).run(parse(
                        failing_arguments + target + "target(fail(), next())"
                    ))
                self.assertEqual(output.getvalue(), "")

    def test_failed_callee_prevents_argument_execution(self):
        output = StringIO()
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'missing'"):
            Interpreter(output).run(parse(
                "function tag()\nshow 999\nreturn 1\nend\nmissing(tag())"
            ))
        self.assertEqual(output.getvalue(), "")

    def test_arity_is_exact(self):
        for arguments, count in (("", 0), ("1, 2", 2)):
            with self.subTest(arguments=arguments):
                with self.assertRaisesRegex(AurenRuntimeError,
                                            f"Expected 1 arguments but got {count}"):
                    execute(f"function f(x)\nreturn x\nend\nshow f({arguments})")

    def test_no_hoisting_and_later_declarations_can_be_called_after_registration(self):
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'later'"):
            execute("show later()\nfunction later()\nreturn 1\nend")
        source = "function first()\nreturn later()\nend\n"
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'later'"):
            execute(source + "show first()\nfunction later()\nreturn 1\nend")
        self.assertEqual(execute(source + "function later()\nreturn 1\nend\nshow first()"), "1\n")

    def test_function_and_variable_names_share_duplicate_rules(self):
        cases = [
            "let f = 1\nfunction f()\nend",
            "function f()\nend\nfunction f()\nend",
            "function f()\nend\nlet f = 1",
            "function f(x)\nlet x = 1\nend\nf(2)",
        ]
        for source in cases:
            with self.subTest(source=source):
                with self.assertRaisesRegex(AurenRuntimeError, "already declared"):
                    execute(source)

    def test_function_cannot_read_caller_locals(self):
        with self.assertRaises(AurenRuntimeError) as raised:
            execute(
                "function read()\nreturn secret\nend\n"
                "function caller()\nlet secret = 8\nreturn read()\nend\nshow caller()"
            )
        self.assertIn("Undefined variable 'secret' at line 2, column 8.", str(raised.exception))
        self.assertEqual([name for name, token in raised.exception.call_chain], ["caller", "read"])

    def test_global_lookup_ignores_caller_shadow(self):
        self.assertEqual(execute(
            "let secret = 1\nfunction read()\nreturn secret\nend\n"
            "function caller()\nlet secret = 8\nreturn read()\nend\nshow caller()"
        ), "1\n")

    def test_parameters_shadow_and_assignment_updates_nearest_binding(self):
        self.assertEqual(execute(
            "let x = 10\nfunction local(x)\nx = x + 1\nreturn x\nend\n"
            "function global_update()\nx = x + 2\nreturn x\nend\n"
            "show local(3)\nshow x\nshow global_update()\nshow x"
        ), "4\n10\n12\n12\n")

    def test_failed_assignment_keeps_function_side_effects(self):
        interpreter = Interpreter(StringIO())
        source = (
            "let x = 7\n"
            "function change_and_fail()\n"
            "x = 99\n"
            "return 1 / 0\n"
            "end\n"
            "x = change_and_fail()"
        )
        with self.assertRaises(AurenRuntimeError) as raised:
            interpreter.run(parse(source))
        self.assertEqual((raised.exception.line, raised.exception.column), (4, 10))
        self.assertIn("Division by zero", str(raised.exception))
        self.assertEqual(interpreter._globals["x"], 99)
        self.assertEqual(interpreter._call_stack, [])

    def test_locals_do_not_escape_or_leak_between_calls(self):
        source = "function local(x)\nlet result = x + 1\nreturn result\nend\n"
        self.assertEqual(execute(source + "show local(1)\nshow local(2)"), "2\n3\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'result'"):
            execute(source + "local(1)\nshow result")

    def test_return_unwinds_nested_if_and_while(self):
        self.assertEqual(execute(
            "function choose(flag)\nwhile true\nif flag\nreturn 7\nend\n"
            "return 8\nend\nshow 999\nend\nshow choose(true)\nshow choose(false)"
        ), "7\n8\n")

    def test_empty_and_implicit_return_and_null_argument(self):
        self.assertEqual(execute(
            "function explicit()\nreturn\nshow 999\nend\n"
            "function implicit()\nend\n"
            "function echo(value)\nreturn value\nend\n"
            "show explicit()\nshow implicit()\nshow echo(null)\n"
            "explicit()\nimplicit()"
        ), "null\nnull\nnull\n")

    def test_terminating_recursion_and_mutual_calls(self):
        self.assertEqual(execute(
            "function factorial(n)\nif n <= 1\nreturn 1\nend\n"
            "return n * factorial(n - 1)\nend\n"
            "function even(n)\nif n == 0\nreturn true\nend\nreturn odd(n - 1)\nend\n"
            "function odd(n)\nif n == 0\nreturn false\nend\nreturn even(n - 1)\nend\n"
            "show factorial(5)\nshow even(6)\nshow odd(5)"
        ), "120\ntrue\ntrue\n")

    def test_runtime_errors_capture_exact_auren_call_chain(self):
        with self.assertRaises(AurenRuntimeError) as raised:
            execute(CHAIN_SOURCE)
        error = raised.exception
        self.assertEqual(str(error), CHAIN_ERROR)
        self.assertEqual((error.line, error.column), (2, 10))
        self.assertEqual([(name, token.line, token.column) for name, token in error.call_chain],
                         [("outer", 7, 11), ("leaf", 5, 12)])
        with self.assertRaises(AurenRuntimeError) as outside:
            execute("show 1 / 0")
        self.assertEqual(str(outside.exception), "Division by zero at line 1, column 8.")
        self.assertEqual(outside.exception.call_chain, ())


class NullAndFunctionTypeTests(unittest.TestCase):
    def test_null_output_and_only_null_equality(self):
        self.assertEqual(execute(
            "let empty = null\nshow empty\nshow null == null\nshow null != null"
        ), "null\ntrue\nfalse\n")
        for operator in ("==", "!="):
            for left, right in (("null", "0"), ("1", "null"),
                                ("null", "true"), ("false", "null")):
                with self.subTest(operator=operator, left=left, right=right):
                    with self.assertRaisesRegex(AurenRuntimeError, "Null equality requires two null values"):
                        execute(f"show {left} {operator} {right}")

    def test_null_rejects_arithmetic_order_and_conditions(self):
        for operator in ("+", "-", "*", "/", "<", "<=", ">", ">="):
            for left, right in (("null", "1"), ("1", "null"), ("null", "null")):
                with self.subTest(operator=operator, left=left):
                    with self.assertRaises(AurenRuntimeError):
                        execute(f"show {left} {operator} {right}")
        for source in ("show +null", "show -null", "if null\nend", "while null\nend"):
            with self.subTest(source=source):
                with self.assertRaises(AurenRuntimeError):
                    execute(source)

    def test_function_operations_and_show_never_expose_internal_values(self):
        prefix = "function f()\nreturn f\nend\n"
        sources = ["show f", "show f()", "show +f", "show -f",
                   "if f\nend", "while f\nend"]
        for operator in ("+", "-", "*", "/", "<", "<=", ">", ">=", "==", "!="):
            sources.extend((f"show f {operator} f", f"show f {operator} 1",
                            f"show null {operator} f"))
        for source in sources:
            with self.subTest(source=source):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute(prefix + source)
                self.assertNotIn("FunctionValue", str(raised.exception))
                self.assertNotIn("object at", str(raised.exception))
                self.assertNotIn("declaration=", str(raised.exception))

    def test_all_non_callable_value_types_report_auren_errors(self):
        for value in ("1", "true", "false", "null", "(7 / 2)"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(AurenRuntimeError, "Value is not callable"):
                    execute(f"show {value}()")


class FunctionBudgetAndDepthTests(unittest.TestCase):
    def test_declaration_invocation_return_and_statement_steps(self):
        source = "function f()\nreturn 5\nend\n"
        self.assertEqual(execute(source + "show f()", max_steps=4), "5\n")
        self.assertEqual(execute(source + "f()", max_steps=4), "")
        for suffix in ("show f()", "f()"):
            with self.subTest(suffix=suffix):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute(source + suffix, max_steps=3)
                self.assertEqual(raised.exception.token.lexeme, "return")
                self.assertEqual([name for name, token in raised.exception.call_chain], ["f"])
        self.assertEqual(execute("function empty()\nend\nempty()", max_steps=3), "")

    def test_invalid_invocation_is_not_charged_as_a_valid_invocation(self):
        for source, message in [
            ("let value = 1\nvalue()", "Value is not callable"),
            ("function f(x)\nend\nf()", "Expected 1 arguments but got 0"),
        ]:
            with self.subTest(source=source):
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    execute(source, max_steps=2)

    def test_budget_is_shared_across_calls_and_recursion(self):
        source = "function f()\nreturn 1\nend\nshow f()\nshow f()"
        self.assertEqual(execute(source, max_steps=7), "1\n1\n")
        output = StringIO()
        with self.assertRaisesRegex(AurenRuntimeError, "Step limit exceeded"):
            Interpreter(output, max_steps=6).run(parse(source))
        self.assertEqual(output.getvalue(), "1\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Step limit exceeded"):
            execute("function f()\nreturn f()\nend\nf()", max_steps=10)

    def test_default_depth_64_boundary_and_python_limit_unchanged(self):
        previous = sys.getrecursionlimit()
        source = "function down(n)\nif n == 0\nreturn 0\nend\nreturn down(n - 1)\nend\n"
        self.assertEqual(execute(source + "show down(63)"), "0\n")
        with self.assertRaises(AurenRuntimeError) as raised:
            execute(source + "show down(64)")
        self.assertIn("Maximum call depth of 64 exceeded", str(raised.exception))
        self.assertEqual(len(raised.exception.call_chain), 64)
        self.assertEqual(sys.getrecursionlimit(), previous)

    def test_depth_slots_and_budget_reset_after_returns_and_failures(self):
        output = StringIO()
        runner = Interpreter(output, max_steps=20, max_call_depth=1)
        simple = parse("function f()\nreturn 7\nend\nshow f()\nshow f()")
        runner.run(simple)
        self.assertEqual(runner._call_stack, [])
        for source, message in [
            ("function f()\nreturn f()\nend\nf()", "Maximum call depth"),
            ("function f()\nreturn 1 / 0\nend\nf()", "Division by zero"),
            ("function f()\nwhile true\nend\nend\nf()", "Step limit exceeded"),
        ]:
            with self.subTest(message=message):
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    runner.run(parse(source))
                self.assertEqual(runner._call_stack, [])
                runner.run(simple)
                self.assertEqual(runner._call_stack, [])
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'f'"):
            runner.run(parse("show f()"))
        self.assertEqual(output.getvalue(), "7\n7\n" * 4)

    def test_invalid_embedding_call_depths(self):
        for value in (0, -1, True, None, 1.5, "2"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Interpreter(max_call_depth=value)


class FunctionCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="auren-functions-", dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "function.aur"

    def run_cli(self, path, *options):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(ROOT / "src")
        return subprocess.run(
            [sys.executable, "-m", "auren", "run", str(path), *options],
            cwd=ROOT, env=environment, capture_output=True, text=True,
            encoding="utf-8", timeout=5, check=False,
        )

    def source_cli(self, source, *options):
        self.path.write_text(source, encoding="utf-8")
        return self.run_cli(self.path, *options)

    def test_example_outputs_75(self):
        result = self.run_cli(ROOT / "examples/damage_function.aur")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "75\n", ""))

    def test_null_and_call_statement_outputs(self):
        result = self.source_cli("function f()\nreturn\nend\nf()\nshow f()\nshow null")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "null\nnull\n", ""))

    def test_inner_error_path_location_and_chain_exact(self):
        result = self.source_cli(CHAIN_SOURCE)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, f"{self.path}: {CHAIN_ERROR}\n")
        self.assertNotIn("Traceback", result.stderr)

    def test_depth_and_budget_errors_preserve_previous_output(self):
        for options, message in [
            ((), "Maximum call depth of 64 exceeded"),
            (("--max-steps", "8"), "Step limit exceeded"),
        ]:
            with self.subTest(options=options):
                result = self.source_cli("show 9\nfunction f()\nreturn f()\nend\nf()", *options)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "9\n")
                self.assertIn(str(self.path) + ": ", result.stderr)
                self.assertIn(message, result.stderr)
                self.assertIn("Auren call chain", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_argument_validation_and_function_type_errors(self):
        for source, message in [
            ("function f(x)\nend\nf()", "Expected 1 arguments but got 0"),
            ("null()", "Value is not callable"),
            ("function f()\nend\nshow f", "Cannot show a function value"),
            ("show null == 0", "Null equality requires two null values"),
        ]:
            with self.subTest(source=source):
                result = self.source_cli(source)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn(message, result.stderr)
                self.assertIn("line ", result.stderr)
                self.assertIn("column ", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertNotIn("FunctionValue", result.stderr)

    def test_syntax_errors_prevent_previous_output(self):
        result = self.source_cli("show 9\nreturn 1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr,
                         f"{self.path}: Return is only allowed inside a function at line 2, column 1.\n")


if __name__ == "__main__":
    unittest.main()
