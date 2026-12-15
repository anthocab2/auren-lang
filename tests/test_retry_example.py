"""Exercise the retry example using the public interpreter API."""

from io import StringIO
from pathlib import Path
import unittest

from auren.interpreter import Interpreter
from auren.lexer import tokenize
from auren.parser import Parser


class RetryExampleTests(unittest.TestCase):
    def test_repeated_request_succeeds_even_after_stock_runs_out(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "retry.aur"
        program = Parser(tokenize(path.read_text(encoding="utf-8"))).parse()
        output = StringIO()
        Interpreter(output).run(program)
        self.assertEqual(output.getvalue(), "true\ntrue\nfalse\n0\n")
