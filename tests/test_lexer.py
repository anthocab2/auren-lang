"""Behavior tests for the Auren lexer."""

import unittest

from auren.lexer import LexerError, tokenize
from auren.tokens import TokenType


class LexerTests(unittest.TestCase):
    def test_scans_first_milestone_program(self):
        source = (
            "let health = 100\n"
            "let damage = 25\n"
            "show health - damage\n"
        )

        actual = [token.type for token in tokenize(source)]

        expected = [
            TokenType.LET,
            TokenType.IDENTIFIER,
            TokenType.EQUAL,
            TokenType.NUMBER,
            TokenType.NEWLINE,
            TokenType.LET,
            TokenType.IDENTIFIER,
            TokenType.EQUAL,
            TokenType.NUMBER,
            TokenType.NEWLINE,
            TokenType.SHOW,
            TokenType.IDENTIFIER,
            TokenType.MINUS,
            TokenType.IDENTIFIER,
            TokenType.NEWLINE,
            TokenType.EOF,
        ]

        self.assertEqual(actual, expected)

    def test_preserves_lexemes_and_locations(self):
        tokens = tokenize("let hp = 10\nshow hp")

        actual = [
            (token.lexeme, token.line, token.column)
            for token in tokens
        ]

        self.assertEqual(
            actual,
            [
                ("let", 1, 1),
                ("hp", 1, 5),
                ("=", 1, 8),
                ("10", 1, 10),
                ("\n", 1, 12),
                ("show", 2, 1),
                ("hp", 2, 6),
                ("", 2, 8),
            ],
        )

    def test_ignores_comments_and_normalizes_line_endings(self):
        tokens = tokenize("# start\r\nshow 2 # end")

        self.assertEqual(
            [token.type for token in tokens],
            [
                TokenType.NEWLINE,
                TokenType.SHOW,
                TokenType.NUMBER,
                TokenType.EOF,
            ],
        )
        self.assertEqual((tokens[1].line, tokens[1].column), (2, 1))

    def test_keywords_must_match_the_entire_name(self):
        tokens = tokenize("letter show_count player2 _hp")

        self.assertTrue(
            all(
                token.type == TokenType.IDENTIFIER
                for token in tokens[:-1]
            )
        )

    def test_scans_arithmetic_symbols(self):
        tokens = tokenize("(2 + 3) * 4 / -5")

        self.assertEqual(
            [token.type for token in tokens],
            [
                TokenType.LEFT_PAREN,
                TokenType.NUMBER,
                TokenType.PLUS,
                TokenType.NUMBER,
                TokenType.RIGHT_PAREN,
                TokenType.STAR,
                TokenType.NUMBER,
                TokenType.SLASH,
                TokenType.MINUS,
                TokenType.NUMBER,
                TokenType.EOF,
            ],
        )

    def test_reports_invalid_character_location(self):
        with self.assertRaisesRegex(
            LexerError,
            r"Unexpected character '@' at line 2, column 6",
        ):
            tokenize("show 1\nshow @")

    def test_empty_source_has_only_eof(self):
        tokens = tokenize("")

        self.assertEqual(len(tokens), 1)
        self.assertEqual(tokens[0].type, TokenType.EOF)
        self.assertEqual((tokens[0].line, tokens[0].column), (1, 1))


if __name__ == "__main__":
    unittest.main()
