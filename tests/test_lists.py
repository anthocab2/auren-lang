"""AUR-006 reference lists, postfix indexes, protected natives, and CLI."""

from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from auren.ast_nodes import Call, Index, IndexAssignmentStatement, ListLiteral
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


class ListParserTests(unittest.TestCase):
    def test_bracket_tokens_preserve_lexemes_and_locations(self):
        tokens = tokenize('show [1, "x"][0]\n')
        self.assertEqual(
            [(t.type, t.lexeme, t.line, t.column) for t in tokens if t.lexeme in ("[", "]")],
            [(TokenType.LEFT_BRACKET, "[", 1, 6),
             (TokenType.RIGHT_BRACKET, "]", 1, 13),
             (TokenType.LEFT_BRACKET, "[", 1, 14),
             (TokenType.RIGHT_BRACKET, "]", 1, 16)],
        )
        self.assertEqual(tokenize("len append length appended")[0].type, TokenType.IDENTIFIER)
        self.assertTrue(all(t.type == TokenType.IDENTIFIER
                            for t in tokenize("len append length appended")[:-1]))

    def test_empty_nested_literals_and_indexed_assignment_ast(self):
        statements = parse("let xs = [[], [1, true]]\nxs[1][0] = 2").statements
        literal = statements[0].value
        self.assertIsInstance(literal, ListLiteral)
        self.assertEqual(literal.elements[0].elements, ())
        assignment = statements[1]
        self.assertIsInstance(assignment, IndexAssignmentStatement)
        self.assertIsInstance(assignment.target.collection, Index)
        self.assertEqual((assignment.target.bracket.line, assignment.target.bracket.column), (2, 6))

    def test_calls_and_indexes_chain_left_to_right_at_same_precedence(self):
        expression = parse("show get_items()[0](1)[2]").statements[0].expression
        self.assertIsInstance(expression, Index)
        self.assertIsInstance(expression.collection, Call)
        self.assertIsInstance(expression.collection.callee, Index)
        self.assertIsInstance(expression.collection.callee.collection, Call)
        self.assertEqual(execute(
            "function identity(x)\nreturn x\nend\nlet functions = [identity]\n"
            "show functions[0]([7])[0] + 1"
        ), "8\n")

    def test_invalid_list_and_index_syntax_has_locations(self):
        cases = [
            ("show [1,]", "Expected an expression at line 1, column 9."),
            ("show [1", "Expected ']' after list elements at line 1, column 8."),
            ("show xs[]", "Expected an expression at line 1, column 9."),
            ("show xs[0", "Expected ']' after index at line 1, column 10."),
            ("f() = 1", "Invalid assignment target at line 1, column 5."),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                with self.assertRaises(ParserError) as raised:
                    parse(source)
                self.assertEqual(str(raised.exception), message)
        with self.assertRaisesRegex(LexerError, "Unexpected character ':'"):
            parse("show xs[0:1]")
        for source in ("show xs[0] = 1", "xs[0] = ys[0] = 1"):
            with self.subTest(source=source):
                with self.assertRaisesRegex(ParserError, "Expected a newline after the statement"):
                    parse(source)

    def test_skipped_bodies_and_operands_still_parse(self):
        for source in ("show 7\nif false\nlet xs = [1,]\nend",
                       "show 7\nshow true or xs[]"):
            with self.subTest(source=source):
                output = StringIO()
                with self.assertRaises(ParserError):
                    Interpreter(output).run(parse(source))
                self.assertEqual(output.getvalue(), "")


class ListValueTests(unittest.TestCase):
    def test_inventory_example(self):
        self.assertEqual(execute((ROOT / "examples/inventory.aur").read_text()),
                         "sword\nshield\nkey\n")

    def test_empty_heterogeneous_and_nested_lists(self):
        self.assertEqual(execute(
            'let xs = [1, 2.5, true, null, "é", [7], len]\n'
            "show len([])\nshow len(xs)\nshow xs[1]\nshow xs[2]\nshow xs[3]\n"
            "show xs[4]\nshow xs[5][0]\nshow xs[6]([])"
        ), "0\n7\n2.5\ntrue\nnull\né\n7\n0\n")

    def test_elements_evaluate_once_left_to_right(self):
        self.assertEqual(execute(
            "let trace = 0\nfunction mark(n)\ntrace = trace * 10 + n\nreturn n\nend\n"
            "let xs = [mark(1), mark(2), mark(3)]\n"
            "show xs[0]\nshow xs[1]\nshow xs[2]\nshow trace"
        ), "1\n2\n3\n123\n")

    def test_failed_element_keeps_previous_effects_and_stops_later_elements(self):
        runner = Interpreter(StringIO())
        with self.assertRaisesRegex(AurenRuntimeError, "Division by zero"):
            runner.run(parse(
                "let trace = 0\nfunction mark(n)\ntrace = n\nreturn n\nend\n"
                "let xs = [mark(1), 1 / 0, mark(2)]"
            ))
        self.assertEqual(runner._globals["trace"], 1)
        self.assertNotIn("xs", runner._globals)

    def test_aliases_parameters_and_returns_share_identity(self):
        runner = Interpreter(StringIO())
        runner.run(parse(
            "function change(xs)\nappend(xs, 2)\nreturn xs\nend\n"
            "let xs = [1]\nlet alias = xs\nlet returned = change(alias)\nreturned[0] = 9"
        ))
        self.assertIs(runner._globals["xs"], runner._globals["alias"])
        self.assertIs(runner._globals["xs"], runner._globals["returned"])
        self.assertEqual(runner._globals["xs"].items, [9, 2])

    def test_each_literal_evaluation_is_fresh(self):
        self.assertEqual(execute(
            "function fresh()\nreturn []\nend\n"
            "let a = fresh()\nlet b = fresh()\nappend(a, 1)\nshow len(b)\n"
            "let nested = [[], []]\nappend(nested[0], 2)\nshow len(nested[1])"
        ), "0\n0\n")

    def test_iteration_local_lists_are_fresh_and_do_not_escape(self):
        source = (
            "let all = []\nlet i = 0\nwhile i < 2\nlet local = []\n"
            "append(local, i)\nappend(all, local)\ni = i + 1\nend\n"
            "all[0][0] = 9\nshow all[1][0]"
        )
        self.assertEqual(execute(source), "1\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Undefined variable 'local'"):
            execute(source + "\nshow local")

    def test_runs_do_not_share_lists_even_when_reusing_ast(self):
        runner = Interpreter(StringIO())
        program = parse("let xs = []\nappend(xs, 1)")
        runner.run(program)
        first = runner._globals["xs"]
        runner.run(program)
        self.assertIsNot(first, runner._globals["xs"])
        self.assertEqual(first.items, [1])
        self.assertEqual(runner._globals["xs"].items, [1])

    def test_cycles_allow_length_and_access_without_traversal(self):
        self.assertEqual(execute(
            "let xs = []\nappend(xs, xs)\nshow len(xs)\nshow len(xs[0])\n"
            "xs[0][0] = xs\nshow len(xs[0][0])"
        ), "1\n1\n1\n")

    def test_list_operations_and_direct_show_are_rejected(self):
        for operator in ("+", "-", "*", "/", "<", "<=", ">", ">=", "==", "!="):
            for expression in (f"xs {operator} xs", f"xs {operator} 1", f"null {operator} xs"):
                with self.subTest(expression=expression):
                    with self.assertRaises(AurenRuntimeError) as raised:
                        execute("let xs = []\nappend(xs, xs)\nshow " + expression)
                    self.assertEqual(raised.exception.token.lexeme, operator)
                    self.assertNotIn("ListValue", str(raised.exception))
                    self.assertNotIn("object at", str(raised.exception))
        for source in ("show xs", "show +xs", "show -xs", "show not xs",
                       "if xs\nend", "while xs\nend", "xs()"):
            with self.subTest(source=source):
                with self.assertRaises(AurenRuntimeError):
                    execute("let xs = []\nappend(xs, xs)\n" + source)


class ListIndexTests(unittest.TestCase):
    def test_reads_evaluate_target_then_index_once(self):
        self.assertEqual(execute(
            "let trace = 0\nlet xs = [7]\n"
            "function target()\ntrace = trace * 10 + 1\nreturn xs\nend\n"
            "function index()\ntrace = trace * 10 + 2\nreturn 0\nend\n"
            "show target()[index()]\nshow trace"
        ), "7\n12\n")

    def test_non_lists_cannot_be_indexed(self):
        for value in ("0", "1.0", "true", "null", '"x"', "len", "f"):
            with self.subTest(value=value):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute("function f()\nend\nshow " + value + "[0]")
                self.assertIn("Indexing requires a list", str(raised.exception))
                self.assertEqual(raised.exception.token.lexeme, "[")

    def test_indexes_require_nonnegative_in_range_integers(self):
        for value in ("true", "false", "0.0", "1 / 1", '"0"', "null", "[]", "len"):
            with self.subTest(value=value):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute("let xs = [7]\nshow xs[" + value + "]")
                self.assertEqual(str(raised.exception),
                                 "List index must be an integer at line 2, column 8.")
        for source in ("show [7][-1]", "show [7][1]", "show [][-1]", "show [][0]"):
            with self.subTest(source=source):
                with self.assertRaisesRegex(AurenRuntimeError, "List index out of range"):
                    execute(source)

    def test_chained_read_and_write_errors_point_to_corresponding_bracket(self):
        for suffix, column in (("[1]", 5), ("[0][1]", 8)):
            with self.subTest(suffix=suffix):
                with self.assertRaises(AurenRuntimeError) as raised:
                    execute("let xs = [[7]]\n  xs" + suffix + " = 9")
                self.assertEqual((raised.exception.line, raised.exception.column), (2, column))
        with self.assertRaises(AurenRuntimeError) as raised:
            execute("let xs = [[7]]\nshow xs[0][1]")
        self.assertEqual((raised.exception.line, raised.exception.column), (2, 11))

    def test_writes_evaluate_target_index_and_rhs_once_in_order(self):
        self.assertEqual(execute(
            "let trace = 0\nlet xs = [7]\n"
            "function target()\ntrace = trace * 10 + 1\nreturn xs\nend\n"
            "function index()\ntrace = trace * 10 + 2\nreturn 0\nend\n"
            "function rhs()\ntrace = trace * 10 + 3\nreturn 9\nend\n"
            "target()[index()] = rhs()\nshow xs[0]\nshow trace"
        ), "9\n123\n")

    def test_write_captures_target_before_index_rebinds_name(self):
        self.assertEqual(execute(
            "let xs = [7]\nlet original = xs\n"
            "function index()\nxs = [44]\nreturn 0\nend\n"
            "xs[index()] = 9\nshow original[0]\nshow xs[0]"
        ), "9\n44\n")

    def test_write_captures_nested_target_before_rhs_rebinds_names(self):
        self.assertEqual(execute(
            "let matrix = [[7]]\nlet original = matrix[0]\n"
            "function rhs()\nmatrix = [[44]]\nreturn 99\nend\n"
            "matrix[0][0] = rhs()\nshow original[0]\nshow matrix[0][0]"
        ), "99\n44\n")

    def test_write_validates_target_and_index_before_rhs(self):
        for target, index, message in [
            ("1", "0", "Indexing requires a list"),
            ("[]", "0", "List index out of range"),
            ("[7]", "-1", "List index out of range"),
            ("[7]", "true", "List index must be an integer"),
            ("[7]", "0.0", "List index must be an integer"),
        ]:
            with self.subTest(target=target, index=index):
                runner = Interpreter(StringIO())
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    runner.run(parse(
                        "let trace = 0\nfunction rhs()\ntrace = 99\nreturn 2\nend\n"
                        + target + "[" + index + "] = rhs()"
                    ))
                self.assertEqual(runner._globals["trace"], 0)

    def test_index_effects_remain_when_target_validation_fails(self):
        runner = Interpreter(StringIO())
        with self.assertRaisesRegex(AurenRuntimeError, "Indexing requires a list"):
            runner.run(parse(
                "let trace = 0\nfunction index()\ntrace = 1\nreturn 0\nend\n"
                "function rhs()\ntrace = 99\nreturn 2\nend\n1[index()] = rhs()"
            ))
        self.assertEqual(runner._globals["trace"], 1)

    def test_rhs_failure_does_not_write_and_preserves_completed_effects(self):
        for rhs, function, expected in [
            ("1 / 0", "", 7),
            ("fail()", "function fail()\nxs[0] = 99\nreturn 1 / 0\nend\n", 99),
        ]:
            with self.subTest(rhs=rhs):
                runner = Interpreter(StringIO())
                with self.assertRaisesRegex(AurenRuntimeError, "Division by zero"):
                    runner.run(parse("let xs = [7]\n" + function + "xs[0] = " + rhs))
                self.assertEqual(runner._globals["xs"].items, [expected])
                self.assertEqual(runner._call_stack, [])

    def test_invalid_bounds_cannot_be_repaired_by_rhs(self):
        runner = Interpreter(StringIO())
        with self.assertRaisesRegex(AurenRuntimeError, "List index out of range"):
            runner.run(parse(
                "let xs = []\nfunction grow()\nappend(xs, 1)\nreturn 9\nend\nxs[0] = grow()"
            ))
        self.assertEqual(runner._globals["xs"].items, [])


class NativeListTests(unittest.TestCase):
    def test_len_append_and_null_result(self):
        self.assertEqual(execute(
            "let xs = []\nshow len(xs)\nshow append(xs, 7)\nshow len(xs)\nshow xs[0]"
        ), "0\nnull\n1\n7\n")

    def test_native_aliases_and_arguments(self):
        self.assertEqual(execute(
            "let size = len\nlet add = append\nlet xs = []\n"
            "function apply(fn, items, value)\nreturn fn(items, value)\nend\n"
            'show apply(add, xs, "key")\nshow size(xs)\nshow xs[0]'
        ), "null\n1\nkey\n")

    def test_native_callee_and_arguments_follow_call_evaluation_order(self):
        self.assertEqual(execute(
            "let trace = 0\nfunction choose()\ntrace = trace * 10 + 1\nreturn len\nend\n"
            "function argument()\ntrace = trace * 10 + 2\nreturn []\nend\n"
            "show choose()(argument())\nshow trace"
        ), "0\n12\n")
        self.assertEqual(execute(
            "let target = len\nfunction argument()\ntarget = append\nreturn []\nend\n"
            "show target(argument())"
        ), "0\n")

    def test_arity_checks_run_after_arguments_once_left_to_right(self):
        runner = Interpreter(StringIO())
        with self.assertRaisesRegex(AurenRuntimeError, "Expected 1 arguments but got 2"):
            runner.run(parse(
                "let trace = 0\nfunction mark(n)\ntrace = trace * 10 + n\nreturn n\nend\n"
                "len(mark(1), mark(2))"
            ))
        self.assertEqual(runner._globals["trace"], 12)
        for source, message in [
            ("len()", "Expected 1 arguments but got 0"),
            ("append([])", "Expected 2 arguments but got 1"),
            ("append([], 1, 2)", "Expected 2 arguments but got 3"),
        ]:
            with self.subTest(source=source):
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    execute(source)

    def test_native_types_are_explicit_and_errors_do_not_render_values(self):
        for name, suffix in (("len", ""), ("append", ", 1")):
            for value in ("1", "1.0", "true", "null", '"x"', "len"):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(AurenRuntimeError) as raised:
                        execute(f"{name}({value}{suffix})")
                    self.assertEqual(str(raised.exception),
                                     f"Native {name!r} requires a list at line 1, column {len(name) + 1}.")
                    self.assertNotIn("NativeFunctionValue", str(raised.exception))

    def test_let_parameters_and_local_bindings_can_shadow_natives(self):
        self.assertEqual(execute(
            "let size = len\nlet len = 1\nlen = 2\nshow len\nshow size([])\n"
            "function local(append)\nappend = append + 1\nreturn append\nend\n"
            "show local(3)\nif true\nlet len = 9\nshow len\nend\nshow len"
        ), "2\n0\n4\n9\n2\n")
        self.assertEqual(execute("let append = append\nappend = 7\nshow append"), "7\n")

    def test_assignment_cannot_modify_base_native_or_execute_rhs(self):
        for name in ("len", "append"):
            for call in (False, True):
                with self.subTest(name=name, call=call):
                    runner = Interpreter(StringIO())
                    statement = name + " = rhs()"
                    if call:
                        statement = "function attempt()\n" + statement + "\nend\nattempt()"
                    with self.assertRaises(AurenRuntimeError) as raised:
                        runner.run(parse(
                            "let trace = 0\nfunction rhs()\ntrace = 99\nreturn 1\nend\n" + statement
                        ))
                    self.assertIn(f"Cannot assign to native name {name!r}", str(raised.exception))
                    self.assertEqual(raised.exception.token.lexeme, name)
                    self.assertEqual(runner._globals["trace"], 0)
                    self.assertEqual(runner._call_stack, [])

    def test_auren_functions_see_globals_then_natives_never_caller_locals(self):
        self.assertEqual(execute(
            "function count(xs)\nreturn len(xs)\nend\n"
            "function caller(len)\nreturn count([])\nend\nshow caller(99)"
        ), "0\n")
        self.assertEqual(execute(
            "let size = len\nlet len = size\n"
            "function count(xs)\nreturn len(xs)\nend\nshow count([1, 2])"
        ), "2\n")

    def test_global_shadow_is_visible_to_functions_before_native_base(self):
        self.assertEqual(execute(
            "function custom(xs)\nreturn 99\nend\nlet len = custom\n"
            "function count(xs)\nreturn len(xs)\nend\nshow count([])"
        ), "99\n")

    def test_every_run_restores_natives_after_shadowing_and_errors(self):
        output = StringIO()
        runner = Interpreter(output)
        runner.run(parse("let len = 0\nlet append = 0"))
        with self.assertRaisesRegex(AurenRuntimeError, "requires a list"):
            runner.run(parse("let len = 0\nappend(1, 2)"))
        runner.run(parse("show len([])\nshow append([], 1)"))
        self.assertEqual(output.getvalue(), "0\nnull\n")
        self.assertNotIn("len", runner._globals)
        self.assertNotIn("append", runner._globals)

    def test_all_function_operation_prohibitions_cover_natives(self):
        for name in ("len", "append"):
            expressions = [name, "+" + name, "-" + name, "not " + name,
                           name + " and true", "false or " + name]
            for operator in ("+", "-", "*", "/", "<", "<=", ">", ">=", "==", "!="):
                expressions.extend((f"{name} {operator} {name}", f"1 {operator} {name}"))
            for expression in expressions:
                with self.subTest(expression=expression):
                    with self.assertRaises(AurenRuntimeError) as raised:
                        execute("show " + expression)
                    self.assertNotIn("NativeFunctionValue", str(raised.exception))
                    self.assertNotIn("object at", str(raised.exception))


class ListBudgetTests(unittest.TestCase):
    def test_literals_and_indexes_add_no_expression_steps(self):
        self.assertEqual(execute("show [[7]][0][0]", max_steps=1), "7\n")
        self.assertEqual(execute("let xs = [7]\nxs[0] = [9][0]\nshow xs[0]", max_steps=3), "9\n")
        with self.assertRaises(AurenRuntimeError) as raised:
            execute("let xs = [7]\nxs[0] = 9", max_steps=1)
        self.assertEqual(str(raised.exception), "Step limit exceeded at line 2, column 3.")

    def test_valid_native_consumes_one_invocation_and_no_body_steps(self):
        self.assertEqual(execute("show len([])", max_steps=2), "0\n")
        with self.assertRaises(AurenRuntimeError) as raised:
            execute("show len([])", max_steps=1)
        self.assertEqual(str(raised.exception), "Step limit exceeded at line 1, column 9.")
        self.assertEqual(execute("let xs = []\nappend(xs, 1)\nshow xs[0]", max_steps=4), "1\n")

    def test_calls_in_elements_and_indexes_keep_existing_invocation_charges(self):
        self.assertEqual(execute(
            "function element()\nreturn 7\nend\nshow [element()][0]", max_steps=4
        ), "7\n")
        source = "function index()\nreturn 0\nend\nlet xs = [7]\nshow xs[index()]"
        self.assertEqual(execute(source, max_steps=5), "7\n")
        with self.assertRaisesRegex(AurenRuntimeError, "Step limit exceeded at line 2, column 1"):
            execute(source, max_steps=4)

    def test_native_validation_precedes_valid_invocation_charge(self):
        for source, message in (("len()", "Expected 1 arguments"),
                                ("len(1)", "Native 'len' requires a list")):
            with self.subTest(source=source):
                with self.assertRaisesRegex(AurenRuntimeError, message):
                    execute(source, max_steps=1)

    def test_native_budget_is_shared_with_auren_calls(self):
        source = "function count(xs)\nreturn len(xs)\nend\nshow count([1])"
        self.assertEqual(execute(source, max_steps=5), "1\n")
        with self.assertRaises(AurenRuntimeError) as raised:
            execute(source, max_steps=4)
        self.assertEqual(str(raised.exception),
                         "Step limit exceeded at line 2, column 11.\n"
                         "Auren call chain (outermost first):\n  count at line 4, column 11.")

    def test_short_circuit_skips_mutation_and_native_charges(self):
        source = "let xs = []\nshow false and append(xs, 1)\nshow true or append(xs, 2)"
        runner = Interpreter(StringIO(), max_steps=3)
        runner.run(parse(source))
        self.assertEqual(runner.output.getvalue(), "false\ntrue\n")
        self.assertEqual(runner._globals["xs"].items, [])
        with self.assertRaisesRegex(AurenRuntimeError, "Logical 'and' requires booleans"):
            runner.run(parse("let xs = []\nshow xs and append(xs, 1)"))
        self.assertEqual(runner._globals["xs"].items, [])

    def test_inventory_exact_budget_includes_final_native_condition(self):
        source = (ROOT / "examples/inventory.aur").read_text()
        self.assertEqual(execute(source, max_steps=20), "sword\nshield\nkey\n")
        output = StringIO()
        with self.assertRaises(AurenRuntimeError) as raised:
            Interpreter(output, max_steps=19).run(parse(source))
        self.assertEqual(str(raised.exception), "Step limit exceeded at line 5, column 14.")
        self.assertEqual(output.getvalue(), "sword\nshield\nkey\n")

    def test_native_has_no_auren_body_and_does_not_take_a_depth_slot(self):
        self.assertEqual(execute(
            "function count()\nreturn len([])\nend\nshow count()", max_call_depth=1
        ), "0\n")


class ListCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="auren-lists-", dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "lists.aur"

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

    def test_inventory_exact_output_and_budget(self):
        for options in ((), ("--max-steps", "20")):
            with self.subTest(options=options):
                p = self.run_cli(ROOT / "examples/inventory.aur", *options)
                self.assertEqual((p.returncode, p.stdout, p.stderr),
                                 (0, b"sword\nshield\nkey\n", b""))

    def test_exact_index_and_write_errors_preserve_prior_output(self):
        cases = [
            ("show [7][1]", "List index out of range at line 2, column 9."),
            ("show [7][true]", "List index must be an integer at line 2, column 9."),
            ('show "x"[0]', "Indexing requires a list at line 2, column 9."),
            ("let xs = [7]\nxs[1] = 9", "List index out of range at line 3, column 3."),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                p = self.source_cli("show 7\n" + source)
                self.assertEqual((p.returncode, p.stdout, p.stderr),
                                 (1, b"7\n", f"{self.path}: {message}\n".encode()))
                self.assertNotIn(b"Traceback", p.stderr)

    def test_native_error_keeps_active_auren_chain(self):
        p = self.source_cli("function bad()\nreturn len(1)\nend\nshow bad()")
        message = (f"{self.path}: Native 'len' requires a list at line 2, column 11.\n"
                   "Auren call chain (outermost first):\n  bad at line 4, column 9.\n")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (1, b"", message.encode()))

    def test_cycles_never_render_or_compare_backing_lists(self):
        prefix = "let xs = []\nappend(xs, xs)\n"
        p = self.source_cli(prefix + "show len(xs[0])")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"1\n", b""))
        for source, message in (("show xs", "Cannot show a list value"),
                                ("show xs == xs", "Lists do not support equality"),
                                ("show xs != xs", "Lists do not support equality"),
                                ("show append", "Cannot show a function value")):
            with self.subTest(source=source):
                p = self.source_cli(prefix + source)
                self.assertEqual(p.returncode, 1)
                self.assertEqual(p.stdout, b"")
                self.assertIn(message.encode(), p.stderr)
                self.assertNotIn(b"Traceback", p.stderr)
                self.assertNotIn(b"ListValue", p.stderr)
                self.assertNotIn(b"object at", p.stderr)

    def test_omitted_native_call_does_not_mutate_or_consume_invocation(self):
        p = self.source_cli(
            "let xs = []\nshow true or append(xs, 1)\nshow len(xs)", "--max-steps", "4"
        )
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"true\n0\n", b""))

    def test_budget_failure_location_and_prior_output(self):
        p = self.run_cli(ROOT / "examples/inventory.aur", "--max-steps", "19")
        message = f"{ROOT / 'examples/inventory.aur'}: Step limit exceeded at line 5, column 14.\n"
        self.assertEqual((p.returncode, p.stdout, p.stderr),
                         (1, b"sword\nshield\nkey\n", message.encode()))

    def test_syntax_error_prevents_all_output(self):
        p = self.source_cli("show 7\nshow [1,]")
        message = f"{self.path}: Expected an expression at line 2, column 9.\n"
        self.assertEqual((p.returncode, p.stdout, p.stderr), (1, b"", message.encode()))


if __name__ == "__main__":
    unittest.main()
