"""Convert Auren source code into tokens."""

from auren.diagnostics import DiagnosticError, SourceLocation, diagnostic
from auren.tokens import Token, TokenType


KEYWORDS = {
    "let": TokenType.LET,
    "show": TokenType.SHOW,
    "true": TokenType.TRUE,
    "false": TokenType.FALSE,
    "if": TokenType.IF,
    "while": TokenType.WHILE,
    "function": TokenType.FUNCTION,
    "return": TokenType.RETURN,
    "null": TokenType.NULL,
    "and": TokenType.AND,
    "or": TokenType.OR,
    "not": TokenType.NOT,
    "else": TokenType.ELSE,
    "end": TokenType.END,
}

SYMBOLS = {
    "=": TokenType.EQUAL,
    "==": TokenType.EQUAL_EQUAL,
    "!=": TokenType.BANG_EQUAL,
    "<": TokenType.LESS,
    "<=": TokenType.LESS_EQUAL,
    ">": TokenType.GREATER,
    ">=": TokenType.GREATER_EQUAL,
    "+": TokenType.PLUS,
    "-": TokenType.MINUS,
    "*": TokenType.STAR,
    "/": TokenType.SLASH,
    "(": TokenType.LEFT_PAREN,
    ")": TokenType.RIGHT_PAREN,
    "[": TokenType.LEFT_BRACKET,
    "]": TokenType.RIGHT_BRACKET,
    ",": TokenType.COMMA,
}


class LexerError(DiagnosticError):
    """Report an invalid character with its source location."""


def is_digit(character: str) -> bool:
    """Recognize ASCII decimal digits."""

    return "0" <= character <= "9"


def is_name_start(character: str) -> bool:
    """Recognize the first character of an identifier."""

    return (
        "a" <= character <= "z"
        or "A" <= character <= "Z"
        or character == "_"
    )


def tokenize(source: str) -> list[Token]:
    """Scan source code without executing it."""

    source = source.replace("\r\n", "\n").replace("\r", "\n")

    tokens = []
    index = 0
    line = 1
    column = 1

    while index < len(source):
        character = source[index]

        if character in " \t":
            index += 1
            column += 1
            continue

        if character == "\n":
            tokens.append(Token(TokenType.NEWLINE, "\n", line, column))
            index += 1
            line += 1
            column = 1
            continue

        if character == "#":
            while index < len(source) and source[index] != "\n":
                index += 1
                column += 1
            continue

        start = index
        start_column = column

        if character == '"':
            index += 1
            column += 1
            while index < len(source) and source[index] != '"':
                if source[index] == "\n":
                    raise LexerError(diagnostic(
                        "AUR-LEX-STRING-NEWLINE", "Physical newline in string",
                        SourceLocation(line, column),
                    ))
                if source[index] == "\\":
                    escape_column = column
                    index += 1
                    column += 1
                    if index == len(source):
                        break
                    if source[index] == "\n":
                        raise LexerError(diagnostic(
                            "AUR-LEX-STRING-NEWLINE", "Physical newline in string",
                            SourceLocation(line, column),
                        ))
                    if source[index] not in '"\\nrt':
                        raise LexerError(diagnostic(
                            "AUR-LEX-STRING-ESCAPE", f"Unknown string escape {source[index]!r}",
                            SourceLocation(line, escape_column), escape=source[index],
                        ))
                index += 1
                column += 1
            if index == len(source):
                raise LexerError(diagnostic(
                    "AUR-LEX-STRING-UNTERMINATED", "Unterminated string",
                    SourceLocation(line, start_column),
                ))
            index += 1
            column += 1
            tokens.append(Token(TokenType.STRING, source[start:index], line, start_column))
            continue

        if is_digit(character):
            while index < len(source) and is_digit(source[index]):
                index += 1
                column += 1

            if index < len(source) and source[index] == ".":
                index += 1
                column += 1
                if index == len(source) or not is_digit(source[index]):
                    raise LexerError(diagnostic(
                        "AUR-LEX-DECIMAL-DIGITS", "Expected digits after decimal point",
                        SourceLocation(line, column),
                    ))
                while index < len(source) and is_digit(source[index]):
                    index += 1
                    column += 1
            if index < len(source) and source[index] in "eE":
                raise LexerError(diagnostic(
                    "AUR-LEX-EXPONENT-UNSUPPORTED", "Exponents are not supported",
                    SourceLocation(line, column),
                ))

            tokens.append(
                Token(
                    TokenType.NUMBER,
                    source[start:index],
                    line,
                    start_column,
                )
            )
            continue

        if is_name_start(character):
            while index < len(source) and (
                is_name_start(source[index]) or is_digit(source[index])
            ):
                index += 1
                column += 1

            lexeme = source[start:index]
            token_type = KEYWORDS.get(lexeme, TokenType.IDENTIFIER)
            tokens.append(Token(token_type, lexeme, line, start_column))
            continue

        # Prefer two-character comparisons to their one-character prefixes.
        pair = source[index:index + 2]
        if len(pair) == 2 and pair in SYMBOLS:
            tokens.append(Token(SYMBOLS[pair], pair, line, column))
            index += 2
            column += 2
            continue

        token_type = SYMBOLS.get(character)

        if token_type is not None:
            tokens.append(Token(token_type, character, line, column))
            index += 1
            column += 1
            continue

        raise LexerError(diagnostic(
            "AUR-LEX-INVALID-CHARACTER", f"Unexpected character {character!r}",
            SourceLocation(line, column), character=character,
        ))

    tokens.append(Token(TokenType.EOF, "", line, column))
    return tokens
