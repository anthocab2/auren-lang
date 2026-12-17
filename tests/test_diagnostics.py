"""Exercise structured errors at actual failure sites without the CLI."""

from dataclasses import FrozenInstanceError, replace
from io import StringIO
import json
import unittest

from auren.diagnostics import CATALOG, Diagnostic, SourceLocation, render_human, render_json
from auren.interpreter import AurenRuntimeError, Interpreter
from auren.lexer import LexerError, tokenize
from auren.parser import Parser, ParserError


class DiagnosticTests(unittest.TestCase):
    def failure(self, source, exception=AurenRuntimeError, **limits):
        with self.assertRaises(exception) as caught:
            Interpreter(StringIO(), **limits).run(Parser(tokenize(source)).parse())
        error = caught.exception
        self.assertIsInstance(error.diagnostic, Diagnostic)
        self.assertEqual(error.diagnostic.location, SourceLocation(error.line, error.column))
        if exception is not LexerError:
            self.assertEqual(SourceLocation.at(error.token), error.diagnostic.location)
        self.assertEqual(str(error), render_human(error.diagnostic))
        return error

    def check_cases(self, exception, phase, prefix, cases):
        codes = set()
        for source, suffix, details in cases:
            with self.subTest(source=source):
                d = self.failure(source, exception).diagnostic
                self.assertEqual((d.phase, d.severity, d.code), (phase, "error", prefix + suffix))
                self.assertEqual(dict(d.details), details)
                record = json.loads(render_json(d, "case.aur"))["diagnostics"][0]
                self.assertEqual(record["details"], json.loads(json.dumps(details)))
                codes.add(d.code)
        self.assertEqual(codes, {code for code, (p, _) in CATALOG.items() if p == phase})

    def test_lexer_catalog(self):
        self.check_cases(LexerError, "lexer", "AUR-LEX-", [
            ("@", "INVALID-CHARACTER", {"character": "@"}),
            ('"a\nb"', "STRING-NEWLINE", {}),
            (r'"a\q"', "STRING-ESCAPE", {"escape": "q"}),
            ('"x', "STRING-UNTERMINATED", {}),
            ("3.", "DECIMAL-DIGITS", {}),
            ("3e5", "EXPONENT-UNSUPPORTED", {}),
        ])

    def test_parser_catalog(self):
        self.check_cases(ParserError, "parser", "AUR-PARSE-", [
            ("let = 1", "EXPECTED-TOKEN", {"expected_tokens": ("IDENTIFIER",), "actual_token": "EQUAL"}),
            ("show", "EXPECTED-EXPRESSION", {"actual_token": "EOF"}),
            ("else", "EXPECTED-STATEMENT", {"actual_token": "ELSE"}),
            ("1 = 2", "INVALID-ASSIGNMENT-TARGET", {}),
            ("1 + 2", "EXPRESSION-STATEMENT", {}),
            ("if true\nfunction f()\nend\nend", "FUNCTION-NOT-TOP-LEVEL", {}),
            ("return 1", "RETURN-OUTSIDE-FUNCTION", {}),
            ("function f(x, x)\nend", "DUPLICATE-PARAMETER", {"name": "x"}),
            ("show 1 < 2 < 3", "CHAINED-COMPARISON", {}),
        ])

    def test_runtime_catalog(self):
        self.check_cases(AurenRuntimeError, "runtime", "AUR-RUN-", [
            ("show u", "UNDEFINED-NAME", {"name": "u"}),
            ("let x = 1\nlet x = 2", "DUPLICATE-NAME", {"name": "x"}),
            ("len = 0", "PROTECTED-NAME", {"name": "len"}),
            ("null()", "NOT-CALLABLE", {"actual_type": "null"}),
            ("len()", "ARITY", {"expected_arity": 1, "actual_arity": 0}),
            ("while 0\nend", "CONDITION-TYPE", {"construct": "while", "actual_type": "integer"}),
            ('if "x"\nend', "CONDITION-TYPE", {"construct": "if", "actual_type": "string"}),
            ("show not 0", "LOGICAL-TYPE", {"operator": "not", "operand": "operand", "actual_type": "integer"}),
            ("show 0 and true", "LOGICAL-TYPE", {"operator": "and", "operand": "left", "actual_type": "integer"}),
            ("show false or []", "LOGICAL-TYPE", {"operator": "or", "operand": "right", "actual_type": "list"}),
            ("show -len", "ARITHMETIC-TYPE", {"operator": "-", "operand_types": ("function",)}),
            ("show true * 2.5", "ARITHMETIC-TYPE", {"operator": "*", "operand_types": ("boolean", "float")}),
            ('show "a" < 0', "ORDERING-TYPE", {"operator": "<", "operand_types": ("string", "integer")}),
            ("show null != false", "EQUALITY-TYPE", {"operator": "!=", "operand_types": ("null", "boolean")}),
            ("show [] == []", "EQUALITY-UNSUPPORTED", {"operator": "==", "operand_types": ("list", "list")}),
            ("show append", "SHOW-UNSUPPORTED", {"actual_type": "function"}),
            ("show 1 / 0", "DIVISION-BY-ZERO", {}),
            ("show " + "9" * 400 + " / 1", "FLOAT-RANGE", {"operator": "/"}),
            ('show "a"[0]', "INDEX-NOT-LIST", {"actual_type": "string"}),
            ("show [0][true]", "INDEX-TYPE", {"actual_type": "boolean"}),
            ("show [0][-1]", "INDEX-RANGE", {"length": 1}),
            ("append(null, 3)", "NATIVE-TYPE", {
                "native": "append", "argument": 1, "expected_type": "list", "actual_type": "null",
            }),
        ])

    def test_normalized_line_and_character_positions(self):
        for source, exception, location in [
            ('# ok\r\n\t"é" @', LexerError, (2, 6)),
            (r'show "a\z"', LexerError, (1, 8)),
            ('show "abc', LexerError, (1, 6)),
            ("show 1.", LexerError, (1, 8)),
            ("show (1", ParserError, (1, 8)),
            ("show 1\rshow 1 / 0", AurenRuntimeError, (2, 8)),
        ]:
            with self.subTest(source=source):
                error = self.failure(source, exception)
                self.assertEqual((error.line, error.column), location)

    def test_original_frames_and_immutable_snapshot(self):
        source = "function f()\nreturn g()\nend\nfunction g()\nreturn len(1)\nend\nf()"
        error = self.failure(source)
        d = error.diagnostic
        self.assertEqual([(name, t.line, t.column) for name, t in error.call_chain],
                         [("f", 7, 2), ("g", 2, 9)])
        self.assertEqual(tuple((f.function, f.token) for f in d.call_chain), error.call_chain)
        self.assertEqual((error.line, error.column), (5, 11))
        with self.assertRaises(FrozenInstanceError):
            d.call_chain[0].function = "changed"
        with self.assertRaises(FrozenInstanceError):
            d.location.column = 0
        with self.assertRaises(FrozenInstanceError):
            d.details = ()
        with self.assertRaises(TypeError):
            CATALOG["other"] = ("io", ())

    def test_invalid_metadata_rejected_before_rendering(self):
        d = self.failure("show true + 1").diagnostic
        for value in [1.5, True, object(), ValueError(), [], {}, ("list", []),
                      ("int",), ("integer",) * 3, (), None]:
            with self.subTest(value=type(value)), self.assertRaises(ValueError):
                replace(d, details=(("operator", "+"), ("operand_types", value)))
        for change in [
            dict(phase="io"), dict(code="unknown"), dict(severity="warning"),
            dict(details=[]), dict(details=()), dict(call_chain=[1]), dict(location=(1, 2)),
            dict(details=(("operator", "+"), ("operator", "+"))),
            dict(details=(("operator", "+"), ("value", "hidden"))),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(d, **change)
        for coordinate in (True, 0, -1, 1.0):
            with self.assertRaises(ValueError):
                SourceLocation(coordinate, 1)

    def test_private_values_and_cycles_are_not_formatted(self):
        d = self.failure('let a = []\nappend(a, a)\nshow a[0] + "SENSITIVE"').diagnostic
        self.assertEqual(dict(d.details)["operand_types"], ("list", "string"))
        self.assertNotIn("SENSITIVE", render_json(d, "demo.aur"))
        self.assertNotIn("SENSITIVE", render_human(d))

    def test_pre_entry_errors_exclude_the_failed_call(self):
        d = self.failure("function f()\ng()\nend\nfunction g(x)\nend\nf()").diagnostic
        self.assertEqual(d.code, "AUR-RUN-ARITY")
        self.assertEqual([frame.function for frame in d.call_chain], ["f"])

    def test_existing_budgets_have_distinct_diagnostics(self):
        steps = self.failure("show 1\nshow 2", max_steps=1).diagnostic
        depth = self.failure("function f()\nf()\nend\nf()", max_call_depth=2).diagnostic
        self.assertEqual((steps.code, steps.details), ("AUR-LIMIT-STEPS", (("limit", 1),)))
        self.assertEqual((depth.code, depth.details), ("AUR-LIMIT-CALL-DEPTH", (("limit", 2),)))
        self.assertEqual([frame.function for frame in depth.call_chain], ["f", "f"])

    def test_message_is_not_the_source_of_the_code(self):
        d = replace(self.failure("show 1 / 0").diagnostic, message="Different wording")
        self.assertEqual(json.loads(render_json(d, "x"))["diagnostics"][0]["code"],
                         "AUR-RUN-DIVISION-BY-ZERO")
        token = tokenize("x")[0]
        error = AurenRuntimeError("Legacy", token)
        self.assertEqual(str(error), "Legacy at line 1, column 1.")
        error.call_chain = (("f", token),)
        self.assertIn("  f at line 1, column 1.", str(error))
