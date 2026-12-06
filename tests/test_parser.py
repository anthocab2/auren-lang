"""Behavior tests for the Auren parser."""

import unittest

from auren.ast_nodes import (
    Binary,
    LetStatement,
    Number,
    ShowStatement,
    Unary,
    Variable,
)
from auren.lexer import tokenize
from auren.parser import Parser, ParserError
from auren.tokens import TokenType


def parse_source(source: str):
    """Run the lexer and parser together."""

    return Parser(tokenize(source)).parse()


class ParserTests(unittest.TestCase):
    def test_parses_first_milestone_program(self):
        program = parse_source(
            "let health = 100\n"
            "let damage = 25\n"
            "show health - damage\n"
        )

        self.assertEqual(len(program.statements), 3)

        declaration = program.statements[0]
        self.assertIsInstance(declaration, LetStatement)
        self.assertEqual(declaration.name.lexeme, "health")
        self.assertIsInstance(declaration.value, Number)
        self.assertEqual(declaration.value.token.lexeme, "100")

        output = program.statements[2]
        self.assertIsInstance(output, ShowStatement)
        self.assertIsInstance(output.expression, Binary)
        self.assertIsInstance(output.expression.left, Variable)
        self.assertEqual(output.expression.left.name.lexeme, "health")
        self.assertEqual(output.expression.right.name.lexeme, "damage")

    def test_multiplication_has_priority_over_addition(self):
        expression = parse_source("show 2 + 3 * 4").statements[0].expression

        self.assertIsInstance(expression, Binary)
        self.assertEqual(expression.operator.type, TokenType.PLUS)
        self.assertIsInstance(expression.right, Binary)
        self.assertEqual(expression.right.operator.type, TokenType.STAR)

    def test_parentheses_override_priority(self):
        expression = parse_source("show (2 + 3) * 4").statements[0].expression

        self.assertEqual(expression.operator.type, TokenType.STAR)
        self.assertIsInstance(expression.left, Binary)
        self.assertEqual(expression.left.operator.type, TokenType.PLUS)

    def test_subtraction_groups_left_to_right(self):
        expression = parse_source("show 10 - 3 - 2").statements[0].expression

        self.assertEqual(expression.operator.type, TokenType.MINUS)
        self.assertIsInstance(expression.left, Binary)
        self.assertEqual(expression.left.operator.type, TokenType.MINUS)
        self.assertEqual(expression.right.token.lexeme, "2")

    def test_parses_unary_signs(self):
        expression = parse_source("show -5 * +2").statements[0].expression

        self.assertIsInstance(expression.left, Unary)
        self.assertEqual(expression.left.operator.type, TokenType.MINUS)
        self.assertIsInstance(expression.right, Unary)
        self.assertEqual(expression.right.operator.type, TokenType.PLUS)

    def test_accepts_blank_lines_comments_and_no_final_newline(self):
        program = parse_source("\n# comment\n\nshow 5")

        self.assertEqual(len(program.statements), 1)
        self.assertIsInstance(program.statements[0], ShowStatement)

    def test_accepts_empty_program(self):
        self.assertEqual(parse_source("").statements, ())

    def test_reports_invalid_syntax_and_locations(self):
        cases = [
            (
                "let = 1",
                "Expected a variable name after 'let' "
                "at line 1, column 5.",
            ),
            (
                "let hp 1",
                "Expected '=' after the variable name "
                "at line 1, column 8.",
            ),
            (
                "show",
                "Expected an expression at line 1, column 5.",
            ),
            (
                "show (2 + 3",
                "Expected ')' after the expression "
                "at line 1, column 12.",
            ),
            (
                "show 1 show 2",
                "Expected a newline after the statement "
                "at line 1, column 8.",
            ),
            (
                "show 1\nlet hp =",
                "Expected an expression at line 2, column 9.",
            ),
            (
                "= 5",
                "Expected 'let', 'show', 'if', 'while', 'function', 'return', an assignment, or a call at line 1, column 1.",
            ),
        ]

        for source, expected_message in cases:
            with self.subTest(source=source):
                with self.assertRaises(ParserError) as raised:
                    parse_source(source)

                self.assertEqual(str(raised.exception), expected_message)


if __name__ == "__main__":
    unittest.main()
